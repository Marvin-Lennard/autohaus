import json
import os

from django.core import mail
from django.urls import reverse

from inquiries.models import Inquiry
from vehicles.csv_import import template_csv
from vehicles.models import Vehicle, VehicleImage

from .helpers import BaseTest, image_file, make_vehicle, old_token


class VehicleAdminTests(BaseTest):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.user("Verkauf"))

    def vehicle_payload(self, **kw):
        data = {
            "status": "veroeffentlicht", "condition": "gebraucht", "make": "Neumarke", "model": "Beta",
            "variant": "Sport", "body_type": "limousine", "first_registration": "05/2021", "mileage_km": "30000",
            "fuel": "benzin", "transmission": "schaltgetriebe", "power_kw": "110", "price": "18990",
            "vat_type": "ausweisbar", "features_special": "Navi\nSitzheizung", "accident_free": "",
        }
        data.update(kw)
        return data

    def test_create_edit_delete_vehicle(self):
        r = self.client.post(reverse("dashboard:vehicle_add"), self.vehicle_payload())
        self.assertEqual(r.status_code, 302)
        v = Vehicle.objects.get(make="Neumarke")
        self.assertEqual(v.first_registration.isoformat(), "2021-05-01")
        self.assertEqual(v.power_ps, 150)
        self.assertIsNotNone(v.published_at)

        r = self.client.post(reverse("dashboard:vehicle_edit", args=[v.pk]), self.vehicle_payload(price="17500"))
        self.assertEqual(r.status_code, 302)
        v.refresh_from_db()
        self.assertEqual(int(v.price), 17500)

        r = self.client.post(reverse("dashboard:vehicle_delete", args=[v.pk]))
        self.assertRedirects(r, reverse("dashboard:vehicles"))
        self.assertFalse(Vehicle.objects.filter(pk=v.pk).exists())

    def test_used_vehicle_requires_first_registration(self):
        r = self.client.post(reverse("dashboard:vehicle_add"), self.vehicle_payload(first_registration=""))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Vehicle.objects.filter(make="Neumarke").exists())

    def test_status_actions_and_sold_hidden(self):
        v = make_vehicle(status="entwurf")
        self.assertEqual(self.client.get(v.get_absolute_url()).status_code, 200)  # Vorschau für Mitarbeitende
        self.client.logout()
        self.assertEqual(self.client.get(v.get_absolute_url()).status_code, 404)

        self.client.force_login(self.user("Verkauf", "verkauf2"))
        self.client.post(reverse("dashboard:vehicle_quick", args=[v.pk]), {"action": "publish"})
        v.refresh_from_db()
        self.assertEqual(v.status, "veroeffentlicht")
        self.client.post(reverse("dashboard:vehicle_quick", args=[v.pk]), {"action": "feature"})
        v.refresh_from_db()
        self.assertTrue(v.is_featured)
        self.client.post(reverse("dashboard:vehicle_quick", args=[v.pk]), {"action": "sold"})
        v.refresh_from_db()
        self.assertEqual(v.status, "verkauft")
        self.assertIsNotNone(v.sold_at)

        self.client.logout()
        self.assertNotContains(self.client.get(reverse("vehicles:list")), v.get_absolute_url())
        self.assertNotContains(self.client.get(reverse("core:home")), v.get_absolute_url())
        self.assertEqual(self.client.get(v.get_absolute_url()).status_code, 410)

    def test_image_upload_main_order_delete(self):
        v = make_vehicle()
        r = self.client.post(reverse("dashboard:vehicle_images_upload", args=[v.pk]),
                             {"images": [image_file("a.png", (3000, 2000)), image_file("b.jpg", fmt="JPEG"),
                                         image_file("c.png")]})
        self.assertEqual(r.status_code, 302)
        imgs = list(v.images.order_by("order"))
        self.assertEqual(len(imgs), 3)
        first = imgs[0]
        self.assertTrue(first.is_main)
        self.assertTrue(first.image.name.endswith(".webp"))
        self.assertTrue(first.thumbnail and first.card)
        from PIL import Image
        with first.image.open("rb") as fh:
            self.assertLessEqual(max(Image.open(fh).size), 2200)  # automatisch verkleinert

        # Hauptbild ändern
        self.client.post(reverse("dashboard:vehicle_image_action", args=[imgs[2].pk]), {"action": "main"})
        self.assertEqual(v.images.get(is_main=True).pk, imgs[2].pk)
        # Reihenfolge per Drag & Drop
        order = [imgs[1].pk, imgs[0].pk, imgs[2].pk]
        r = self.client.post(reverse("dashboard:vehicle_images_sort", args=[v.pk]), json.dumps(order),
                             content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(list(v.images.order_by("order").values_list("pk", flat=True)), order)
        self.assertEqual(v.images.get(is_main=True).pk, imgs[1].pk)
        # Löschen entfernt auch die Datei
        path = imgs[1].image.path
        self.client.post(reverse("dashboard:vehicle_image_action", args=[imgs[1].pk]), {"action": "delete"})
        self.assertFalse(os.path.exists(path))
        self.assertEqual(v.images.count(), 2)
        self.assertEqual(v.images.filter(is_main=True).count(), 1)

    def test_rejects_non_image_upload(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        v = make_vehicle()
        fake = SimpleUploadedFile("virus.jpg", b"not an image", content_type="image/jpeg")
        self.client.post(reverse("dashboard:vehicle_images_upload", args=[v.pk]), {"images": [fake]})
        self.assertEqual(v.images.count(), 0)

    def test_csv_import(self):
        header = template_csv().lstrip("﻿").splitlines()[0]
        cols = header.split(";")

        def row(**vals):
            return ";".join(vals.get(c, "") for c in cols)

        csv_text = "\n".join([
            header,
            row(interne_nummer="A1", zustand="gebraucht", hersteller="Import", modell="Eins", erstzulassung="02/2019",
                kilometer="88.000", kraftstoff="Diesel", getriebe="automatik", preis="12.490,00",
                sonderausstattung="Navi|AHK", unfallfrei="ja"),
            row(interne_nummer="A2", zustand="neu", hersteller="Import", modell="Zwei", kraftstoff="elektro",
                getriebe="automatik", preis="39900", co2_g_km="0", co2_klasse="A", stromverbrauch_kombiniert="15,2"),
            row(interne_nummer="A3", zustand="kaputt", hersteller="Import", modell="Drei", kraftstoff="benzin",
                getriebe="automatik", preis="abc"),
        ])
        from django.core.files.uploadedfile import SimpleUploadedFile

        f = SimpleUploadedFile("bestand.csv", csv_text.encode("utf-8-sig"), content_type="text/csv")
        r = self.client.post(reverse("dashboard:vehicle_import"), {"file": f, "update_existing": "on"})
        self.assertEqual(r.status_code, 200)
        result = r.context["result"]
        self.assertEqual(result.created, 2)
        self.assertEqual(len(result.errors), 1)
        v1 = Vehicle.objects.get(internal_number="A1")
        self.assertEqual(v1.mileage_km, 88000)
        self.assertEqual(int(v1.price), 12490)
        self.assertEqual(v1.features_special, "Navi\nAHK")
        self.assertEqual(v1.status, "entwurf")  # ohne „veröffentlichen“ als Entwurf
        from decimal import Decimal

        self.assertEqual(Vehicle.objects.get(internal_number="A2").power_consumption_combined, Decimal("15.2"))

        # erneuter Import aktualisiert statt zu duplizieren
        f = SimpleUploadedFile("bestand.csv", csv_text.encode("utf-8"), content_type="text/csv")
        r = self.client.post(reverse("dashboard:vehicle_import"), {"file": f, "update_existing": "on"})
        self.assertEqual(r.context["result"].updated, 2)
        self.assertEqual(Vehicle.objects.filter(internal_number="A1").count(), 1)


class VehicleSearchTests(BaseTest):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        from datetime import date

        cls.a = make_vehicle(make="Alpha", model="One", price=10000, mileage_km=90000, fuel="diesel",
                             transmission="schaltgetriebe", power_kw=70, first_registration=date(2016, 1, 1),
                             body_type="kleinwagen", description="Mit Anhängerkupplung")
        cls.b = make_vehicle(make="Alpha", model="Two", price=25000, mileage_km=20000, fuel="benzin",
                             power_kw=150, first_registration=date(2022, 1, 1), body_type="suv")
        cls.c = make_vehicle(make="Beta", model="Three", price=45000, mileage_km=10, fuel="elektro", condition="neu",
                             first_registration=None, power_kw=200, body_type="limousine")
        cls.hidden = make_vehicle(make="Alpha", model="Hidden", status="deaktiviert")

    def ids(self, **params):
        r = self.client.get(reverse("vehicles:list"), params)
        self.assertEqual(r.status_code, 200)
        return [v.pk for v in r.context["page"].object_list], r

    def test_filters(self):
        ids, r = self.ids()
        self.assertEqual(set(ids), {self.a.pk, self.b.pk, self.c.pk})
        self.assertContains(r, "3 Fahrzeuge gefunden")
        self.assertEqual(set(self.ids(marke="Alpha")[0]), {self.a.pk, self.b.pk})
        self.assertEqual(self.ids(marke="Alpha", modell="Two")[0], [self.b.pk])
        self.assertEqual(set(self.ids(preis_von=20000, preis_bis=50000)[0]), {self.b.pk, self.c.pk})
        self.assertEqual(self.ids(zustand="neu")[0], [self.c.pk])
        self.assertEqual(set(self.ids(zustand="gebraucht")[0]), {self.a.pk, self.b.pk})
        self.assertEqual(self.ids(km_bis=15000)[0], [self.c.pk])
        self.assertEqual(set(self.ids(km_von=15000)[0]), {self.a.pk, self.b.pk})
        self.assertEqual(self.ids(kraftstoff="elektro")[0], [self.c.pk])
        self.assertEqual(self.ids(getriebe="schaltgetriebe")[0], [self.a.pk])
        self.assertEqual(set(self.ids(ps_von=200)[0]), {self.b.pk, self.c.pk})  # 150 kW = 204 PS
        self.assertEqual(self.ids(ps_bis=100)[0], [self.a.pk])  # 70 kW = 95 PS
        self.assertEqual(set(self.ids(ez_von=2020)[0]), {self.b.pk, self.c.pk})  # Neuwagen zählt als aktuell
        self.assertEqual(self.ids(ez_bis=2018)[0], [self.a.pk])
        self.assertEqual(self.ids(typ="suv")[0], [self.b.pk])
        self.assertEqual(self.ids(q="anhängerkupplung")[0], [self.a.pk])
        self.assertEqual(self.ids(q="Beta Three")[0], [self.c.pk])
        self.assertNotIn(self.hidden.pk, self.ids(q="Hidden")[0])

    def test_sorting(self):
        self.assertEqual(self.ids(sortierung="preis_auf")[0], [self.a.pk, self.b.pk, self.c.pk])
        self.assertEqual(self.ids(sortierung="preis_ab")[0], [self.c.pk, self.b.pk, self.a.pk])
        self.assertEqual(self.ids(sortierung="km_auf")[0], [self.c.pk, self.b.pk, self.a.pk])
        self.assertEqual(len(self.ids(sortierung="neu")[0]), 3)

    def test_invalid_filter_input_does_not_crash(self):
        ids, r = self.ids(preis_von="abc", ez_von="1")
        self.assertEqual(r.status_code, 200)

    def test_detail_page_content_and_seo(self):
        r = self.client.get(self.b.get_absolute_url())
        self.assertContains(r, "Alpha Two")
        self.assertContains(r, "Teststadt")  # lokaler Seitentitel
        self.assertContains(r, '"@type": "Car"')
        self.assertContains(r, "inkl. 19 % MwSt.")
        self.assertContains(r, "https://wa.me/491701234567?text=")
        self.assertContains(r, f"?fahrzeug={self.b.slug}")  # Probefahrt mit Fahrzeug


class VehicleInquiryTests(BaseTest):
    def test_inquiry_links_vehicle_and_sends_mails(self):
        v = make_vehicle(internal_number="X-7")
        r = self.client.post(v.get_absolute_url(), {
            "kind": "fahrzeug", "first_name": "Max", "last_name": "Kunde", "email": "max@example.org",
            "phone": "", "message": "Interesse", "privacy": "on", "form_ts": old_token(), "website": ""})
        self.assertRedirects(r, reverse("inquiries:thanks"))
        inq = Inquiry.objects.get()
        self.assertEqual(inq.vehicle, v)
        self.assertIn("X-7", inq.vehicle_label)
        self.assertEqual(inq.kind, "fahrzeug")
        self.assertEqual(inq.department, "sales")
        self.assertTrue(inq.notification_sent and inq.customer_mail_sent)
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("Alpha", mail.outbox[0].body)

    def test_callback_requires_phone(self):
        v = make_vehicle()
        r = self.client.post(v.get_absolute_url(), {
            "kind": "rueckruf", "first_name": "Max", "last_name": "Kunde", "email": "", "phone": "",
            "privacy": "on", "form_ts": old_token()})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Inquiry.objects.count(), 0)
        r = self.client.post(v.get_absolute_url(), {
            "kind": "rueckruf", "first_name": "Max", "last_name": "Kunde", "phone": "0170 1234567",
            "callback_time": "ab 17 Uhr", "privacy": "on", "form_ts": old_token()})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Inquiry.objects.get().kind, "rueckruf")
