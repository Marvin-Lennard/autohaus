from django.core import mail
from django.urls import reverse

from bookings.models import Appointment, AppointmentImage
from core.models import SiteSettings
from inquiries.models import Inquiry
from workshop.models import ServiceCategory

from .helpers import BaseTest, image_file, make_vehicle, next_weekday, old_token


class WorkshopVisibilityTests(BaseTest):
    def test_prepared_services_hidden_until_released(self):
        cat = ServiceCategory.objects.get(slug="reifen-raeder")
        self.assertFalse(ServiceCategory.objects.public().exists())
        self.assertEqual(self.client.get(cat.get_absolute_url()).status_code, 404)
        self.assertNotContains(self.client.get(reverse("workshop:index")), "Reifen und Räder")
        self.assertNotContains(self.client.get(reverse("core:home")), "Reifen und Räder")

        cat.is_active = True
        cat.save()
        # aktiv, aber keine Einzelleistung angeboten → weiterhin nicht öffentlich
        self.assertEqual(self.client.get(cat.get_absolute_url()).status_code, 404)

        item = cat.items.get(name="Reifenwechsel")
        item.is_active = True
        item.save()
        r = self.client.get(cat.get_absolute_url())
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Reifenwechsel")
        self.assertNotContains(r, "Reifeneinlagerung")  # nicht freigegebene Einzelleistung
        self.assertContains(r, "Reifen und Räder in Teststadt")
        self.assertContains(r, '"@type": "Service"')
        self.assertContains(self.client.get(reverse("workshop:index")), "Reifen und Räder")
        self.assertContains(self.client.get(reverse("sitemap")), cat.get_absolute_url())

    def test_workshop_inquiry_assigned_to_service(self):
        cat = ServiceCategory.objects.get(slug="klimaanlage")
        cat.is_active = True
        cat.save()
        cat.items.update(is_active=True)
        r = self.client.post(cat.get_absolute_url(), {
            "first_name": "Ina", "last_name": "Klima", "email": "ina@example.org", "message": "Kühlt nicht",
            "privacy": "on", "form_ts": old_token()})
        self.assertEqual(r.status_code, 302)
        inq = Inquiry.objects.get()
        self.assertEqual(inq.service_category, cat)
        self.assertEqual(inq.department, "workshop")
        self.assertEqual(inq.subject, "Werkstattanfrage: Klimaanlage")
        self.assertIn("Klimaanlage", mail.outbox[0].body)

    def test_dashboard_service_management(self):
        cat = ServiceCategory.objects.get(slug="klimaanlage")
        self.client.force_login(self.user("Werkstatt"))
        items = list(cat.items.all())
        data = {"name": cat.name, "icon": cat.icon, "is_active": "on", "order": 0, "short_description": "Kurz",
                "description": "Lang", "scope": "", "benefits": "Vorteil", "slug": cat.slug,
                "meta_title": "", "meta_description": "",
                "items-TOTAL_FORMS": len(items) + 1, "items-INITIAL_FORMS": len(items),
                "items-MIN_NUM_FORMS": 0, "items-MAX_NUM_FORMS": 1000,
                "faqs-TOTAL_FORMS": 0, "faqs-INITIAL_FORMS": 0, "faqs-MIN_NUM_FORMS": 0, "faqs-MAX_NUM_FORMS": 1000}
        for i, it in enumerate(items):
            data.update({f"items-{i}-id": it.pk, f"items-{i}-category": cat.pk, f"items-{i}-name": it.name,
                         f"items-{i}-order": i})
            if i == 0:
                data[f"items-{i}-is_active"] = "on"
        n = len(items)
        data.update({f"items-{n}-name": "Desinfektion", f"items-{n}-is_active": "on", f"items-{n}-order": 9})
        # FAQ-Formset: vorhandene FAQs übernehmen
        faqs = list(cat.faqs.all())
        data.update({"faqs-TOTAL_FORMS": len(faqs), "faqs-INITIAL_FORMS": len(faqs)})
        for i, fq in enumerate(faqs):
            data.update({f"faqs-{i}-id": fq.pk, f"faqs-{i}-category": cat.pk, f"faqs-{i}-question": fq.question,
                         f"faqs-{i}-answer": fq.answer, f"faqs-{i}-is_active": "on", f"faqs-{i}-order": i})
        r = self.client.post(reverse("dashboard:service_edit", args=[cat.pk]), data)
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["form"].errors)
        cat.refresh_from_db()
        self.assertTrue(cat.is_public)
        self.assertEqual(cat.items.filter(is_active=True).count(), 2)
        self.assertTrue(cat.items.filter(name="Desinfektion").exists())

        self.client.post(reverse("dashboard:service_toggle", args=[cat.pk]))
        cat.refresh_from_db()
        self.assertFalse(cat.is_active)


