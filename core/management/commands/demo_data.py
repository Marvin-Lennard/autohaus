"""NUR FÜR LOKALE TESTS: erzeugt deutlich gekennzeichnete Beispieldaten.

Beispielfahrzeuge werden als „Beispieldatensatz“ markiert, öffentlich mit einem Hinweis versehen,
nicht in die Sitemap aufgenommen und mit noindex ausgeliefert. Vor dem Livegang entfernen:

    python manage.py demo_data --remove
"""
import io
import random
from datetime import date, time

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from PIL import Image, ImageDraw, ImageFilter

from core.models import Department, OpeningHours
from vehicles.models import Vehicle, VehicleImage
from workshop.models import ServiceCategory, ServiceItem

DEMO = [
    dict(make="Demomarke", model="Modell A", variant="Kombi Business", condition="gebraucht", body_type="kombi",
         first_registration=date(2021, 3, 1), mileage_km=48500, fuel="diesel", transmission="automatik", power_kw=110,
         displacement_ccm=1968, drive="front", exterior_color="Graphitgrau Metallic", interior="Stoff Anthrazit",
         doors=5, seats=5, emission_class="Euro 6d", price=24990, vat_type="ausweisbar", is_featured=True,
         previous_owners=1, accident_free=True, color=(92, 98, 108)),
    dict(make="Demomarke", model="Modell S", variant="Limousine Premium", condition="neu", body_type="limousine",
         mileage_km=10, fuel="elektro", transmission="automatik", power_kw=210, drive="heck",
         exterior_color="Polarweiß", interior="Leder Schwarz", doors=4, seats=5, price=52900, vat_type="ausweisbar",
         power_consumption_combined=16.4, co2_emissions=0, co2_class="A", electric_range_km=520, is_featured=True,
         color=(228, 229, 231)),
    dict(make="Beispielwerk", model="Cross", variant="SUV Allrad", condition="jahreswagen", body_type="suv",
         first_registration=date(2024, 6, 1), mileage_km=12900, fuel="plugin_hybrid", transmission="automatik",
         power_kw=165, displacement_ccm=1498, drive="allrad", exterior_color="Tiefblau Metallic",
         interior="Teilleder Grau", doors=5, seats=5, emission_class="Euro 6e", price=41750, vat_type="ausweisbar",
         consumption_combined=1.2, power_consumption_combined=17.8, co2_emissions=27, co2_class="B",
         electric_range_km=68, color=(36, 58, 96)),
    dict(make="Beispielwerk", model="City", variant="Kleinwagen Style", condition="gebraucht", body_type="kleinwagen",
         first_registration=date(2019, 9, 1), mileage_km=67300, fuel="benzin", transmission="schaltgetriebe",
         power_kw=70, displacement_ccm=999, drive="front", exterior_color="Rot", interior="Stoff Schwarz", doors=5,
         seats=5, emission_class="Euro 6d-TEMP", price=11490, vat_type="differenz", previous_owners=2,
         accident_free=True, color=(150, 32, 36)),
    dict(make="Musterauto", model="Coupé GT", variant="Sport", condition="gebraucht", body_type="coupe",
         first_registration=date(2020, 5, 1), mileage_km=31200, fuel="benzin", transmission="automatik",
         power_kw=245, displacement_ccm=2998, drive="heck", exterior_color="Schwarz Metallic",
         interior="Leder Cognac", doors=2, seats=4, emission_class="Euro 6d", price=46800, vat_type="ausweisbar",
         previous_owners=1, accident_free=True, color=(24, 25, 28)),
    dict(make="Musterauto", model="Van", variant="Family 7-Sitzer", condition="vorfuehrwagen", body_type="van",
         first_registration=date(2025, 2, 1), mileage_km=4800, fuel="hybrid", transmission="automatik", power_kw=145,
         displacement_ccm=1987, drive="front", exterior_color="Silber Metallic", interior="Stoff Grau", doors=5,
         seats=7, emission_class="Euro 6e", price=38900, vat_type="ausweisbar", consumption_combined=5.3,
         co2_emissions=121, co2_class="D", color=(170, 174, 180)),
]

FEATURES = dict(
    features_special="Navigationssystem\nSitzheizung vorn\nRückfahrkamera\nLED-Scheinwerfer\nEinparkhilfe vorn & hinten",
    features_standard="Klimaautomatik\nElektrische Fensterheber\nZentralverriegelung mit Funk",
    features_safety="Notbremsassistent\nSpurhalteassistent\nVerkehrszeichenerkennung\nISOFIX",
    features_comfort="Tempomat\nMultifunktionslenkrad\nKeyless Start",
    features_multimedia="Touchscreen\nApple CarPlay / Android Auto\nBluetooth-Freisprecheinrichtung\nDAB+",
)


