from datetime import datetime

from django.core.management.base import BaseCommand, CommandError

from meals.models import MonthlyBill
from meals.services.whatsapp_agent import queue_message


class Command(BaseCommand):
    help = "Queue WhatsApp reminders for tiffin bills with an outstanding balance."

    def add_arguments(self, parser):
        parser.add_argument("month", help="Billing month in YYYY-MM format.")

    def handle(self, *args, **options):
        try:
            month = datetime.strptime(options["month"], "%Y-%m").date().replace(day=1)
        except ValueError as exc:
            raise CommandError("Month must use YYYY-MM format.") from exc
        bills = MonthlyBill.objects.filter(
            billing_month=month, due_amount__gt=0
        ).select_related("subscription")
        count = 0
        for bill in bills:
            subscription = bill.subscription
            recipient = subscription.whatsapp_number or subscription.phone_number
            message = (
                f"Assalam-o-Alaikum {subscription.customer_name}, your SadaBox "
                f"tiffin bill for {month:%B %Y} has PKR {bill.due_amount} pending. "
                "Please contact us at 0340 1787064 if you have already paid."
            )
            queue_message(recipient, message)
            count += 1
        self.stdout.write(self.style.SUCCESS(f"Queued {count} reminder(s) for {month:%B %Y}."))
