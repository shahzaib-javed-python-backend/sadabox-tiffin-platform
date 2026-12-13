import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class ServiceArea(models.Model):
    area_name = models.CharField(max_length=120, unique=True)
    city = models.CharField(max_length=80, default="Faisalabad")
    delivery_fee = models.DecimalField(
        max_digits=8, decimal_places=2, default=0,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["area_name"]

    def __str__(self):
        return self.area_name


class MealItem(models.Model):
    class MealType(models.TextChoices):
        BREAKFAST = "BREAKFAST", "Breakfast"
        LUNCH = "LUNCH", "Lunch"
        DINNER = "DINNER", "Dinner"

    name_en = models.CharField(max_length=120)
    name_ur = models.CharField(max_length=120, blank=True)
    meal_type = models.CharField(max_length=12, choices=MealType.choices)
    description_en = models.TextField(blank=True)
    description_ur = models.TextField(blank=True)
    price = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    image = models.ImageField(upload_to="meals/", blank=True)
    is_available = models.BooleanField(default=True)

    class Meta:
        ordering = ["meal_type", "name_en"]

    def __str__(self):
        return self.name_en


class Rider(models.Model):
    full_name = models.CharField(max_length=120)
    phone_number = models.CharField(max_length=20)
    assigned_area = models.ForeignKey(
        ServiceArea, on_delete=models.SET_NULL, null=True, blank=True, related_name="riders"
    )
    vehicle_route_area = models.CharField(max_length=160, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return self.full_name


class TiffinSubscription(models.Model):
    class Frequency(models.TextChoices):
        ONE_TIME = "ONE_TIME", "1-time meals"
        TWO_TIME = "TWO_TIME", "2-time meals"
        THREE_TIME = "THREE_TIME", "3-time meals"

    customer_name = models.CharField(max_length=120)
    phone_number = models.CharField(max_length=20)
    whatsapp_number = models.CharField(max_length=20, blank=True)
    address = models.TextField()
    service_area = models.ForeignKey(ServiceArea, on_delete=models.PROTECT)
    frequency_type = models.CharField(max_length=12, choices=Frequency.choices)
    includes_breakfast = models.BooleanField(default=False)
    includes_lunch = models.BooleanField(default=True)
    includes_dinner = models.BooleanField(default=False)
    monthly_rate = models.DecimalField(
        max_digits=10, decimal_places=2, default=0,
        help_text="Monthly food charge before delivery fees and adjustments.",
    )
    start_date = models.DateField()
    duration_days = models.PositiveSmallIntegerField(default=30)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.customer_name} ({self.get_frequency_type_display()})"

    def clean(self):
        selected = sum((self.includes_breakfast, self.includes_lunch, self.includes_dinner))
        expected = {
            self.Frequency.ONE_TIME: 1,
            self.Frequency.TWO_TIME: 2,
            self.Frequency.THREE_TIME: 3,
        }.get(self.frequency_type)
        if expected is not None and selected != expected:
            raise ValidationError("Selected meal slots must match the frequency.")
        if self.duration_days not in {1, 7, 30}:
            raise ValidationError({"duration_days": "Choose a single-day, weekly, or monthly duration."})


class SkippedMealDay(models.Model):
    subscription = models.ForeignKey(
        TiffinSubscription, on_delete=models.CASCADE, related_name="skipped_days"
    )
    skip_date = models.DateField()
    skipped_meals = models.PositiveSmallIntegerField(default=1)
    reason = models.CharField(max_length=240, blank=True)

    class Meta:
        ordering = ["skip_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["subscription", "skip_date"], name="unique_subscription_skipped_day"
            )
        ]

    def __str__(self):
        return f"{self.subscription.customer_name} - {self.skip_date}"