def _render(color, variant: int) -> bytes:
    """Zeichnet ein neutrales Beispielbild (stilisierte Silhouette, kein reales Fahrzeug)."""
    w, h, s = 1600, 1000, 2
    img = Image.new("RGB", (w * s, h * s))
    d = ImageDraw.Draw(img)
    top, bottom = (58, 60, 66), (20, 21, 24)
    if variant % 2:
        top, bottom = (232, 233, 235), (196, 198, 202)
    for y in range(h * s):
        t = y / (h * s)
        d.line([(0, y), (w * s, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    cx, base = w * s // 2 + (variant - 1) * 60 * s, int(h * s * 0.70)
    d.ellipse([cx - 640 * s, base - 30 * s, cx + 640 * s, base + 50 * s], fill=(10, 10, 12))
    img = img.filter(ImageFilter.GaussianBlur(28))
    d = ImageDraw.Draw(img)
    body = [(cx - 600 * s, base - 40 * s), (cx - 610 * s, base - 150 * s), (cx - 520 * s, base - 200 * s),
            (cx - 260 * s, base - 230 * s), (cx - 120 * s, base - 360 * s), (cx + 220 * s, base - 365 * s),
            (cx + 380 * s, base - 240 * s), (cx + 580 * s, base - 200 * s), (cx + 620 * s, base - 120 * s),
            (cx + 610 * s, base - 40 * s)]
    d.polygon(body, fill=color)
    shade = tuple(max(0, c - 40) for c in color)
    d.polygon([(cx - 600 * s, base - 40 * s), (cx + 610 * s, base - 40 * s), (cx + 615 * s, base - 95 * s),
               (cx - 605 * s, base - 95 * s)], fill=shade)
    glass = (34, 40, 48) if variant % 2 == 0 else (60, 70, 82)
    d.polygon([(cx - 210 * s, base - 235 * s), (cx - 95 * s, base - 335 * s), (cx + 200 * s, base - 338 * s),
               (cx + 330 * s, base - 240 * s)], fill=glass)
    for wx in (cx - 380 * s, cx + 380 * s):
        d.ellipse([wx - 115 * s, base - 120 * s, wx + 115 * s, base + 110 * s], fill=(14, 14, 16))
        d.ellipse([wx - 70 * s, base - 75 * s, wx + 70 * s, base + 65 * s], fill=(150, 152, 158))
        d.ellipse([wx - 22 * s, base - 27 * s, wx + 22 * s, base + 17 * s], fill=(60, 62, 66))
    img = img.resize((w, h), Image.LANCZOS)
    d = ImageDraw.Draw(img)
    d.rectangle([24, 24, 300, 70], fill=(255, 255, 255))
    d.text((40, 36), "BEISPIELBILD", fill=(20, 20, 20))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=88)
    return out.getvalue()


class Command(BaseCommand):
    help = "Erzeugt (oder entfernt mit --remove) gekennzeichnete Beispieldaten für lokale Tests."

    def add_arguments(self, parser):
        parser.add_argument("--remove", action="store_true", help="Alle Beispielfahrzeuge löschen")
        parser.add_argument("--hours", action="store_true",
                            help="Zusätzlich Test-Öffnungszeiten anlegen (nur wenn noch keine existieren)")
        parser.add_argument("--services", action="store_true",
                            help="Zusätzlich alle vorbereiteten Werkstattleistungen zu Testzwecken aktivieren")

    def handle(self, *args, remove=False, hours=False, services=False, **options):
        if remove:
            n, _ = Vehicle.objects.filter(is_demo=True).delete()
            self.stdout.write(self.style.SUCCESS(f"{n} Beispieldatensätze entfernt."))
            return

        self.stdout.write(self.style.WARNING("ACHTUNG: Beispieldaten nur für lokale Tests verwenden!"))
        random.seed(7)
        for i, raw in enumerate(DEMO):
            data = dict(raw)
            color = data.pop("color")
            if Vehicle.objects.filter(is_demo=True, make=data["make"], model=data["model"]).exists():
                continue
            v = Vehicle.objects.create(
                **data, **FEATURES, is_demo=True, status="veroeffentlicht", internal_number=f"DEMO-{i + 1:03d}",
                description="BEISPIELDATENSATZ – dies ist kein echtes Fahrzeugangebot. Er dient nur zum Testen der "
                            "Darstellung und Funktionen.",
                warranty="[Platzhalter Garantietext]", financing_available=i % 2 == 0, trade_in_available=True)
            for n in range(3):
                img = VehicleImage(vehicle=v, order=n, is_main=(n == 0))
                img.image.save(f"demo-{v.pk}-{n}.jpg", ContentFile(_render(color, n)), save=False)
                img.save()
        self.stdout.write(self.style.SUCCESS("Beispielfahrzeuge angelegt (gekennzeichnet als Beispiel)."))

        if hours and not OpeningHours.objects.exists():
            for wd in range(5):
                OpeningHours.objects.create(department=Department.SALES, weekday=wd, opens=time(9), closes=time(18))
                OpeningHours.objects.create(department=Department.WORKSHOP, weekday=wd, opens=time(7, 30),
                                            closes=time(12))
                OpeningHours.objects.create(department=Department.WORKSHOP, weekday=wd, opens=time(13),
                                            closes=time(17))
            OpeningHours.objects.create(department=Department.SALES, weekday=5, opens=time(10), closes=time(14))
            self.stdout.write(self.style.SUCCESS("Test-Öffnungszeiten angelegt – bitte durch echte Zeiten ersetzen."))

        if services:
            ServiceCategory.objects.update(is_active=True)
            ServiceItem.objects.update(is_active=True)
            from django.core.cache import cache

            cache.delete("nav_services_v1")
            self.stdout.write(self.style.WARNING("Alle Werkstattleistungen zu Testzwecken aktiviert – vor dem "
                                                 "Livegang im Verwaltungsbereich prüfen!"))
