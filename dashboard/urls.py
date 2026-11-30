from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("passwort/", views.PasswordChangeView.as_view(), name="password_change"),
    path("", views.home, name="home"),

    path("fahrzeuge/", views.vehicle_list, name="vehicles"),
    path("fahrzeuge/neu/", views.vehicle_create, name="vehicle_add"),
    path("fahrzeuge/import/", views.vehicle_import, name="vehicle_import"),
    path("fahrzeuge/import/vorlage.csv", views.vehicle_import_template, name="vehicle_import_template"),
    path("fahrzeuge/<int:pk>/", views.vehicle_edit, name="vehicle_edit"),
    path("fahrzeuge/<int:pk>/loeschen/", views.vehicle_delete, name="vehicle_delete"),
    path("fahrzeuge/<int:pk>/aktion/", views.vehicle_quick, name="vehicle_quick"),
    path("fahrzeuge/<int:pk>/bilder/", views.vehicle_images_upload, name="vehicle_images_upload"),
    path("fahrzeuge/<int:pk>/bilder/reihenfolge/", views.vehicle_images_sort, name="vehicle_images_sort"),
    path("bilder/<int:pk>/", views.vehicle_image_action, name="vehicle_image_action"),

    path("termine/", views.appointment_list, name="appointments"),
    path("termine/<int:pk>/", views.appointment_detail, name="appointment_detail"),
    path("termine/<int:pk>/zeiten/", views.appointment_slots, name="appointment_slots"),
    path("termine/<int:pk>/loeschen/", views.appointment_delete, name="appointment_delete"),
    path("termine/bild/<int:pk>/", views.appointment_image, name="appointment_image"),

    path("anfragen/", views.inquiry_list, name="inquiries"),
    path("anfragen/<int:pk>/", views.inquiry_detail, name="inquiry_detail"),
    path("anfragen/<int:pk>/loeschen/", views.inquiry_delete, name="inquiry_delete"),

    path("werkstatt/", views.service_list, name="services"),
    path("werkstatt/neu/", views.service_create, name="service_add"),
    path("werkstatt/<int:pk>/", views.service_edit, name="service_edit"),
    path("werkstatt/<int:pk>/umschalten/", views.service_toggle, name="service_toggle"),
    path("werkstatt/<int:pk>/loeschen/", views.service_delete, name="service_delete"),

    path("einstellungen/", views.settings_view, name="settings"),
    path("oeffnungszeiten/", views.opening_hours, name="opening_hours"),

    path("benutzer/", views.user_list, name="users"),
    path("benutzer/neu/", views.user_create, name="user_add"),
    path("benutzer/<int:pk>/", views.user_edit, name="user_edit"),
]

_SLUGS = {"closed_days": "schliesstage", "highlights": "vorteile", "team": "team",
          "appointment_types": "terminarten"}
for key, (list_v, create_v, update_v, delete_v) in views.CRUD.items():
    slug = _SLUGS[key]
    urlpatterns += [
        path(f"{slug}/", list_v, name=key),
        path(f"{slug}/neu/", create_v, name=f"{key}_add"),
        path(f"{slug}/<int:pk>/", update_v, name=f"{key}_edit"),
        path(f"{slug}/<int:pk>/loeschen/", delete_v, name=f"{key}_delete"),
    ]
