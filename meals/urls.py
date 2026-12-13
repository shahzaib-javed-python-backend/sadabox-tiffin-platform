from django.urls import path

from . import api_views, views

urlpatterns = [
    path("", views.home, name="home"),
    path("order/", views.order_create, name="order_create"),
    path("ledger/", views.ledger, name="ledger"),
    path("dispatch/", views.dispatch, name="dispatch"),
    path("language/", views.toggle_language, name="toggle_language"),
    path("staff/logout/", views.staff_logout, name="staff_logout"),
    path("manifest.json", views.manifest, name="manifest"),
    path("sw.js", views.service_worker, name="service_worker"),
    path("robots.txt", views.robots_txt, name="robots_txt"),
    path("api/menu/", api_views.menu_data, name="api_menu"),
    path("api/dashboard/", api_views.dashboard_data, name="api_dashboard"),
    path("api/sync/orders/", api_views.sync_order, name="api_sync_order"),
    path("api/sync/assignments/", api_views.sync_assignment, name="api_sync_assignment"),
    path("api/sync/payments/", api_views.sync_payment, name="api_sync_payment"),
    path("api/notifications/flush/", api_views.flush_notifications, name="api_flush_notifications"),
]
