from django.conf import settings
from django.db.models import Prefetch
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET

from inquiries.forms import InquiryForm
from inquiries.services import submit_inquiry
from vehicles.filters import VehicleSearchForm
from vehicles.models import Condition, Vehicle, VehicleImage
from workshop.models import ServiceCategory

from .context_processors import whatsapp_url
from .models import Department, Highlight, SiteSettings, TeamMember
from .seo import breadcrumbs, local_business


def _vehicles():
    return Vehicle.objects.available().prefetch_related(
        Prefetch("images", queryset=VehicleImage.objects.order_by("-is_main", "order", "id")))


def home(request):
    site = SiteSettings.load()
    city = f" in {site.city}" if site.city else ""
    featured = list(_vehicles().filter(is_featured=True)[:6])
    new_cars = list(_vehicles().filter(condition=Condition.NEW).exclude(pk__in=[v.pk for v in featured])[:3])
    latest = list(_vehicles().exclude(pk__in=[v.pk for v in featured + new_cars])[:6])
    return render(request, "core/home.html", {
        "search_form": VehicleSearchForm(),
        "featured": featured,
        "new_cars": new_cars,
        "latest": latest,
        "vehicle_count": Vehicle.objects.available().count(),
        "services": ServiceCategory.objects.public()[:8],
        "highlights": Highlight.objects.filter(is_active=True, place="all")[:6],
        "meta_title": f"{site.company_name} – Autohaus & Kfz-Werkstatt{city}",
        "meta_description": site.meta_description or (
            f"{site.company_name}{city}: Neu- und Gebrauchtwagen, Probefahrt und Beratung sowie eigene "
            f"Kfz-Werkstatt für Inspektion, Reparatur und Service."),
        "json_ld": [local_business(site)],
        "is_home": True,
    })


def about(request):
    site = SiteSettings.load()
    return render(request, "core/about.html", {
        "highlights": Highlight.objects.filter(is_active=True, place="all"),
        "team": TeamMember.objects.filter(is_active=True),
        "meta_title": f"Über uns – {site.company_name}",
        "meta_description": f"Lernen Sie {site.company_name} kennen: Fahrzeugverkauf und Werkstatt"
                            f"{' in ' + site.city if site.city else ''}.",
        "json_ld": [breadcrumbs([("Startseite", "/"), ("Über uns", reverse("core:about"))])],
    })


def contact(request):
    site = SiteSettings.load()
    topic = request.GET.get("thema")
    initial = {"topic": topic} if topic in ("sales", "workshop", "other") else {}
    form = InquiryForm(request.POST or None, mode="contact", initial=initial)
    if request.method == "POST" and submit_inquiry(request, form):
        return redirect("inquiries:thanks")
    maps_query = site.address_line or ""
    return render(request, "core/contact.html", {
        "form": form,
        "maps_query": maps_query,
        "whatsapp_link": whatsapp_url(site, "Hallo, ich habe eine Frage:"),
        "meta_title": f"Kontakt & Anfahrt – {site.company_name}",
        "meta_description": f"So erreichen Sie {site.company_name}"
                            f"{': ' + site.address_line if site.address_line else ''}. Öffnungszeiten, "
                            f"Anfahrt, Kontaktformular und WhatsApp.",
        "json_ld": [local_business(site), breadcrumbs([("Startseite", "/"), ("Kontakt", reverse("core:contact"))])],
    })


def impressum(request):
    site = SiteSettings.load()
    return render(request, "core/legal.html", {"title": "Impressum", "text": site.impressum_text,
                                               "meta_title": f"Impressum – {site.company_name}"})


def privacy(request):
    site = SiteSettings.load()
    return render(request, "core/legal.html", {"title": "Datenschutzerklärung", "text": site.privacy_text,
                                               "meta_title": f"Datenschutz – {site.company_name}",
                                               "show_consent_settings": True})


@require_GET
def robots_txt(request):
    lines = [
        "User-agent: *",
        "Disallow: /verwaltung/",
        "Disallow: /systemadmin/",
        "Disallow: /termin/api/",
        "Disallow: /termin/bestaetigung/",
        "Disallow: /anfrage/",
        "",
        f"Sitemap: {settings.SITE_URL}/sitemap.xml",
    ]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")


def error_404(request, exception=None):
    return render(request, "404.html", {"noindex": True}, status=404)


def error_500(request):
    return render(request, "500.html", status=500)
