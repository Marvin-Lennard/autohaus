from datetime import date, time, timedelta

from django.core import mail
from django.urls import reverse

from bookings import availability
from bookings.models import Appointment, AppointmentType, SlotReservation
from bookings.services import change_status, reschedule
from core.models import ClosedDay, SiteSettings
from workshop.models import ServiceCategory

from .helpers import BaseTest, image_file, make_vehicle, next_weekday, old_token


def activate(slug):
    cat = ServiceCategory.objects.get(slug=slug)
    cat.is_active = True
    cat.save()
    cat.items.update(is_active=True)
    return cat


class AvailabilityTests(BaseTest):
    def test_slots_follow_opening_hours(self):
        day = next_weekday()
        self.assertEqual(availability.available_slots("sales", day), [time(9), time(10), time(11)])
        self.assertEqual(availability.available_slots("workshop", day), [time(8), time(9)])
        self.assertEqual(availability.available_slots("workshop", day, slots_needed=2), [time(8)])

    def test_no_slots_on_weekend_closed_day_past_or_too_far(self):
        saturday = date.today() + timedelta(days=(5 - date.today().weekday()) % 7 or 7)
        self.assertEqual(availability.available_slots("sales", saturday), [])
        day = next_weekday()
        ClosedDay.objects.create(date=day, department="", reason="Feiertag")
        self.assertEqual(availability.available_slots("sales", day), [])
        self.assertEqual(availability.available_slots("sales", date.today() - timedelta(days=1)), [])
        self.assertEqual(availability.available_slots("sales", date.today() + timedelta(days=400)), [])

    def test_lead_time_respected(self):
        site = SiteSettings.load()
        site.booking_lead_hours = 24 * 30
        site.save()
        self.assertEqual(availability.available_slots("sales", next_weekday(3)), [])

    def test_api_endpoints(self):
        day = next_weekday()
        r = self.client.get(reverse("bookings:api_slots"), {"bereich": "sales", "datum": day.isoformat()})
        self.assertEqual(r.json()["slots"], ["09:00", "10:00", "11:00"])
        r = self.client.get(reverse("bookings:api_days"), {"bereich": "workshop"})
        days = {d["date"]: d["free"] for d in r.json()["days"]}
        self.assertEqual(days[day.isoformat()], 2)
        self.assertEqual(self.client.get(reverse("bookings:api_slots"), {"bereich": "x"}).status_code, 400)


