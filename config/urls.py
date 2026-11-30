from django.conf import settings
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path

from core.sitemaps import SITEMAPS
from core import views as core_views

admin.site.site_header = "Systemadministration"
admin.site.site_title = "Systemadministration"

urlpatterns = [
    path("", include("core.urls")),
    path("fahrzeuge/", include("vehicles.urls")),
    path("werkstatt/", include("workshop.urls")),
    path("termin/", include("bookings.urls")),
    path("anfrage/", include("inquiries.urls")),
    path("verwaltung/", include("dashboard.urls")),
    path("systemadmin/", admin.site.urls),
    path("sitemap.xml", sitemap, {"sitemaps": SITEMAPS}, name="sitemap"),
    path("robots.txt", core_views.robots_txt, name="robots"),
]

handler404 = "core.views.error_404"
handler500 = "core.views.error_500"

if settings.DEBUG:
    from django.conf.urls.static import static

    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
