from django.urls import path

from . import views

app_name = "bookings"

urlpatterns = [
    path("", views.choose, name="choose"),
    path("verkauf/", views.sales, name="sales"),
    path("werkstatt/", views.workshop, name="workshop"),
    path("bestaetigung/", views.done, name="done"),
    path("api/tage/", views.api_days, name="api_days"),
    path("api/zeiten/", views.api_slots, name="api_slots"),
]
