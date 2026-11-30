from datetime import date, timedelta

from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET

from core.models import Department, SiteSettings
from core.security import client_ip, rate_limited
from vehicles.models import Vehicle

from . import availability
from .forms import SalesBookingForm, WorkshopBookingForm
from .models import Appointment, AppointmentType
from .services import create_appointment

SESSION_KEY = "last_appointment"


def choose(request):
    return render(request, "bookings/choose.html", {
        "query": request.GET.urlencode(),
        "meta_title": "Termin vereinbaren – Probefahrt, Beratung oder Werkstatt",
        "meta_description": "Online einen Termin vereinbaren: Probefahrt, Fahrzeugbesichtigung, Beratung "
                            "oder Werkstatttermin.",
    })


def _booking(request, department: str):
    form_class = SalesBookingForm if department == Department.SALES else WorkshopBookingForm
    initial = {}
    vehicle = None
    if department == Department.SALES and request.GET.get("fahrzeug"):
        vehicle = Vehicle.objects.available().filter(slug=request.GET["fahrzeug"]).first()
        if vehicle:
            initial["vehicle"] = vehicle.slug
            wanted = request.GET.get("art", "Probefahrt")
            appt_type = AppointmentType.objects.bookable(department).filter(name__iexact=wanted).first()
            if appt_type:
                initial["appointment_type"] = appt_type.pk
    if department == Department.WORKSHOP:
        if request.GET.get("leistung"):
            appt_type = AppointmentType.objects.bookable(department).filter(
                service_category__slug=request.GET["leistung"]).first()
            if appt_type:
                initial["appointment_type"] = appt_type.pk
        initial["car_make"] = request.GET.get("marke", "")[:60]
        initial["car_model"] = request.GET.get("modell", "")[:80]

    if request.method == "POST":
        form = form_class(request.POST, request.FILES)
        if form.is_valid():
            if rate_limited(f"booking:{client_ip(request)}", limit=6, window_seconds=3600):
                form.add_error(None, "Zu viele Buchungen in kurzer Zeit. Bitte versuchen Sie es später erneut "
                                     "oder rufen Sie uns an.")
            else:
                appt = create_appointment(form, request)
                if appt:
                    request.session[SESSION_KEY] = str(appt.public_token)
                    return redirect("bookings:done")
    else:
        form = form_class(initial=initial)

    site = SiteSettings.load()
    earliest, latest = availability.booking_window(site)
    has_types = form.fields["appointment_type"].queryset.exists()
    is_sales = department == Department.SALES
    return render(request, "bookings/form.html", {
        "form": form,
        "department": department,
        "is_sales": is_sales,
        "vehicle": vehicle,
        "has_types": has_types,
        "min_date": earliest.date().isoformat(),
        "max_date": latest.isoformat(),
        "auto_confirm": is_sales and site.sales_auto_confirm,
        "meta_title": "Probefahrt & Beratungstermin vereinbaren" if is_sales else "Werkstatttermin anfragen",
        "meta_description": ("Vereinbaren Sie online eine Probefahrt, Besichtigung oder Beratung." if is_sales else
                             "Fragen Sie online einen Werkstatttermin an – Inspektion, Reifen, Bremsen, Diagnose "
                             "und mehr."),
    })


def sales(request):
    return _booking(request, Department.SALES)


def workshop(request):
    return _booking(request, Department.WORKSHOP)


def done(request):
    token = request.session.get(SESSION_KEY)
    if not token:
        return redirect("bookings:choose")
    appt = get_object_or_404(Appointment, public_token=token)
    return render(request, "bookings/done.html", {"appointment": appt, "noindex": True})


def _department_param(request) -> str | None:
    dept = request.GET.get("bereich")
    return dept if dept in Department.values else None


@require_GET
def api_days(request):
    """Verfügbare Tage (für den Kalender). Die endgültige Prüfung erfolgt beim Absenden."""
    dept = _department_param(request)
    if not dept:
        return JsonResponse({"error": "Ungültiger Bereich"}, status=400)
    if rate_limited(f"slots:{client_ip(request)}", limit=300, window_seconds=600):
        return JsonResponse({"error": "Zu viele Anfragen"}, status=429)
    appt_type = AppointmentType.objects.bookable(dept).filter(pk=request.GET.get("art") or 0).first()
    slots_needed = appt_type.slots if appt_type else 1
    earliest, latest = availability.booking_window()
    days = []
    day = earliest.date()
    while day <= latest and len(days) < 120:
        count = len(availability.available_slots(dept, day, slots_needed))
        days.append({"date": day.isoformat(), "free": count})
        day += timedelta(days=1)
    return JsonResponse({"days": days})


@require_GET
def api_slots(request):
    dept = _department_param(request)
    if not dept:
        return JsonResponse({"error": "Ungültiger Bereich"}, status=400)
    if rate_limited(f"slots:{client_ip(request)}", limit=300, window_seconds=600):
        return JsonResponse({"error": "Zu viele Anfragen"}, status=429)
    try:
        day = date.fromisoformat(request.GET.get("datum", ""))
    except ValueError:
        return JsonResponse({"error": "Ungültiges Datum"}, status=400)
    appt_type = AppointmentType.objects.bookable(dept).filter(pk=request.GET.get("art") or 0).first()
    slots = availability.available_slots(dept, day, appt_type.slots if appt_type else 1)
    return JsonResponse({"date": day.isoformat(), "slots": [t.strftime("%H:%M") for t in slots]})
