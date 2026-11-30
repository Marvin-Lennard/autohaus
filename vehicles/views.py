from django.core.paginator import Paginator
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from core.context_processors import whatsapp_url
from core.models import SiteSettings
from core.seo import absolute, breadcrumbs
from inquiries.forms import InquiryForm
from inquiries.services import submit_inquiry
from workshop.models import ServiceCategory

from .filters import SORT_CHOICES, VehicleSearchForm
from .models import Status, Vehicle, VehicleImage
from .seo import vehicle_json_ld

PAGE_SIZE = 12


def with_images(qs):
    return qs.prefetch_related(Prefetch("images", queryset=VehicleImage.objects.order_by("-is_main", "order", "id")))


def vehicle_list(request):
    form = VehicleSearchForm(request.GET or None)
    qs = with_images(form.filter())
    paginator = Paginator(qs, PAGE_SIZE)
    page = paginator.get_page(request.GET.get("seite"))
    site = SiteSettings.load()
    city = f" in {site.city}" if site.city else ""
    return render(request, "vehicles/list.html", {
        "form": form,
        "page": page,
        "total": paginator.count,
        "sort_choices": SORT_CHOICES,
        "models_by_make": form.models_by_make(),
        "meta_title": f"Fahrzeugangebote – Neu- und Gebrauchtwagen{city}",
        "meta_description": f"Aktuelle Neu- und Gebrauchtwagen bei {site.company_name}{city}. "
                            f"Fahrzeuge suchen, filtern und direkt anfragen.",
        "noindex": bool(request.GET.dict().keys() - {"seite"}),  # Filterkombinationen nicht indexieren
        "json_ld": [breadcrumbs([("Startseite", "/"), ("Fahrzeuge", reverse("vehicles:list"))])],
    })


def vehicle_detail(request, slug):
    vehicle = get_object_or_404(with_images(Vehicle.objects.all()), slug=slug)
    if not vehicle.is_public:
        # Verkaufte, deaktivierte und Entwurfs-Fahrzeuge sind öffentlich nicht als Angebot sichtbar.
        # Mitarbeitende mit Berechtigung erhalten eine Vorschau.
        if request.user.is_authenticated and request.user.has_perm("vehicles.view_vehicle"):
            pass
        elif vehicle.status == Status.SOLD:
            return render(request, "vehicles/sold.html", {"vehicle": vehicle, "noindex": True}, status=410)
        else:
            return render(request, "404.html", status=404)

    form = InquiryForm(request.POST or None, mode="vehicle",
                       initial={"message": f"Ich interessiere mich für den {vehicle.full_title}. "
                                           f"Bitte kontaktieren Sie mich."})
    if request.method == "POST":
        if not vehicle.is_public:
            form.add_error(None, "Dieses Fahrzeug ist nicht mehr verfügbar.")
        elif submit_inquiry(request, form, vehicle=vehicle):
            return redirect("inquiries:thanks")

    site = SiteSettings.load()
    images = list(vehicle.images.all())
    similar = with_images(Vehicle.objects.available().exclude(pk=vehicle.pk).filter(make=vehicle.make))[:3]
    if len(similar) < 3:
        similar = with_images(Vehicle.objects.available().exclude(pk=vehicle.pk)
                              .filter(body_type=vehicle.body_type))[:3]
    city = f" in {site.city}" if site.city else ""
    ps = f", {vehicle.power_ps} PS" if vehicle.power_ps else ""
    services = ServiceCategory.objects.public()[:4]
    return render(request, "vehicles/detail.html", {
        "vehicle": vehicle,
        "images": images,
        "form": form,
        "similar": similar,
        "services": services,
        "whatsapp_link": whatsapp_url(site, f"Hallo, ich interessiere mich für den {vehicle.full_title}"
                                            f"{' (Nr. ' + vehicle.internal_number + ')' if vehicle.internal_number else ''}: "
                                            f"{absolute(vehicle.get_absolute_url())}"),
        "meta_title": vehicle.meta_title or f"{vehicle.full_title} – {vehicle.get_condition_display()}{city}",
        "meta_description": vehicle.meta_description or (
            f"{vehicle.full_title}{ps}, {vehicle.get_fuel_display()}, {vehicle.get_transmission_display()}"
            f"{', EZ ' + vehicle.first_registration.strftime('%m/%Y') if vehicle.first_registration else ''}"
            f". Jetzt bei {site.company_name}{city} anfragen oder Probefahrt vereinbaren."),
        "og_image": absolute(images[0].image.url) if images else "",
        "noindex": not vehicle.is_public or vehicle.is_demo,
        "json_ld": [vehicle_json_ld(vehicle, images, site),
                    breadcrumbs([("Startseite", "/"), ("Fahrzeuge", reverse("vehicles:list")),
                                 (vehicle.full_title, vehicle.get_absolute_url())])],
    })
