import json
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation

from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.utils.dateparse import parse_datetime
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .models import DispatchUpdate, MealItem, MealOrder, MonthlyBill, PaymentEntry, Rider, ServiceArea
from .services.whatsapp_agent import queue_message, send_pending_messages
from .services.pricing import calculate_order_total, create_subscription_for_order


def json_body(request):
    try:
        data = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None


def api_error(message, status=400):
    return JsonResponse({"ok": False, "error": message}, status=status)


def parse_uuid(value):
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None


@require_GET
def menu_data(request):
    items = [
        {
            "id": item.pk,
            "name_en": item.name_en,
            "name_ur": item.name_ur,
            "meal_type": item.meal_type,
            "description_en": item.description_en,
            "description_ur": item.description_ur,
            "price": str(item.price),
        }
        for item in MealItem.objects.filter(is_available=True)
    ]
    areas = [
        {"id": area.pk, "name": area.area_name, "delivery_fee": str(area.delivery_fee)}
        for area in ServiceArea.objects.filter(is_active=True)
    ]
    return JsonResponse({"items": items, "areas": areas})


@require_POST
def sync_order(request):
    data = json_body(request)
    if data is None:
        return api_error("Request body must be a JSON object.")
    request_id = parse_uuid(data.get("client_request_id"))
    if not request_id:
        return api_error("A valid client_request_id is required.")
    existing = MealOrder.objects.filter(client_request_id=request_id).first()
    if existing:
        return JsonResponse({
            "ok": True, "id": existing.pk, "duplicate": True,
            "total_amount": str(existing.total_amount),
        })

    slots = {
        "includes_breakfast": data.get("includes_breakfast") is True,
        "includes_lunch": data.get("includes_lunch") is True,
        "includes_dinner": data.get("includes_dinner") is True,
    }
    frequency = data.get("frequency_type")
    required = {"ONE_TIME": 1, "TWO_TIME": 2, "THREE_TIME": 3}.get(frequency)
    if required is None or sum(slots.values()) != required:
        return api_error("Meal frequency must match the selected meal slots.")
    try:
        area = ServiceArea.objects.get(pk=int(data.get("service_area")), is_active=True)
        start_date = date.fromisoformat(data.get("order_date"))
        duration = int(data.get("duration_days", 1))
        if duration not in {1, 7, 30}:
            raise ValueError
    except (ServiceArea.DoesNotExist, TypeError, ValueError, OverflowError):
        return api_error("Choose a valid service area, date, and duration.")

    delivery_mode = data.get("delivery_mode", MealOrder.DeliveryMode.DELIVERY)
    if delivery_mode not in MealOrder.DeliveryMode.values:
        return api_error("Choose a valid delivery mode.")
    required_fields = ("customer_name", "phone_number", "address")
    if any(not str(data.get(field, "")).strip() for field in required_fields):
        return api_error("Customer name, phone number, and address are required.")
    if len(str(data["customer_name"])) > 120 or len(str(data["phone_number"])) > 20:
        return api_error("Customer details exceed the allowed length.")
    total = calculate_order_total(
        area, slots["includes_breakfast"], slots["includes_lunch"],
        slots["includes_dinner"], duration, delivery_mode,
    )
    try:
        with transaction.atomic():
            subscription = create_subscription_for_order(
                MealOrder(
                    customer_name=str(data["customer_name"]).strip(),
                    phone_number=str(data["phone_number"]).strip(),
                    whatsapp_number=str(data.get("whatsapp_number", ""))[:20],
                    address=str(data["address"]).strip(),
                    service_area=area,
                    frequency_type=frequency,
                    **slots,
                    order_date=start_date,
                    duration_days=duration,
                    notes=str(data.get("notes", ""))[:4000],
                )
            )
            order = MealOrder.objects.create(
                client_request_id=request_id,
                customer_name=str(data["customer_name"]).strip(),
                phone_number=str(data["phone_number"]).strip(),
                whatsapp_number=str(data.get("whatsapp_number", ""))[:20],
                address=str(data["address"]).strip(),
                service_area=area,
                subscription=subscription,
                frequency_type=frequency,
                **slots,
                delivery_mode=delivery_mode,
                order_date=start_date,
                duration_days=duration,
                notes=str(data.get("notes", ""))[:4000],
                extra_items=str(data.get("extra_items", ""))[:240],
                total_amount=total,
                synced_at=timezone.now(),
            )
    except IntegrityError:
        order = MealOrder.objects.get(client_request_id=request_id)
        return JsonResponse({"ok": True, "id": order.pk, "duplicate": True})
    slot_names = [
        name for field, name in (
            ("includes_breakfast", "Breakfast"), ("includes_lunch", "Lunch"),
            ("includes_dinner", "Dinner"),
        ) if slots[field]
    ]
    message = (
        f"Assalam-o-Alaikum! We received your SadaBox order request #{order.pk}. "
        f"Meals: {', '.join(slot_names)}. Start: {order.order_date}. "
        f"Estimated total: PKR {order.total_amount}. We will contact you shortly."
    )
    queue_message(order.whatsapp_number or order.phone_number, message, order=order)
    admin_number = settings.WHATSAPP_ADMIN_NUMBER
    if admin_number and admin_number != (order.whatsapp_number or order.phone_number):
        queue_message(
            admin_number,
            f"New SadaBox order #{order.pk}: {order.customer_name}, "
            f"{', '.join(slot_names)}, {order.service_area.area_name}, "
            f"PKR {order.total_amount}. Call {order.phone_number}.",
            order=order,
        )
    return JsonResponse({
        "ok": True, "id": order.pk, "duplicate": False,
        "total_amount": str(order.total_amount),
    }, status=201)