class MealOrder(models.Model):
    class Frequency(models.TextChoices):
        ONE_TIME = "ONE_TIME", "1-time meals"
        TWO_TIME = "TWO_TIME", "2-time meals"
        THREE_TIME = "THREE_TIME", "3-time meals"

    class DeliveryMode(models.TextChoices):
        DELIVERY = "DELIVERY", "Delivery"
        NO_CONTACT = "NO_CONTACT_DELIVERY", "No-contact delivery"
        TAKEAWAY = "TAKEAWAY", "Pickup / takeaway"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        CONFIRMED = "CONFIRMED", "Confirmed"
        PREPARING = "PREPARING", "Preparing"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    class DeliveryStatus(models.TextChoices):
        UNASSIGNED = "UNASSIGNED", "Unassigned"
        ASSIGNED = "ASSIGNED", "Assigned"
        PICKED_UP = "PICKED_UP", "Picked up"
        OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY", "Out for delivery"
        DELIVERED = "DELIVERED", "Delivered"
        LEFT_AT_DOOR = "LEFT_AT_DOOR", "No-contact: left at door"
        FAILED = "FAILED", "Failed / returned"

    client_request_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    subscription = models.ForeignKey(
        TiffinSubscription, on_delete=models.SET_NULL, null=True, blank=True, related_name="orders"
    )
    customer_name = models.CharField(max_length=120)
    phone_number = models.CharField(max_length=20)
    whatsapp_number = models.CharField(max_length=20, blank=True)
    address = models.TextField()
    service_area = models.ForeignKey(ServiceArea, on_delete=models.PROTECT)
    frequency_type = models.CharField(max_length=12, choices=Frequency.choices)
    includes_breakfast = models.BooleanField(default=False)
    includes_lunch = models.BooleanField(default=False)
    includes_dinner = models.BooleanField(default=False)
    delivery_mode = models.CharField(
        max_length=24, choices=DeliveryMode.choices, default=DeliveryMode.DELIVERY
    )
    rider = models.ForeignKey(Rider, on_delete=models.SET_NULL, null=True, blank=True)
    order_date = models.DateField(default=timezone.localdate)
    duration_days = models.PositiveSmallIntegerField(default=1)
    notes = models.TextField(blank=True)
    extra_items = models.CharField(max_length=240, blank=True)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    delivery_status = models.CharField(
        max_length=20, choices=DeliveryStatus.choices, default=DeliveryStatus.UNASSIGNED
    )
    synced_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-order_date", "-created_at"]

    def __str__(self):
        return f"#{self.pk or 'new'} {self.customer_name}"

    def clean(self):
        selected = self.meal_count
        expected = {
            self.Frequency.ONE_TIME: 1,
            self.Frequency.TWO_TIME: 2,
            self.Frequency.THREE_TIME: 3,
        }.get(self.frequency_type)
        if expected is not None and selected != expected:
            raise ValidationError("Selected meal slots must match the frequency.")
        if self.duration_days not in {1, 7, 30}:
            raise ValidationError({"duration_days": "Choose a single-day, weekly, or monthly duration."})

    @property
    def meal_count(self):
        return sum((self.includes_breakfast, self.includes_lunch, self.includes_dinner))


class DispatchUpdate(models.Model):
    order = models.ForeignKey(MealOrder, on_delete=models.CASCADE, related_name="dispatch_updates")
    rider = models.ForeignKey(Rider, on_delete=models.SET_NULL, null=True, blank=True)
    delivery_status = models.CharField(max_length=20, choices=MealOrder.DeliveryStatus.choices)
    client_request_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Order #{self.order_id} - {self.get_delivery_status_display()}"


class MonthlyBill(models.Model):
    class Status(models.TextChoices):
        PAID = "PAID", "Paid"
        PARTIAL = "PARTIAL", "Partial"
        UNPAID = "UNPAID", "Unpaid"
        OVERDUE = "OVERDUE", "Overdue"

    subscription = models.ForeignKey(
        TiffinSubscription, on_delete=models.CASCADE, related_name="bills"
    )
    billing_month = models.DateField(help_text="Use the first day of the billing month.")
    active_days_count = models.PositiveSmallIntegerField(default=0)
    base_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    extra_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    delivery_fees = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    adjustments_or_skips = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    paid_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    due_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.UNPAID)
    generated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-billing_month"]
        constraints = [
            models.UniqueConstraint(
                fields=["subscription", "billing_month"], name="unique_subscription_billing_month"
            )
        ]

    def __str__(self):
        return f"{self.subscription.customer_name} - {self.billing_month:%B %Y}"

    def recalculate(self, save=True):
        self.due_amount = max(
            Decimal("0.00"),
            self.base_amount + self.extra_amount + self.delivery_fees
            + self.adjustments_or_skips - self.paid_amount,
        )
        total = self.base_amount + self.extra_amount + self.delivery_fees + self.adjustments_or_skips
        if self.due_amount == 0:
            self.status = self.Status.PAID
        elif self.paid_amount > 0:
            self.status = self.Status.PARTIAL
        else:
            self.status = self.Status.OVERDUE if self.billing_month < timezone.localdate().replace(day=1) else self.Status.UNPAID
        if save:
            self.save(update_fields=["paid_amount", "due_amount", "status"])
        return total


class PaymentEntry(models.Model):
    class Method(models.TextChoices):
        CASH = "CASH", "Cash"
        BANK = "BANK", "Bank transfer"
        EASYPAISA = "EASYPAISA", "EasyPaisa"
        JAZZCASH = "JAZZCASH", "JazzCash"

    bill = models.ForeignKey(MonthlyBill, on_delete=models.CASCADE, related_name="payments")
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    method = models.CharField(max_length=12, choices=Method.choices)
    reference = models.CharField(max_length=120, blank=True)
    client_request_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    received_at = models.DateTimeField(default=timezone.now)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        ordering = ["-received_at"]

    def __str__(self):
        return f"{self.amount} PKR - {self.get_method_display()}"


class WhatsAppNotificationLog(models.Model):
    class Status(models.TextChoices):
        QUEUED_OFFLINE = "QUEUED_OFFLINE", "Queued"
        SENT = "SENT", "Sent"
        FAILED = "FAILED", "Failed"

    order = models.ForeignKey(
        MealOrder, on_delete=models.SET_NULL, null=True, blank=True, related_name="notifications"
    )
    recipient = models.CharField(max_length=20)
    message_body = models.TextField()
    provider_response = models.TextField(blank=True)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.QUEUED_OFFLINE
    )
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.recipient} - {self.get_status_display()}"
