import json
from urllib.parse import quote

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.conf import settings
from django.db import transaction
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import MealOrderForm
from .models import (
    MealItem, MealOrder, MonthlyBill, Rider, ServiceArea,
)
from .services.pricing import calculate_order_total, create_subscription_for_order
from .services.whatsapp_agent import queue_message


def home(request):
    items = MealItem.objects.filter(is_available=True)
    areas = ServiceArea.objects.filter(is_active=True)
    return render(
        request,
        "meals/home.html",
        {
            "items": items,
            "areas": areas,
        },
    )


def order_create(request):
    if request.method == "POST":
        form = MealOrderForm(request.POST)
        if form.is_valid():
            order = form.save(commit=False)
            order.total_amount = calculate_order_total(
                order.service_area, order.includes_breakfast, order.includes_lunch,
                order.includes_dinner, order.duration_days, order.delivery_mode,
            )
            with transaction.atomic():
                order.subscription = create_subscription_for_order(order)
                order.save()
            message = (
                f"Assalam-o-Alaikum! I would like to order for {order.customer_name}. "
                f"Meals: {selected_slot_names(order)}. Start: {order.order_date}. "
                f"Duration: {order.duration_days} day(s). Total: PKR {order.total_amount}. "
                f"Address: {order.address}. Notes: {order.notes or 'None'}"
            )
            queue_message(order.whatsapp_number or order.phone_number, message, order=order)
            admin_number = settings.WHATSAPP_ADMIN_NUMBER
            if admin_number and admin_number != (order.whatsapp_number or order.phone_number):
                queue_message(
                    admin_number,
                    f"New SadaBox order #{order.pk}: {order.customer_name}, "
                    f"{selected_slot_names(order)}, {order.service_area.area_name}, "
                    f"PKR {order.total_amount}. Call {order.phone_number}.",
                    order=order,
                )
            messages.success(request, "Your order request has been received. We will contact you shortly.")
            return render(
                request,
                "meals/order_success.html",
                {"order": order, "whatsapp_url": whatsapp_url(message)},
            )
    else:
        form = MealOrderForm(
            initial={
                "frequency_type": MealOrder.Frequency.ONE_TIME,
                "order_date": timezone.localdate(),
                "duration_days": 1,
            }
        )
    return render(request, "meals/order.html", {"form": form})


@login_required
@user_passes_test(lambda user: user.is_staff)
def ledger(request):
    bills = MonthlyBill.objects.select_related(
        "subscription", "subscription__service_area"
    ).prefetch_related("payments")
    return render(request, "meals/ledger.html", {"bills": bills})


@login_required
@user_passes_test(lambda user: user.is_staff)
def dispatch(request):
    orders = MealOrder.objects.select_related("service_area", "rider").filter(
        order_date=timezone.localdate()
    )
    riders = Rider.objects.filter(is_active=True)
    return render(
        request, "meals/dispatch.html",
        {
            "orders": orders,
            "riders": riders,
            "breakfast_count": orders.filter(includes_breakfast=True).count(),
            "lunch_count": orders.filter(includes_lunch=True).count(),
            "dinner_count": orders.filter(includes_dinner=True).count(),
        },
    )


def manifest(request):
    return JsonResponse(
        {
            "name": "SadaBox - Ghar Ka Khana & Homemade Tiffin Service",
            "short_name": "SadaBox",
            "start_url": "/",
            "scope": "/",
            "display": "standalone",
            "background_color": "#fffaf2",
            "theme_color": "#2d684c",
            "icons": [
                {"src": "/static/meals/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"}
            ],
        }
    )


def robots_txt(request):
    sitemap_url = request.build_absolute_uri(reverse("sitemap"))
    content = "\n".join(
        (
            "User-agent: *",
            "Allow: /",
            "Disallow: /admin/",
            "Disallow: /api/",
            f"Sitemap: {sitemap_url}",
            "",
        )
    )
    return HttpResponse(content, content_type="text/plain")


def service_worker(request):
    from django.conf import settings
    from pathlib import Path

    content = (Path(settings.BASE_DIR) / "static" / "meals" / "service-worker.js").read_text(
        encoding="utf-8"
    )
    response = HttpResponse(content, content_type="application/javascript")
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-cache"
    return response


@require_POST
def toggle_language(request):
    code = request.POST.get("language")
    if code not in {"en", "ur"}:
        return HttpResponseBadRequest("Unsupported language.")
    request.session["django_language"] = code
    next_url = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        next_url = "/"
    response = redirect(next_url)
    response.set_cookie("django_language", code, samesite="Lax")
    return response


@login_required
@require_POST
def staff_logout(request):
    logout(request)
    return render(request, "meals/logout.html")


def selected_slot_names(order):
    return ", ".join(
        name for field, name in (
            ("includes_breakfast", "Breakfast"),
            ("includes_lunch", "Lunch"),
            ("includes_dinner", "Dinner"),
        ) if getattr(order, field)
    )


def whatsapp_url(message):
    return f"https://wa.me/923401787064?text={quote(message)}"
