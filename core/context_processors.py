from datetime import date
from urllib.parse import quote

from django.core.cache import cache

from .models import Department, OpeningHours, SiteSettings, Weekday


def opening_hours_table(department: str) -> list[dict]:
    rows = {wd: [] for wd in Weekday.values}
    for oh in OpeningHours.objects.filter(department=department):
        rows[oh.weekday].append(f"{oh.opens:%H:%M}–{oh.closes:%H:%M}")
    return [
        {"day": Weekday(wd).label, "short": Weekday(wd).label[:2], "times": ", ".join(t) if t else "geschlossen",
         "closed": not t, "weekday": wd}
        for wd, t in rows.items()
    ]


def opening_hours_cached():
    data = cache.get("opening_hours_v1")
    if data is None:
        data = {
            "sales": opening_hours_table(Department.SALES),
            "workshop": opening_hours_table(Department.WORKSHOP),
        }
        data["any"] = any(not r["closed"] for r in data["sales"] + data["workshop"])
        cache.set("opening_hours_v1", data, 300)
    return data


def whatsapp_url(site: SiteSettings, message: str = "") -> str:
    if not site.whatsapp_digits:
        return ""
    url = f"https://wa.me/{site.whatsapp_digits}"
    if message:
        url += "?text=" + quote(message)
    return url


def site(request):
    from workshop.models import ServiceCategory

    s = SiteSettings.load()
    nav_services = cache.get("nav_services_v1")
    if nav_services is None:
        nav_services = list(ServiceCategory.objects.public().values("name", "slug"))
        cache.set("nav_services_v1", nav_services, 300)
    from django.conf import settings

    return {
        "SITE_URL": settings.SITE_URL,
        "site": s,
        "opening_hours": opening_hours_cached(),
        "nav_services": nav_services,
        "whatsapp_default_url": whatsapp_url(s, f"Hallo {s.company_name}, ich habe eine Frage:"),
        "current_year": str(date.today().year),  # als Text, sonst „2.026“ durch Tausendertrennung
    }