@login_required
@user_passes_test(lambda user: user.is_staff)
@require_POST
def sync_assignment(request):
    data = json_body(request)
    if data is None:
        return api_error("Request body must be a JSON object.")
    try:
        order = MealOrder.objects.get(pk=int(data.get("order_id")))
    except (MealOrder.DoesNotExist, TypeError, ValueError):
        return api_error("Order was not found.", 404)
    status = data.get("delivery_status")
    allowed = {choice[0] for choice in MealOrder.DeliveryStatus.choices}
    if status not in allowed:
        return api_error("Invalid delivery status.")
    request_id = parse_uuid(data.get("client_request_id"))
    if not request_id:
        return api_error("A valid client_request_id is required.")
    existing = DispatchUpdate.objects.filter(client_request_id=request_id).first()
    if existing:
        return JsonResponse({
            "ok": True, "order_id": existing.order_id, "duplicate": True,
            "updated_at": existing.order.updated_at.isoformat(),
        })
    try:
        expected_updated_at = parse_datetime(str(data.get("expected_updated_at", "")))
    except ValueError:
        expected_updated_at = None
    if expected_updated_at is None or timezone.is_naive(expected_updated_at):
        return api_error("A valid expected_updated_at value is required.")
    rider_id = data.get("rider_id")
    if rider_id:
        try:
            rider = Rider.objects.get(pk=int(rider_id), is_active=True)
        except (Rider.DoesNotExist, TypeError, ValueError):
            return api_error("Active rider was not found.")
        order.rider = rider
    elif status != MealOrder.DeliveryStatus.UNASSIGNED:
        return api_error("Select a rider before changing delivery status.")
    else:
        rider = None
    try:
        with transaction.atomic():
            order = MealOrder.objects.select_for_update().get(pk=order.pk)
            if order.updated_at != expected_updated_at:
                return api_error("This order changed on the server. Reload dispatch before updating it.", 409)
            order.rider = rider
            order.delivery_status = status
            order.save(update_fields=["rider", "delivery_status", "updated_at"])
            with transaction.atomic():
                DispatchUpdate.objects.create(
                    order=order, rider=rider, delivery_status=status,
                    client_request_id=request_id, updated_by=request.user,
                )
    except IntegrityError:
        existing = DispatchUpdate.objects.get(client_request_id=request_id)
        return JsonResponse({"ok": True, "order_id": existing.order_id, "duplicate": True})
    if order.rider:
        queue_message(
            order.rider.phone_number,
            f"Dispatch update: Order #{order.pk} for {order.customer_name}, "
            f"{order.service_area.area_name}, {order.get_delivery_status_display()}.",
            order=order,
        )
    if order.whatsapp_number or order.phone_number:
        queue_message(
            order.whatsapp_number or order.phone_number,
            f"Your SadaBox order #{order.pk} delivery status is now "
            f"{order.get_delivery_status_display()}.",
            order=order,
        )
    return JsonResponse({"ok": True, "order_id": order.pk, "updated_at": order.updated_at.isoformat()})