class BookingFlowTests(BaseTest):
    def workshop_payload(self, day, t="08:00", **kw):
        appt_type = AppointmentType.objects.get(name="Sonstiger Werkstatttermin")
        data = {"appointment_type": appt_type.pk, "date": day.isoformat(), "time": t, "first_name": "Erika",
                "last_name": "Muster", "phone": "0170 7654321", "email": "erika@example.org",
                "car_make": "VW", "car_model": "Golf", "car_first_registration": "3/2018",
                "car_license_plate": "ab-cd 12", "car_mileage": "120000", "message": "Quietscht beim Bremsen",
                "privacy": "on", "form_ts": old_token()}
        data.update(kw)
        return data

    def test_workshop_booking_is_request_and_notifies(self):
        day = next_weekday()
        r = self.client.post(reverse("bookings:workshop"), self.workshop_payload(
            day, images=[image_file("schaden.png")]))
        self.assertRedirects(r, reverse("bookings:done"))
        appt = Appointment.objects.get()
        self.assertEqual(appt.status, "neu")  # nur Anfrage
        self.assertEqual(appt.car_first_registration, "03/2018")
        self.assertEqual(appt.car_license_plate, "AB-CD 12")
        self.assertEqual(appt.reservations.count(), 1)
        self.assertEqual(appt.images.count(), 1)
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("keine verbindliche Terminzusage", mail.outbox[1].body)
        r = self.client.get(reverse("bookings:done"))
        self.assertContains(r, appt.reference)
        self.assertContains(r, "Terminanfrage ist eingegangen")

    def test_double_booking_prevented(self):
        day = next_weekday()
        self.assertEqual(self.client.post(reverse("bookings:workshop"), self.workshop_payload(day)).status_code, 302)
        r = self.client.post(reverse("bookings:workshop"), self.workshop_payload(day, email="zwei@example.org"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "nicht (mehr) verfügbar")
        self.assertEqual(Appointment.objects.count(), 1)

    def test_reserve_constraint_blocks_race_condition(self):
        """Auch wenn die Vorab-Prüfung umgangen wird, verhindert die Datenbank die Doppelbelegung."""
        day = next_weekday()
        a1 = Appointment.objects.create(department="workshop", type_label="X", date=day, time=time(8),
                                        first_name="A", last_name="A", phone="1234567", email="a@example.org")
        availability.reserve(a1)
        a2 = Appointment.objects.create(department="workshop", type_label="X", date=day, time=time(8),
                                        first_name="B", last_name="B", phone="1234567", email="b@example.org")
        with self.assertRaises(availability.SlotUnavailable):
            availability.reserve(a2)
        self.assertEqual(SlotReservation.objects.filter(date=day, time=time(8)).count(), 1)

    def test_capacity_allows_parallel_bookings(self):
        site = SiteSettings.load()
        site.workshop_capacity = 2
        site.save()
        day = next_weekday()
        for i in range(2):
            r = self.client.post(reverse("bookings:workshop"), self.workshop_payload(day, email=f"k{i}@example.org"))
            self.assertEqual(r.status_code, 302)
        r = self.client.post(reverse("bookings:workshop"), self.workshop_payload(day, email="k3@example.org"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Appointment.objects.count(), 2)

    def test_multi_slot_type_blocks_following_slot(self):
        t = AppointmentType.objects.get(name="Sonstiger Werkstatttermin")
        t.slots = 2
        t.save()
        day = next_weekday()
        self.client.post(reverse("bookings:workshop"), self.workshop_payload(day))
        self.assertEqual(Appointment.objects.get().reservations.count(), 2)
        self.assertEqual(availability.available_slots("workshop", day), [])

    def test_inactive_service_types_not_bookable(self):
        inspection = AppointmentType.objects.get(name="Inspektion")
        day = next_weekday()
        r = self.client.post(reverse("bookings:workshop"), self.workshop_payload(day, appointment_type=inspection.pk))
        self.assertEqual(r.status_code, 200)
        self.assertNotIn(inspection, r.context["form"].fields["appointment_type"].queryset)
        activate("inspektion-wartung")
        r = self.client.post(reverse("bookings:workshop"), self.workshop_payload(day, appointment_type=inspection.pk))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Appointment.objects.get().service_category.slug, "inspektion-wartung")

    def test_sales_booking_with_vehicle_and_auto_confirm(self):
        site = SiteSettings.load()
        site.sales_auto_confirm = True
        site.save()
        v = make_vehicle()
        day = next_weekday()
        r = self.client.post(reverse("bookings:sales"), {
            "appointment_type": AppointmentType.objects.get(name="Probefahrt").pk, "vehicle": v.slug,
            "date": day.isoformat(), "time": "10:00", "first_name": "Paul", "last_name": "Probe",
            "phone": "0170 1111111", "email": "paul@example.org", "privacy": "on", "form_ts": old_token()})
        self.assertEqual(r.status_code, 302)
        appt = Appointment.objects.get()
        self.assertEqual(appt.status, "bestaetigt")
        self.assertEqual(appt.vehicle, v)
        self.assertIn("Terminbestätigung", mail.outbox[1].subject)

    def test_privacy_and_spam_protection(self):
        day = next_weekday()
        payload = self.workshop_payload(day)
        del payload["privacy"]
        self.assertEqual(self.client.post(reverse("bookings:workshop"), payload).status_code, 200)
        self.assertEqual(self.client.post(reverse("bookings:workshop"),
                                          self.workshop_payload(day, website="http://spam")).status_code, 200)
        self.assertEqual(self.client.post(reverse("bookings:workshop"),
                                          self.workshop_payload(day, form_ts=old_token(0))).status_code, 200)
        self.assertEqual(Appointment.objects.count(), 0)


class AppointmentManagementTests(BaseTest):
    def setUp(self):
        super().setUp()
        self.day = next_weekday()
        self.appt = Appointment.objects.create(
            department="workshop", type_label="Reifenwechsel", date=self.day, time=time(8), first_name="Kim",
            last_name="Kunde", phone="0170 2222222", email="kim@example.org")
        availability.reserve(self.appt)
        self.client.force_login(self.user("Werkstatt"))

    def test_confirm_decline_and_release(self):
        url = reverse("dashboard:appointment_detail", args=[self.appt.pk])
        self.client.post(url, {"action": "confirm"})
        self.appt.refresh_from_db()
        self.assertEqual(self.appt.status, "bestaetigt")
        self.assertIn("verbindlich", mail.outbox[-1].body)

        self.client.post(url, {"action": "status", "status": "storniert", "notify": "on"})
        self.appt.refresh_from_db()
        self.assertEqual(self.appt.status, "storniert")
        self.assertEqual(self.appt.reservations.count(), 0)  # Zeitfenster wieder frei
        self.assertIn(time(8), availability.available_slots("workshop", self.day))

        self.client.post(url, {"action": "status", "status": "in_bearbeitung"})
        self.appt.refresh_from_db()
        self.assertEqual(self.appt.reservations.count(), 1)  # reaktiviert → erneut reserviert
        self.assertGreaterEqual(self.appt.events.count(), 3)

    def test_reschedule(self):
        url = reverse("dashboard:appointment_detail", args=[self.appt.pk])
        r = self.client.get(reverse("dashboard:appointment_slots", args=[self.appt.pk]), {"datum": self.day.isoformat()})
        self.assertIn("09:00", r.json()["slots"])
        self.client.post(url, {"action": "reschedule", "date": self.day.isoformat(), "time": "09:00", "notify": "on"})
        self.appt.refresh_from_db()
        self.assertEqual(self.appt.time, time(9))
        self.assertEqual(list(self.appt.reservations.values_list("time", flat=True)), [time(9)])
        self.assertIn("verschoben", mail.outbox[-1].body)

    def test_reschedule_conflict(self):
        other = Appointment.objects.create(department="workshop", type_label="X", date=self.day, time=time(9),
                                           first_name="O", last_name="O", phone="1234567", email="o@example.org")
        availability.reserve(other)
        url = reverse("dashboard:appointment_detail", args=[self.appt.pk])
        r = self.client.post(url, {"action": "reschedule", "date": self.day.isoformat(), "time": "09:00"})
        self.assertEqual(r.status_code, 200)
        self.appt.refresh_from_db()
        self.assertEqual(self.appt.time, time(8))

    def test_notes(self):
        url = reverse("dashboard:appointment_detail", args=[self.appt.pk])
        self.client.post(url, {"action": "notes", "internal_notes": "Teile bestellt", "car_make": "Opel",
                               "car_model": "Astra"})
        self.appt.refresh_from_db()
        self.assertEqual(self.appt.internal_notes, "Teile bestellt")
        self.assertEqual(self.appt.car_make, "Opel")

    def test_sales_user_cannot_see_workshop_appointments(self):
        self.client.force_login(self.user("Verkauf"))
        self.assertEqual(self.client.get(reverse("dashboard:appointment_detail", args=[self.appt.pk])).status_code, 404)
        r = self.client.get(reverse("dashboard:appointments"), {"ansicht": "alle"})
        self.assertNotContains(r, "Kim Kunde")
