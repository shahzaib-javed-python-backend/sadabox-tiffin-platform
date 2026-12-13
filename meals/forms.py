from django import forms

from .models import MealOrder, ServiceArea


class MealOrderForm(forms.ModelForm):
    class Meta:
        model = MealOrder
        fields = [
            "customer_name", "phone_number", "whatsapp_number", "address", "service_area",
            "frequency_type", "includes_breakfast", "includes_lunch", "includes_dinner",
            "delivery_mode", "order_date", "duration_days", "notes", "extra_items",
        ]
        widgets = {
            "order_date": forms.DateInput(attrs={"type": "date"}),
            "duration_days": forms.NumberInput(attrs={"min": 1, "max": 31}),
            "address": forms.Textarea(attrs={"rows": 2}),
            "notes": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["service_area"].queryset = ServiceArea.objects.filter(is_active=True)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def clean(self):
        cleaned = super().clean()
        selected = sum(
            bool(cleaned.get(slot))
            for slot in ("includes_breakfast", "includes_lunch", "includes_dinner")
        )
        expected = {
            MealOrder.Frequency.ONE_TIME: 1,
            MealOrder.Frequency.TWO_TIME: 2,
            MealOrder.Frequency.THREE_TIME: 3,
        }.get(cleaned.get("frequency_type"))
        if expected is not None and selected != expected:
            raise forms.ValidationError("Choose exactly the number of meal slots in your plan.")
        duration = cleaned.get("duration_days")
        if duration and duration not in {1, 7, 30}:
            self.add_error("duration_days", "Choose a single-day, weekly, or monthly plan.")
        return cleaned
