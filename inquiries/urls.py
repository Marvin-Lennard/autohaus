from django.urls import path

from . import views

app_name = "inquiries"

urlpatterns = [
    path("danke/", views.thanks, name="thanks"),
]
