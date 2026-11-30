"""Verfügbarkeitsberechnung und konfliktfreie Reservierung von Zeitfenstern."""
from collections import Counter
from datetime import date, datetime, time, timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from core.models import ClosedDay, Department, OpeningHours, SiteSettings

from .models import Appointment, SlotReservation


class SlotUnavailable(Exception):
    """Das gewünschte Zeitfenster ist nicht (mehr) verfügbar."""


def slot_config(department: str, site: SiteSettings | None = None) -> tuple[int, int]:
    site = site or SiteSettings.load()
    if department == Department.WORKSHOP:
        return max(site.workshop_slot_minutes, 10), max(site.workshop_capacity, 1)
    return max(site.sales_slot_minutes, 10), max(site.sales_capacity, 1)


def booking_window(site: SiteSettings | None = None) -> tuple[datetime, date]:
    site = site or SiteSettings.load()
    now = timezone.localtime()
    earliest = now + timedelta(hours=site.booking_lead_hours)
    latest_day = now.date() + timedelta(days=site.booking_max_days)
    return earliest, latest_day


def is_closed(department: str, day: date) -> bool:
    return ClosedDay.objects.filter(date=day, department__in=[department, ""]).exists()


def day_grid(department: str, day: date, minutes: int) -> list[list[time]]:
    """Alle Zeitfenster eines Tages, gruppiert nach zusammenhängenden Öffnungsintervallen."""
    intervals = []
    for oh in OpeningHours.objects.filter(department=department, weekday=day.weekday()).order_by("opens"):
        start = datetime.combine(day, oh.opens)
        end = datetime.combine(day, oh.closes)
        block = []
        while start + timedelta(minutes=minutes) <= end:
            block.append(start.time())
            start += timedelta(minutes=minutes)
        if block:
            intervals.append(block)
    return intervals


def available_slots(department: str, day: date, slots_needed: int = 1, *, staff: bool = False,
                    exclude_appointment: Appointment | None = None) -> list[time]:
    """Freie Startzeiten für einen Termin, der `slots_needed` aufeinanderfolgende Zeitfenster belegt.

    staff=True: für Mitarbeitende beim Verschieben – ignoriert Vorlauf und Buchungshorizont,
    nicht aber Öffnungszeiten, Schließtage und Kapazität.
    """
    site = SiteSettings.load()
    minutes, capacity = slot_config(department, site)
    slots_needed = max(1, slots_needed)
    earliest, latest_day = booking_window(site)

    if not staff and (day < earliest.date() or day > latest_day):
        return []
    if is_closed(department, day):
        return []

    occupied_qs = SlotReservation.objects.filter(department=department, date=day)
    if exclude_appointment is not None:
        occupied_qs = occupied_qs.exclude(appointment=exclude_appointment)
    occupied = Counter(occupied_qs.values_list("time", flat=True))

    tz = timezone.get_current_timezone()
    result = []
    for block in day_grid(department, day, minutes):
        for i in range(len(block) - slots_needed + 1):
            needed = block[i:i + slots_needed]
            if not staff and timezone.make_aware(datetime.combine(day, needed[0]), tz) < earliest:
                continue
            if all(occupied[t] < capacity for t in needed):
                result.append(needed[0])
    return result


def required_times(department: str, day: date, start: time, slots_needed: int) -> list[time]:
    minutes, _ = slot_config(department)
    for block in day_grid(department, day, minutes):
        if start in block:
            i = block.index(start)
            needed = block[i:i + max(1, slots_needed)]
            if len(needed) == max(1, slots_needed):
                return needed
    raise SlotUnavailable("Die gewählte Uhrzeit liegt außerhalb der buchbaren Zeiten.")


def reserve(appointment: Appointment, slots_needed: int = 1) -> None:
    """Reserviert die Zeitfenster eines Termins. Muss innerhalb einer Transaktion aufgerufen werden.

    Doppelbuchungen werden durch den Unique-Constraint der Datenbank verhindert: Ist ein Platz
    bereits (auch zeitgleich durch eine andere Anfrage) belegt, schlägt das Einfügen fehl und es
    wird der nächste Platz versucht. Sind alle Plätze belegt, wird SlotUnavailable ausgelöst.
    """
    _, capacity = slot_config(appointment.department)
    for t in required_times(appointment.department, appointment.date, appointment.time, slots_needed):
        for seat in range(capacity):
            try:
                with transaction.atomic():
                    SlotReservation.objects.create(appointment=appointment, department=appointment.department,
                                                   date=appointment.date, time=t, seat=seat)
                break
            except IntegrityError:
                continue
        else:
            raise SlotUnavailable("Dieser Termin wurde soeben vergeben. Bitte wählen Sie eine andere Uhrzeit.")


def release(appointment: Appointment) -> None:
    appointment.reservations.all().delete()


def slots_needed_for(appointment: Appointment) -> int:
    return appointment.appointment_type.slots if appointment.appointment_type_id else 1