class ContactAndPrivacyTests(BaseTest):
    def payload(self, **kw):
        data = {"topic": "workshop", "first_name": "Lena", "last_name": "Leser", "email": "lena@example.org",
                "phone": "", "subject": "Frage", "message": "Hallo", "privacy": "on", "form_ts": old_token()}
        data.update(kw)
        return data

    def test_contact_form_saves_and_notifies(self):
        r = self.client.post(reverse("core:contact"), self.payload())
        self.assertRedirects(r, reverse("inquiries:thanks"))
        inq = Inquiry.objects.get()
        self.assertEqual(inq.department, "workshop")
        self.assertIsNotNone(inq.privacy_consent_at)
        self.assertEqual(mail.outbox[0].to, ["info@autohaus.example"])
        self.assertEqual(mail.outbox[0].reply_to, ["lena@example.org"])
        self.assertEqual(mail.outbox[1].to, ["lena@example.org"])
        # Danke-Seite wurde bereits einmal angezeigt (PRG) – erneuter Aufruf leitet zur Startseite
        self.assertRedirects(self.client.get(reverse("inquiries:thanks")), reverse("core:home"))

    def test_thanks_page_content(self):
        r = self.client.post(reverse("core:contact"), self.payload(), follow=True)
        self.assertContains(r, "Vielen Dank für Ihre Nachricht")
        self.assertContains(r, "Eingangsbestätigung wurde an Ihre E-Mail-Adresse gesendet")

    def test_validation_and_spam(self):
        self.assertEqual(self.client.post(reverse("core:contact"), self.payload(privacy="")).status_code, 200)
        self.assertEqual(self.client.post(reverse("core:contact"), self.payload(email="kaputt")).status_code, 200)
        self.assertEqual(self.client.post(reverse("core:contact"), self.payload(website="x")).status_code, 200)
        self.assertEqual(self.client.post(reverse("core:contact"), self.payload(form_ts="manipuliert")).status_code, 200)
        self.assertEqual(self.client.post(reverse("core:contact"), self.payload(form_ts=old_token(0))).status_code, 200)
        self.assertEqual(Inquiry.objects.count(), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_rate_limit(self):
        for _ in range(8):
            self.assertEqual(self.client.post(reverse("core:contact"), self.payload()).status_code, 302)
        r = self.client.post(reverse("core:contact"), self.payload())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Inquiry.objects.count(), 8)

    def test_maps_only_after_consent_and_whatsapp(self):
        r = self.client.get(reverse("core:contact"))
        html = r.content.decode()
        self.assertNotIn("<iframe", html)  # Karte erst nach Einwilligung (per JS)
        self.assertIn("data-map-src=\"https://www.google.com/maps?q=", html)
        self.assertIn("https://wa.me/491701234567", html)
        self.assertIn("Content-Security-Policy", r.headers)
        site = SiteSettings.load()
        site.whatsapp_number = ""
        site.save()
        self.assertNotIn("wa.me", self.client.get(reverse("core:home")).content.decode())

    def test_legal_placeholders_marked(self):
        r = self.client.get(reverse("core:impressum"))
        self.assertContains(r, "PLATZHALTER")
        self.assertContains(r, "muss vor dem Livegang")


