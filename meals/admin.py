from django.contrib import admin

from .models import (
    DispatchUpdate, MealItem, MealOrder, MonthlyBill, PaymentEntry, Rider, ServiceArea, SkippedMealDay,
    TiffinSubscription, WhatsAppNotificationLog,
)


@admin.register(ServiceArea)
class ServiceAreaAdmin(admin.ModelAdmin):
    list_display = ("area_name", "city", "delivery_fee", "is_active")
    list_filter = ("is_active", "city")
    search_fields = ("area_name",)


@admin.register(MealItem)
class MealItemAdmin(admin.ModelAdmin):
    list_display = ("name_en", "meal_type", "price", "is_available")
    list_filter = ("meal_type", "is_available")
    search_fields = ("name_en", "name_ur")


@admin.register(Rider)
class RiderAdmin(admin.ModelAdmin):
    list_display = ("full_name", "phone_number", "assigned_area", "is_active")
    list_filter = ("is_active", "assigned_area")
    search_fields = ("full_name", "phone_number")


@admin.register(TiffinSubscription)
class TiffinSubscriptionAdmin(admin.ModelAdmin):
    list_display = ("customer_name", "phone_number", "frequency_type", "start_date", "is_active")
    list_filter = ("frequency_type", "is_active", "service_area")
    search_fields = ("customer_name", "phone_number")


@admin.register(SkippedMealDay)
class SkippedMealDayAdmin(admin.ModelAdmin):
    list_display = ("subscription", "skip_date", "skipped_meals", "reason")
    list_filter = ("skip_date", "skipped_meals")
    search_fields = ("subscription__customer_name", "reason")


@admin.register(MealOrder)
class MealOrderAdmin(admin.ModelAdmin):
    list_display = (
        "id", "customer_name", "order_date", "frequency_type", "total_amount",
        "status", "delivery_status", "rider",
    )
    list_filter = ("order_date", "status", "delivery_status", "service_area")
    search_fields = ("customer_name", "phone_number", "client_request_id")
    readonly_fields = ("client_request_id", "synced_at", "created_at", "updated_at")


@admin.register(DispatchUpdate)
class DispatchUpdateAdmin(admin.ModelAdmin):
    list_display = ("order", "rider", "delivery_status", "updated_by", "created_at")
    list_filter = ("delivery_status", "created_at")
    search_fields = ("order__customer_name", "rider__full_name")
    readonly_fields = ("client_request_id", "created_at")


class PaymentEntryInline(admin.TabularInline):
    model = PaymentEntry
    extra = 0
    can_delete = False
    readonly_fields = ("client_request_id", "amount", "method", "reference", "received_at", "recorded_by")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(MonthlyBill)
class MonthlyBillAdmin(admin.ModelAdmin):
    list_display = ("subscription", "billing_month", "base_amount", "paid_amount", "due_amount", "status")
    list_filter = ("billing_month", "status")
    search_fields = ("subscription__customer_name", "subscription__phone_number")
    readonly_fields = ("paid_amount", "due_amount", "status", "generated_at")
    inlines = [PaymentEntryInline]

    def save_model(self, request, obj, form, change):
        obj.recalculate(save=False)
        super().save_model(request, obj, form, change)


@admin.register(PaymentEntry)
class PaymentEntryAdmin(admin.ModelAdmin):
    list_display = ("bill", "amount", "method", "received_at", "recorded_by")
    list_filter = ("method", "received_at")
    search_fields = ("bill__subscription__customer_name", "reference")
    readonly_fields = ("bill", "amount", "method", "reference", "client_request_id", "received_at", "recorded_by")

    def has_add_permission(self, request):
        return False


@admin.register(WhatsAppNotificationLog)
class WhatsAppNotificationLogAdmin(admin.ModelAdmin):
    list_display = ("recipient", "status", "created_at", "sent_at")
    list_filter = ("status", "created_at")
    search_fields = ("recipient", "message_body")
