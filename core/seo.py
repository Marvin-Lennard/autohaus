"""Strukturierte Daten (schema.org, JSON-LD)."""
from django.conf import settings

from .context_processors import opening_hours_cached
from .models import Department, OpeningHours, SiteSettings

SCHEMA_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def absolute(url: str) -> str:
    if not url:
        return ""
    return url if url.startswith("http") else f"{settings.SITE_URL}{url}"


def _opening_specs(department: str) -> list[dict]:
    return [
        {
            "@type": "OpeningHoursSpecification",
            "dayOfWeek": SCHEMA_DAYS[oh.weekday],
            "opens": oh.opens.strftime("%H:%M"),
            "closes": oh.closes.strftime("%H:%M"),
        }
        for oh in OpeningHours.objects.filter(department=department)
    ]


def _address(site: SiteSettings) -> dict | None:
    if not site.has_address:
        return None
    return {
        "@type": "PostalAddress",
        "streetAddress": site.street,
        "postalCode": site.postal_code,
        "addressLocality": site.city,
        "addressRegion": site.region or None,
        "addressCountry": "DE",
    }


def _clean(d):
    if isinstance(d, dict):
        return {k: _clean(v) for k, v in d.items() if v not in (None, "", [], {})}
    if isinstance(d, list):
        return [_clean(v) for v in d]
    return d


def local_business(site: SiteSettings | None = None) -> dict:
    site = site or SiteSettings.load()
    base = {
        "url": settings.SITE_URL + "/",
        "telephone": site.phone,
        "email": site.email,
        "address": _address(site),
        "image": absolute(site.hero_image.url) if site.hero_image else None,
        "logo": absolute(site.logo.url) if site.logo else None,
        "sameAs": [l["url"] for l in site.social_links()],
    }
    if site.latitude and site.longitude:
        base["geo"] = {"@type": "GeoCoordinates", "latitude": float(site.latitude), "longitude": float(site.longitude)}
    dealer = {
        "@context": "https://schema.org",
        "@type": "AutoDealer",
        "@id": settings.SITE_URL + "/#autohaus",
        "name": site.company_name,
        "description": site.meta_description or site.tagline,
        "openingHoursSpecification": _opening_specs(Department.SALES),
        **base,
    }
    repair = {
        "@type": "AutoRepair",
        "@id": settings.SITE_URL + "/werkstatt/#werkstatt",
        "name": f"{site.company_name} – Werkstatt",
        "openingHoursSpecification": _opening_specs(Department.WORKSHOP),
        **base,
        "telephone": site.phone_workshop_display,
    }
    dealer["department"] = [repair]
    return _clean(dealer)


def breadcrumbs(items: list[tuple[str, str]]) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name, "item": absolute(url)}
            for i, (name, url) in enumerate(items)
        ],
    }


def faq_page(faqs) -> dict | None:
    faqs = list(faqs)
    if not faqs:
        return None
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": f.question, "acceptedAnswer": {"@type": "Answer", "text": f.answer}}
            for f in faqs
        ],
    }


__all__ = ["local_business", "breadcrumbs", "faq_page", "absolute", "opening_hours_cached", "_clean"]