class SecurityTests(BaseTest):
    def test_dashboard_requires_login(self):
        for name in ["dashboard:home", "dashboard:vehicles", "dashboard:appointments", "dashboard:settings"]:
            r = self.client.get(reverse(name))
            self.assertIn(r.status_code, (302, 403))
            if r.status_code == 302:
                self.assertIn("/verwaltung/login/", r["Location"])

    def test_role_permissions(self):
        self.client.force_login(self.user("Verkauf"))
        self.assertEqual(self.client.get(reverse("dashboard:services")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard:settings")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard:users")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard:vehicles")).status_code, 200)
        self.client.force_login(self.user("Werkstatt"))
        self.assertEqual(self.client.get(reverse("dashboard:vehicle_add")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard:services")).status_code, 200)

    def test_login_lockout(self):
        self.user("Administrator", "chef")
        url = reverse("dashboard:login")
        for _ in range(5):
            self.client.post(url, {"username": "chef", "password": "falsch"})
        r = self.client.post(url, {"username": "chef", "password": "Sicheres-Passwort-123"})
        self.assertContains(r, "Zu viele fehlgeschlagene")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_success(self):
        self.user("Administrator", "chef")
        r = self.client.post(reverse("dashboard:login"), {"username": "chef", "password": "Sicheres-Passwort-123"})
        self.assertRedirects(r, reverse("dashboard:home"))

    def test_private_customer_images(self):
        day = next_weekday()
        appt = Appointment.objects.create(department="workshop", type_label="X", date=day, time=__import__("datetime").time(8),
                                          first_name="A", last_name="B", phone="1234567", email="a@example.org")
        img = AppointmentImage(appointment=appt)
        from django.core.files.base import ContentFile
        img.image.save("x.webp", ContentFile(image_file().read()), save=True)
        url = reverse("dashboard:appointment_image", args=[img.pk])
        self.assertNotEqual(self.client.get(url).status_code, 200)
        self.client.force_login(self.user("Verkauf"))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.user("Werkstatt"))
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_admin_settings_update_reflects_on_site(self):
        self.client.force_login(self.user("Administrator", "chef"))
        site = SiteSettings.load()
        from django.forms.models import model_to_dict

        files = {"logo", "logo_light", "hero_image", "hero_video", "workshop_image", "about_image"}
        data = {k: v for k, v in model_to_dict(site, exclude=files).items() if v is not None}
        data = {k: ("on" if v is True else v) for k, v in data.items() if v is not False}
        data.update({"company_name": "Autohaus Neuer Name", "whatsapp_number": "49 171 999 8888"})
        r = self.client.post(reverse("dashboard:settings"), data)
        self.assertEqual(r.status_code, 302, r.context and r.context["form"].errors)
        home = self.client.get(reverse("core:home")).content.decode()
        self.assertIn("Autohaus Neuer Name", home)
        self.assertIn("wa.me/491719998888", home)

    def test_user_management(self):
        self.client.force_login(self.user("Administrator", "chef"))
        r = self.client.post(reverse("dashboard:user_add"), {
            "username": "neu", "first_name": "N", "last_name": "U", "email": "n@example.org", "is_active": "on",
            "role": "Werkstatt", "password1": "Ein-Langes-Passwort-42", "password2": "Ein-Langes-Passwort-42"})
        self.assertEqual(r.status_code, 302)
        from django.contrib.auth.models import User

        u = User.objects.get(username="neu")
        self.assertTrue(u.check_password("Ein-Langes-Passwort-42"))
        self.assertTrue(u.has_perm("workshop.change_servicecategory"))
        self.assertFalse(u.has_perm("vehicles.add_vehicle"))
        self.assertFalse(u.is_staff)


class SeoTests(BaseTest):
    def test_sitemap_robots_meta(self):
        public = make_vehicle(make="Seo", model="Sichtbar")
        hidden = make_vehicle(make="Seo", model="Entwurf", status="entwurf")
        demo = make_vehicle(make="Seo", model="Demo", is_demo=True)
        xml = self.client.get(reverse("sitemap")).content.decode()
        self.assertIn("https://autohaus.example" + public.get_absolute_url(), xml)
        self.assertNotIn(hidden.get_absolute_url(), xml)
        self.assertNotIn(demo.get_absolute_url(), xml)
        robots = self.client.get("/robots.txt").content.decode()
        self.assertIn("Disallow: /verwaltung/", robots)
        self.assertIn("Sitemap: https://autohaus.example/sitemap.xml", robots)
        home = self.client.get(reverse("core:home")).content.decode()
        self.assertIn("<title>Autohaus Test – Autohaus &amp; Kfz-Werkstatt in Teststadt</title>", home)
        self.assertIn('"@type": "AutoDealer"', home)
        self.assertIn('rel="canonical" href="https://autohaus.example/"', home)
        demo_page = self.client.get(demo.get_absolute_url()).content.decode()
        self.assertIn('content="noindex', demo_page)
        self.assertIn("kein echtes Fahrzeugangebot", demo_page)