@login_required
@user_passes_test(lambda user: user.is_staff)
@require_POST
def sync_payment(request):
    data = json_body(request)
    if data is None:
        return api_error("Request body must be a JSON object.")
    request_id = parse_uuid(data.get("client_request_id"))
    if not request_id:
        return api_error("A valid client_request_id is required.")
    try:
        amount = Decimal(str(data.get("amount")))
        if not amount.is_finite() or amount <= 0 or amount > Decimal("10000000"):
            raise InvalidOperation
        method = data.get("method")
        if method not in PaymentEntry.Method.values:
            raise ValueError
        bill_id = int(data.get("bill_id"))
    except (InvalidOperation, TypeError, ValueError, OverflowError):
        return api_error("Enter a valid payment amount, method, and bill.")

    with transaction.atomic():
        existing = PaymentEntry.objects.filter(client_request_id=request_id).first()
        if existing:
            return JsonResponse({"ok": True, "payment_id": existing.pk, "duplicate": True})
        try:
            bill = MonthlyBill.objects.select_for_update().get(pk=bill_id)
        except MonthlyBill.DoesNotExist:
            return api_error("Bill was not found.", 404)
        try:
            with transaction.atomic():
                payment = PaymentEntry.objects.create(
                    bill=bill, amount=amount, method=method,
                    reference=str(data.get("reference", ""))[:120],
                    client_request_id=request_id, recorded_by=request.user,
                )
        except IntegrityError:
            payment = PaymentEntry.objects.get(client_request_id=request_id)
            return JsonResponse({"ok": True, "payment_id": payment.pk, "duplicate": True})
        bill.paid_amount += amount
        bill.recalculate()
    return JsonResponse({"ok": True, "payment_id": payment.pk, "due_amount": str(bill.due_amount)})


@login_required
@user_passes_test(lambda user: user.is_staff)
@require_GET
def dashboard_data(request):
    orders = MealOrder.objects.select_related("service_area", "rider").order_by("-created_at")[:100]
    bills = MonthlyBill.objects.select_related("subscription").order_by("-billing_month")[:100]
    riders = Rider.objects.filter(is_active=True)
    return JsonResponse(
        {
            "orders": [
                {
                    "id": order.pk, "customer_name": order.customer_name,
                    "phone_number": order.phone_number, "area": order.service_area.area_name,
                    "date": order.order_date.isoformat(), "total": str(order.total_amount),
                    "delivery_status": order.delivery_status,
                    "rider_id": order.rider_id, "rider_name": order.rider.full_name if order.rider else "",
                    "slots": [
                        slot for field, slot in (
                            ("includes_breakfast", "Breakfast"), ("includes_lunch", "Lunch"),
                            ("includes_dinner", "Dinner"),
                        ) if getattr(order, field)
                    ],
                }
                for order in orders
            ],
            "bills": [
                {
                    "id": bill.pk, "customer_name": bill.subscription.customer_name,
                    "month": bill.billing_month.isoformat(), "base": str(bill.base_amount),
                    "paid": str(bill.paid_amount), "due": str(bill.due_amount),
                    "status": bill.status,
                }
                for bill in bills
            ],
            "riders": [{"id": rider.pk, "name": rider.full_name} for rider in riders],
        }
    )


@login_required
@user_passes_test(lambda user: user.is_staff)
@require_POST
def flush_notifications(request):
    return JsonResponse({"ok": True, "sent": send_pending_messages()})
