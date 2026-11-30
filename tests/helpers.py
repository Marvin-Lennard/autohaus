import io
import time
from datetime import date, time as dtime, timedelta

from django.contrib.auth.models import Group, User
from django.core import signing
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from PIL import Image

from core.models import Department, OpeningHours, SiteSettings
from core.security import _SIGNER_SALT
from vehicles.models import Vehicle


def old_token(seconds=30):
    """Signierter Zeitstempel, als wäre das Formular vor `seconds` Sekunden geladen worden."""
    return signing.dumps(time.time() - seconds, salt=_SIGNER_SALT)


def image_file(name="bild.png", size=(800, 600), color=(120, 120, 130), fmt="PNG"):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, fmt)
    return SimpleUploadedFile(name, buf.getvalue(), content_type=f"image/{fmt.lower()}")


def next_weekday(min_days=3, weekday=None):
    d = date.today() + timedelta(days=min_days)
    while d.weekday() > 4 or (weekday is not None and d.weekday() != weekday):
        d += timedelta(days=1)
    return d


def make_vehicle(**kw):
    data = dict(make="Testmarke", model="Alpha", variant="Basis", condition="gebraucht", body_type="kombi",
                first_registration=date(2020, 1, 1), mileage_km=50000, fuel="diesel", transmission="automatik",
                power_kw=100, price=20000, status="veroeffentlicht")
    data.update(kw)
    return Vehicle.objects.create(**data)


@override_settings(MEDIA_ROOT="test_media", PRIVATE_MEDIA_ROOT="test_private_media",
                   SITE_URL="https://autohaus.example")
class BaseTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("init_autohaus", verbosity=0)
        site = SiteSettings.load()
        site.company_name = "Autohaus Test"
        site.city = "Teststadt"
        site.street = "Teststraße 1"
        site.postal_code = "12345"
        site.email = "info@autohaus.example"
        site.phone = "+49 123 456789"
        site.whatsapp_number = "491701234567"
        site.booking_lead_hours = 24
        site.save()
        for wd in range(5):
            OpeningHours.objects.create(department=Department.SALES, weekday=wd, opens=dtime(9), closes=dtime(12))
            OpeningHours.objects.create(department=Department.WORKSHOP, weekday=wd, opens=dtime(8), closes=dtime(10))

    def setUp(self):
        cache.clear()

    def tearDown(self):
        import shutil

        shutil.rmtree("test_media", ignore_errors=True)
        shutil.rmtree("test_private_media", ignore_errors=True)

    @staticmethod
    def user(role, username=None):
        u = User.objects.create_user(username or f"user-{role.lower()}", password="Sicheres-Passwort-123")
        u.groups.add(Group.objects.get(name=role))
        return u
