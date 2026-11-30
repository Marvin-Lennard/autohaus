"""Anlegen, Bestätigen, Verschieben und Stornieren von Terminen (inkl. E-Mail-Benachrichtigungen)."""
from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from core.images import optimize_image_bytes
from core.mail import send_templated_mail
from core.models import Department, SiteSettings

from . import availability
from .models import RELEASING_STATUSES, Appointment, AppointmentEvent, AppointmentImage, AppointmentStatus


def _admin_url(appt: Appointment) -> str:
    return settings.SITE_URL + reverse("dashboard:appointment_detail", args=[appt.pk])


def create_appointment(form, request) -> Appointment | None:
    """Speichert eine Online-Buchung. Gibt None zurück und setzt einen Formularfehler, wenn das
    Zeitfenster inzwischen vergeben wurde."""
    site = SiteSettings.load()
    appt: Appointment = form.save(commit=False)
    appt.department = form.department
    appt.type_label = appt.appointment_type.name
    appt.privacy_consent_at = timezone.now()
    if appt.department == Department.SALES:
        appt.status = AppointmentStatus.CONFIRMED if site.sales_auto_confirm else AppointmentStatus.NEW
        if appt.vehicle:
            nr = f" (Nr. {appt.vehicle.internal_number})" if appt.vehicle.internal_number else ""
            appt.vehicle_label = f"{appt.vehicle.full_title}{nr}"[:200]
    else:
        appt.status = AppointmentStatus.NEW  # Werkstatttermine sind zunächst Anfragen
        appt.service_category = appt.appointment_type.service_category
    try:
        with transaction.atomic():
            appt.save()
            availability.reserve(appt, appt.appointment_type.slots)
            for f in form.cleaned_data.get("images") or []:
                data = optimize_image_bytes(f, max_px=1800, quality=80)
                img = AppointmentImage(appointment=appt)
                img.image.save("bild.webp", ContentFile(data), save=False)
                img.save()
            AppointmentEvent.objects.create(appointment=appt, text="Online eingegangen")
    except availability.SlotUnavailable as exc:
        form.add_error("time", str(exc))
        return None

    ctx = {"appointment": appt, "admin_url": _admin_url(appt)}
    appt.notification_sent = send_templated_mail(
        "appointment_notification", ctx, site.notification_recipients(appt.department), reply_to=[appt.email])
    appt.customer_mail_sent = send_templated_mail("appointment_received", ctx, [appt.email])
    appt.save(update_fields=["notification_sent", "customer_mail_sent"])
    return appt


def change_status(appt: Appointment, new_status: str, user=None, notify: bool = True,
                  customer_note: str = "") -> bool:
    """Ändert den Status. Stornierte/abgelehnte Termine geben ihr Zeitfenster frei; eine
    Reaktivierung reserviert es erneut (sofern noch frei). Gibt False zurück, wenn das nicht möglich ist."""
    old = appt.status
    if old == new_status:
        return True
    with transaction.atomic():
        if new_status in RELEASING_STATUSES and old not in RELEASING_STATUSES:
            availability.release(appt)
        elif new_status not in RELEASING_STATUSES and old in RELEASING_STATUSES:
            try:
                availability.reserve(appt, availability.slots_needed_for(appt))
            except availability.SlotUnavailable:
                return False
        appt.status = new_status
        appt.save(update_fields=["status", "updated_at"])
        AppointmentEvent.objects.create(
            appointment=appt, user=user,
            text=f"Status: {AppointmentStatus(old).label} → {AppointmentStatus(new_status).label}")
    if notify and new_status in (AppointmentStatus.CONFIRMED, AppointmentStatus.CANCELLED, AppointmentStatus.DECLINED):
        send_templated_mail("appointment_status", {"appointment": appt, "note": customer_note,
                                                   "kind": "status"}, [appt.email])
    return True


def reschedule(appt: Appointment, new_date, new_time, user=None, notify: bool = True, customer_note: str = ""):
    """Verschiebt einen Termin konfliktfrei. Löst SlotUnavailable aus, wenn das Zeitfenster belegt ist."""
    old = f"{appt.date:%d.%m.%Y} {appt.time:%H:%M}"
    with transaction.atomic():
        availability.release(appt)
        appt.date, appt.time = new_date, new_time
        appt.save(update_fields=["date", "time", "updated_at"])
        if appt.status not in RELEASING_STATUSES:
            availability.reserve(appt, availability.slots_needed_for(appt))
        AppointmentEvent.objects.create(appointment=appt, user=user,
                                        text=f"Verschoben von {old} auf {new_date:%d.%m.%Y} {new_time:%H:%M}")
    if notify:
        send_templated_mail("appointment_status", {"appointment": appt, "note": customer_note,
                                                   "kind": "reschedule", "old": old}, [appt.email])
