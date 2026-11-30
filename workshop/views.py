from django.db.models import Prefetch
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from core.context_processors import whatsapp_url
from core.models import Department, Highlight, SiteSettings, TeamMember
from core.seo import absolute, breadcrumbs, faq_page, local_business
from inquiries.forms import InquiryForm
from inquiries.services import submit_inquiry
from vehicles.models import Vehicle

from .models import ServiceCategory, ServiceFAQ, ServiceItem


def _public_categories():
    return ServiceCategory.objects.public().prefetch_related(
        Prefetch("items", queryset=ServiceItem.objects.filter(is_active=True), to_attr="public_items"))


def index(request):
    site = SiteSettings.load()
    city = f" in {site.city}" if site.city else ""
    categories = list(_public_categories())
    return render(request, "workshop/index.html", {
        "categories": categories,
        "highlights": Highlight.objects.filter(is_active=True, place="workshop"),
        "team": TeamMember.objects.filter(is_active=True, department__in=[Department.WORKSHOP, ""]),
        "steps": site.process_steps(),
        "vehicle_count": Vehicle.objects.available().count(),
        "whatsapp_link": whatsapp_url(site, "Hallo, ich habe eine Frage zu einem Werkstatttermin:"),
        "meta_title": f"Kfz-Werkstatt{city} – {site.workshop_title}",
        "meta_description": (f"Ihre Autowerkstatt{city}: "
                             + (", ".join(c.name for c in categories[:4]) or "Service und Reparatur")
                             + f". Jetzt online einen Werkstatttermin bei {site.company_name} anfragen."),
        "json_ld": [local_business(site),
                    breadcrumbs([("Startseite", "/"), ("Werkstatt & Service", reverse("workshop:index"))])],
    })


def detail(request, slug):
    category = get_object_or_404(ServiceCategory, slug=slug)
    is_staff_preview = request.user.is_authenticated and request.user.has_perm("workshop.view_servicecategory")
    if not category.is_public and not is_staff_preview:
        # Nicht freigegebene Leistungen dürfen öffentlich nicht erscheinen
        raise Http404
    items = list(category.items.filter(is_active=True))
    faqs = list(category.faqs.filter(is_active=True))

    form = InquiryForm(request.POST or None, mode="workshop")
    if request.method == "POST":
        if not category.is_public:
            form.add_error(None, "Diese Leistung wird derzeit nicht angeboten.")
        elif submit_inquiry(request, form, service=category):
            return redirect("inquiries:thanks")

    site = SiteSettings.load()
    city = f" in {site.city}" if site.city else ""
    others = list(_public_categories().exclude(pk=category.pk)[:6])
    service_ld = {
        "@context": "https://schema.org",
        "@type": "Service",
        "name": category.name,
        "serviceType": category.name,
        "description": category.short_description or category.description[:300],
        "provider": {"@id": absolute("/werkstatt/#werkstatt")},
        "areaServed": site.city or None,
        "url": absolute(category.get_absolute_url()),
        "hasOfferCatalog": {
            "@type": "OfferCatalog", "name": category.name,
            "itemListElement": [{"@type": "Offer", "itemOffered": {"@type": "Service", "name": i.name}}
                                for i in items],
        } if items else None,
    }
    from core.seo import _clean

    return render(request, "workshop/detail.html", {
        "category": category,
        "items": items,
        "faqs": faqs,
        "others": others,
        "form": form,
        "preview": not category.is_public,
        "whatsapp_link": whatsapp_url(site, f"Hallo, ich interessiere mich für folgende Werkstattleistung: "
                                            f"{category.name}"),
        "meta_title": category.meta_title or f"{category.name}{city} – Kfz-Werkstatt {site.company_name}",
        "meta_description": category.meta_description or (
            (category.short_description or f"{category.name} in unserer Werkstatt")
            + f". Jetzt Termin{city} online anfragen."),
        "og_image": absolute(category.image.url) if category.image else "",
        "noindex": not category.is_public,
        "json_ld": [_clean(service_ld), faq_page(faqs),
                    breadcrumbs([("Startseite", "/"), ("Werkstatt & Service", reverse("workshop:index")),
                                 (category.name, category.get_absolute_url())])],
    })
