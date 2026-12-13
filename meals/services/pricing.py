from decimal import Decimal

from meals.models import MealItem, MealOrder, TiffinSubscription


def calculate_order_total(area, breakfast, lunch, dinner, duration_days, delivery_mode):
    flags = {
        MealItem.MealType.BREAKFAST: breakfast,
        MealItem.MealType.LUNCH: lunch,
        MealItem.MealType.DINNER: dinner,
    }
    total = Decimal("0.00")
    for slot, selected in flags.items():
        if selected:
            price = (
                MealItem.objects.filter(meal_type=slot, is_available=True)
                .order_by("price")
                .values_list("price", flat=True)
                .first()
            )
            total += price if price is not None else Decimal("250.00")
    total *= duration_days
    if delivery_mode != MealOrder.DeliveryMode.TAKEAWAY:
        total += area.delivery_fee * duration_days * sum(flags.values())
    return total.quantize(Decimal("0.01"))


def create_subscription_for_order(order):
    if order.duration_days <= 1:
        return None
    monthly_rate = calculate_order_total(
        order.service_area,
        order.includes_breakfast,
        order.includes_lunch,
        order.includes_dinner,
        30,
        MealOrder.DeliveryMode.TAKEAWAY,
    )
    return TiffinSubscription.objects.create(
        customer_name=order.customer_name,
        phone_number=order.phone_number,
        whatsapp_number=order.whatsapp_number,
        address=order.address,
        service_area=order.service_area,
        frequency_type=order.frequency_type,
        includes_breakfast=order.includes_breakfast,
        includes_lunch=order.includes_lunch,
        includes_dinner=order.includes_dinner,
        monthly_rate=monthly_rate,
        start_date=order.order_date,
        duration_days=order.duration_days,
        notes=order.notes,
    )
