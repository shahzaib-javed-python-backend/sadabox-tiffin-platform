import calendar
from datetime import date, datetime
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError

from meals.models import MonthlyBill, TiffinSubscription


class Command(BaseCommand):
    help = "Generate missing tiffin bills for a month in YYYY-MM format."

    def add_arguments(self, parser):
        parser.add_argument("month", help="Billing month, for example 2026-11")

    def handle(self, *args, **options):
        try:
            month_start = datetime.strptime(options["month"], "%Y-%m").date().replace(day=1)
        except ValueError as exc:
            raise CommandError("Month must use YYYY-MM format.") from exc
        days_in_month = calendar.monthrange(month_start.year, month_start.month)[1]
        next_month = (
            date(month_start.year + 1, 1, 1)
            if month_start.month == 12
            else date(month_start.year, month_start.month + 1, 1)
        )
        created = 0
        for subscription in TiffinSubscription.objects.filter(is_active=True).select_related("service_area"):
            active_start = max(month_start, subscription.start_date)
            subscription_end = date.fromordinal(subscription.start_date.toordinal() + subscription.duration_days)
            active_end = min(next_month, subscription_end)
            if active_start >= active_end:
                continue
            eligible_days = (active_end - active_start).days
            skipped_entries = list(subscription.skipped_days.filter(
                skip_date__gte=active_start, skip_date__lt=active_end
            ).values_list("skipped_meals", flat=True))
            slot_count = sum(
                (subscription.includes_breakfast, subscription.includes_lunch, subscription.includes_dinner)
            )
            skipped_units = sum(min(skipped, slot_count) for skipped in skipped_entries)
            active_units = max(0, eligible_days * slot_count - skipped_units)
            fully_skipped_days = sum(skipped >= slot_count for skipped in skipped_entries) if slot_count else eligible_days
            active_days = max(0, eligible_days - fully_skipped_days)
            base = (
                subscription.monthly_rate * Decimal(active_units)
                / Decimal(days_in_month * max(slot_count, 1))
            ).quantize(Decimal("0.01"))
            fees = (
                subscription.service_area.delivery_fee * active_units
            ).quantize(Decimal("0.01"))
            bill, was_created = MonthlyBill.objects.get_or_create(
                subscription=subscription,
                billing_month=month_start,
                defaults={
                    "active_days_count": active_days,
                    "base_amount": base,
                    "delivery_fees": fees,
                },
            )
            created += was_created
            if was_created:
                bill.recalculate()
        self.stdout.write(self.style.SUCCESS(f"Created {created} bill(s) for {month_start:%B %Y}."))
