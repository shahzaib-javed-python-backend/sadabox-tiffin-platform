from django.core.management.base import BaseCommand

from meals.models import MealItem, ServiceArea


class Command(BaseCommand):
    help = "Create starter service areas and sample menu items without overwriting existing data."

    def handle(self, *args, **options):
        area_names = [
            "208 Chak Road",
            "Eden Valley",
            "Zia Colony",
            "Eden Garden Chak 208 RB Gutwala Sikhan",
            "Model City 1 Chak 208 RB Gutwala Sikhan",
        ]
        for name in area_names:
            ServiceArea.objects.get_or_create(
                area_name=name,
                defaults={"city": "Faisalabad", "delivery_fee": 50},
            )
        meals = [
            ("Anda Paratha", "انڈا پراٹھا", MealItem.MealType.BREAKFAST, "Fresh egg and paratha.", "تازہ انڈا اور پراٹھا۔", 180),
            ("Seasonal Sabzi & Roti", "سبزی اور روٹی", MealItem.MealType.LUNCH, "Homestyle seasonal vegetables with roti.", "گھر کی بنی موسمی سبزی اور روٹی۔", 250),
            ("Chicken Salan & Roti", "چکن سالن اور روٹی", MealItem.MealType.DINNER, "Homestyle chicken curry with roti.", "گھر کا بنا چکن سالن اور روٹی۔", 350),
        ]
        for name_en, name_ur, meal_type, desc_en, desc_ur, price in meals:
            MealItem.objects.get_or_create(
                name_en=name_en,
                defaults={
                    "name_ur": name_ur, "meal_type": meal_type,
                    "description_en": desc_en, "description_ur": desc_ur, "price": price,
                },
            )
        self.stdout.write(self.style.SUCCESS("Starter areas and sample meals are ready. Review prices in Django Admin."))
