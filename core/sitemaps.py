from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from vehicles.models import Vehicle
from workshop.models import ServiceCategory


class AbsoluteSitemap(Sitemap):
    """Nutzt SITE_URL statt der Django-„Sites“-App."""

    def get_urls(self, page=1, site=None, protocol=None):
        from urllib.parse import urlsplit

        parts = urlsplit(settings.SITE_URL)

        class _Site:
            domain = parts.netloc
            name = parts.netloc

        return super().get_urls(page=page, site=_Site(), protocol=parts.scheme or "https")


class StaticSitemap(AbsoluteSitemap):
    changefreq = "weekly"

    def items(self):
        return ["core:home", "vehicles:list", "workshop:index", "core:about", "core:contact", "bookings:choose",
                "core:impressum", "core:privacy"]

    def location(self, item):
        return reverse(item)

    def priority(self, item):
        return {"core:home": 1.0, "vehicles:list": 0.9, "workshop:index": 0.9}.get(item, 0.5)


class VehicleSitemap(AbsoluteSitemap):
    changefreq = "daily"
    priority = 0.8

    def items(self):
        return Vehicle.objects.public().filter(is_demo=False)

    def lastmod(self, obj):
        return obj.updated_at


class ServiceSitemap(AbsoluteSitemap):
    changefreq = "monthly"
    priority = 0.8

    def items(self):
        return ServiceCategory.objects.public()

    def lastmod(self, obj):
        return obj.updated_at


SITEMAPS = {"seiten": StaticSitemap, "fahrzeuge": VehicleSitemap, "werkstatt": ServiceSitemap}
