import json
import uuid
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import (
    DispatchUpdate, MealItem, MealOrder, MonthlyBill, PaymentEntry, Rider,
    ServiceArea, SkippedMealDay, TiffinSubscription,
)


class OfflineOrderApiTests(TestCase):
    def setUp(self):
        self.area = ServiceArea.objects.create(area_name="Eden Valley", delivery_fee=Decimal("40.00"))
        MealItem.objects.create(
            name_en="Lunch plate", meal_type=MealItem.MealType.LUNCH, price=Decimal("250.00")
        )

    def order_payload(self, **overrides):
        payload = {
            "client_request_id": str(uuid.uuid4()),
            "customer_name": "Ayesha",
            "phone_number": "03001234567",
            "address": "208 Chak Road",
            "service_area": self.area.pk,
            "frequency_type": "ONE_TIME",
            "includes_breakfast": False,
            "includes_lunch": True,
            "includes_dinner": False,
            "delivery_mode": "DELIVERY",
            "order_date": "2026-11-30",
            "duration_days": 1,
        }
        payload.update(overrides)
        return payload

    def test_order_sync_uses_server_price_and_is_idempotent(self):
        payload = self.order_payload()
        url = reverse("api_sync_order")
        first = self.client.post(url, json.dumps(payload), content_type="application/json")
        second = self.client.post(url, json.dumps(payload), content_type="application/json")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertTrue(second.json()["duplicate"])
        self.assertEqual(MealOrder.objects.count(), 1)
        self.assertEqual(MealOrder.objects.get().total_amount, Decimal("290.00"))

    def test_wrong_number_of_selected_slots_is_rejected(self):
        payload = self.order_payload(includes_dinner=True, frequency_type="ONE_TIME")
        response = self.client.post(
            reverse("api_sync_order"), json.dumps(payload), content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(MealOrder.objects.count(), 0)

    def test_delivery_fee_is_charged_per_selected_meal_slot(self):
        payload = self.order_payload(
            frequency_type="TWO_TIME",
            includes_dinner=True,
        )
        response = self.client.post(
            reverse("api_sync_order"), json.dumps(payload), content_type="application/json"
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(MealOrder.objects.get().total_amount, Decimal("580.00"))

    def test_weekly_order_creates_a_subscription(self):
        payload = self.order_payload(duration_days=7)
        response = self.client.post(
            reverse("api_sync_order"), json.dumps(payload), content_type="application/json"
        )
        self.assertEqual(response.status_code, 201)
        subscription = TiffinSubscription.objects.get()
        self.assertEqual(subscription.duration_days, 7)
        self.assertEqual(subscription.monthly_rate, Decimal("7500.00"))

    def test_customer_pages_and_manifest_render(self):
        home_page = self.client.get(reverse("home"))
        self.assertEqual(home_page.status_code, 200)
        self.assertContains(home_page, "Lunch is available to order.")
        self.assertContains(home_page, "at least 1 day in advance.")
        self.assertContains(home_page, 'rel="icon" type="image/jpeg"')
        self.assertContains(home_page, "Quick links")
        self.assertContains(home_page, "Chat on WhatsApp")
        self.assertContains(home_page, "application/ld+json")
        self.assertContains(home_page, "output=embed")
        self.assertContains(home_page, "SadaBox")
        self.assertContains(home_page, "homemade food near you")
        self.assertContains(home_page, "lunch box service in Faisalabad")
        self.assertNotContains(home_page, "208 Chak Road")
        self.assertContains(home_page, 'src="/static/meals/logo.jpg"')
        order_page = self.client.get(reverse("order_create"))
        self.assertEqual(order_page.status_code, 200)
        self.assertContains(order_page, "includes_breakfast")
        manifest = self.client.get(reverse("manifest"))
        self.assertEqual(manifest.json()["short_name"], "SadaBox")
        worker = self.client.get(reverse("service_worker"))
        self.assertEqual(worker["Service-Worker-Allowed"], "/")
        robots = self.client.get(reverse("robots_txt"))
        self.assertContains(robots, "Sitemap: http://testserver/sitemap.xml")
        sitemap = self.client.get(reverse("sitemap"))
        self.assertEqual(sitemap.status_code, 200)
        self.assertContains(sitemap, "http://testserver/order/")


class PaymentSyncTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username="staff", password="test-password", is_staff=True)
        self.client.force_login(user)
        area = ServiceArea.objects.create(area_name="Zia Colony")
        subscription = TiffinSubscription.objects.create(
            customer_name="Bilal", phone_number="03001234567", address="Zia Colony",
            service_area=area, frequency_type="ONE_TIME", includes_lunch=True,
            start_date=date(2026, 11, 1), duration_days=30, monthly_rate=Decimal("9000.00"),
        )
        self.bill = MonthlyBill.objects.create(
            subscription=subscription, billing_month=date(2026, 11, 1),
            base_amount=Decimal("9000.00"), due_amount=Decimal("9000.00"),
        )

    def test_duplicate_payment_is_only_applied_once(self):
        payload = {
            "client_request_id": str(uuid.uuid4()), "bill_id": self.bill.pk,
            "amount": "3000.00", "method": "EASYPAISA",
        }
        url = reverse("api_sync_payment")
        first = self.client.post(url, json.dumps(payload), content_type="application/json")
        second = self.client.post(url, json.dumps(payload), content_type="application/json")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertTrue(second.json()["duplicate"])
        self.bill.refresh_from_db()
        self.assertEqual(self.bill.paid_amount, Decimal("3000.00"))
        self.assertEqual(self.bill.due_amount, Decimal("6000.00"))
        self.assertEqual(PaymentEntry.objects.count(), 1)

    def test_payment_amount_must_be_positive(self):
        payload = {
            "client_request_id": str(uuid.uuid4()), "bill_id": self.bill.pk,
            "amount": "-20", "method": "CASH",
        }
        response = self.client.post(
            reverse("api_sync_payment"), json.dumps(payload), content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(PaymentEntry.objects.count(), 0)

    def test_staff_pages_render(self):
        self.assertEqual(self.client.get(reverse("ledger")).status_code, 200)
        self.assertEqual(self.client.get(reverse("dispatch")).status_code, 200)

    def test_language_redirect_rejects_external_next_url(self):
        response = self.client.post(
            reverse("toggle_language"), {"language": "ur", "next": "https://attacker.example/"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/")


class BillingGenerationTests(TestCase):
    def test_generation_prorates_a_single_skipped_meal_and_is_idempotent(self):
        area = ServiceArea.objects.create(area_name="Model City", delivery_fee=Decimal("25.00"))
        subscription = TiffinSubscription.objects.create(
            customer_name="Sara", phone_number="03001234567", address="Model City",
            service_area=area, frequency_type="TWO_TIME",
            includes_lunch=True, includes_dinner=True, start_date=date(2026, 11, 1),
            duration_days=30, monthly_rate=Decimal("9000.00"),
        )
        SkippedMealDay.objects.create(
            subscription=subscription, skip_date=date(2026, 11, 12), skipped_meals=1
        )
        call_command("generate_monthly_bills", "2026-11")
        call_command("generate_monthly_bills", "2026-11")
        bill = MonthlyBill.objects.get(subscription=subscription)
        self.assertEqual(bill.active_days_count, 30)
        self.assertEqual(bill.base_amount, Decimal("8850.00"))
        self.assertEqual(bill.delivery_fees, Decimal("1475.00"))
        self.assertEqual(bill.due_amount, Decimal("10325.00"))
        self.assertEqual(MonthlyBill.objects.count(), 1)


class DispatchSyncTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username="dispatcher", password="test-password", is_staff=True)
        self.client.force_login(user)
        self.area = ServiceArea.objects.create(area_name="Eden Garden")
        self.rider = Rider.objects.create(full_name="Hamza", phone_number="03007654321", assigned_area=self.area)
        self.order = MealOrder.objects.create(
            customer_name="Noor", phone_number="03001234567", address="Eden Garden",
            service_area=self.area, frequency_type="ONE_TIME", includes_lunch=True,
            order_date=date(2026, 11, 30),
        )

    def test_dispatch_update_uuid_prevents_duplicate_audit_updates(self):
        payload = {
            "client_request_id": str(uuid.uuid4()),
            "order_id": self.order.pk,
            "rider_id": self.rider.pk,
            "delivery_status": "ASSIGNED",
            "expected_updated_at": self.order.updated_at.isoformat(),
        }
        url = reverse("api_sync_assignment")
        first = self.client.post(url, json.dumps(payload), content_type="application/json")
        second = self.client.post(url, json.dumps(payload), content_type="application/json")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertTrue(second.json()["duplicate"])
        self.assertEqual(DispatchUpdate.objects.count(), 1)
        self.order.refresh_from_db()
        self.assertEqual(self.order.rider_id, self.rider.pk)

    def test_stale_dispatch_update_returns_conflict(self):
        payload = {
            "client_request_id": str(uuid.uuid4()),
            "order_id": self.order.pk,
            "rider_id": self.rider.pk,
            "delivery_status": "ASSIGNED",
            "expected_updated_at": "2000-01-01T00:00:00+00:00",
        }
        response = self.client.post(
            reverse("api_sync_assignment"), json.dumps(payload), content_type="application/json"
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(DispatchUpdate.objects.count(), 0)
