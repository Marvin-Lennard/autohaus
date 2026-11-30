import json
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from bookings import availability
from bookings.models import OPEN_STATUSES, RELEASING_STATUSES, Appointment, AppointmentImage, AppointmentStatus, \
    AppointmentType
from bookings.services import change_status, reschedule
from core.models import ClosedDay, Department, Highlight, OpeningHours, SiteSettings, TeamMember
from core.security import client_ip
from django.core.cache import cache
from django.conf import settings
from inquiries.models import Inquiry, InquiryKind, InquiryStatus
from vehicles.csv_import import import_vehicles, template_csv
from vehicles.models import PUBLIC_STATUSES, Status, Vehicle, VehicleImage
from workshop.models import ServiceCategory

from . import forms as f
from .roles import ROLE_ADMIN, ROLES, allowed_departments, user_role


# =========================================================================== Login
class LoginView(auth_views.LoginView):
    """Login mit Sperre nach zu vielen Fehlversuchen (Brute-Force-Schutz)."""

    template_name = "dashboard/login.html"
    redirect_authenticated_user = True

    def _key(self):
        username = (self.request.POST.get("username") or "").lower()[:150]
        return f"login-fail:{client_ip(self.request)}:{username}"

    def post(self, request, *args, **kwargs):
        if cache.get(self._key(), 0) >= settings.LOGIN_MAX_ATTEMPTS:
            form = self.get_form_class()(request)  # ungebunden: keine Passwortprüfung während der Sperre
            form.cleaned_data = {}
            form.add_error(None, "Zu viele fehlgeschlagene Anmeldeversuche. Bitte warten Sie 15 Minuten.")
            return self.render_to_response(self.get_context_data(form=form))
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        key = self._key()
        cache.set(key, cache.get(key, 0) + 1, settings.LOGIN_LOCKOUT_SECONDS)
        return super().form_invalid(form)

    def form_valid(self, form):
        cache.delete(self._key())
        if not user_role(form.get_user()):
            form.add_error(None, "Ihrem Konto ist keine Rolle zugewiesen. Bitte wenden Sie sich an die Administration.")
            return self.form_invalid(form)
        return super().form_valid(form)


class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = "dashboard/password_change.html"
    success_url = reverse_lazy("dashboard:home")

    def form_valid(self, form):
        messages.success(self.request, "Ihr Passwort wurde geändert.")
        return super().form_valid(form)


def _require_any(user, *perms):
    if not any(user.has_perm(p) for p in perms):
        raise PermissionDenied


# =========================================================================== Übersicht
@login_required
def home(request):
    u = request.user
    today = timezone.localdate()
    appt_depts = allowed_departments(u, "appointments")
    inq_depts = allowed_departments(u, "inquiries")
    appts = Appointment.objects.filter(department__in=appt_depts)
    inquiries = Inquiry.objects.filter(department__in=inq_depts)

    stats = []
    if u.has_perm("vehicles.view_vehicle"):
        stats += [
            {"label": "Aktive Fahrzeuge", "value": Vehicle.objects.filter(status__in=PUBLIC_STATUSES).count(),
             "url": reverse("dashboard:vehicles") + "?status=veroeffentlicht", "icon": "car"},
            {"label": "Verkaufte Fahrzeuge", "value": Vehicle.objects.filter(status=Status.SOLD).count(),
             "url": reverse("dashboard:vehicles") + "?status=verkauft", "icon": "check"},
        ]
    if inq_depts:
        stats += [
            {"label": "Neue Kundenanfragen", "value": inquiries.filter(status=InquiryStatus.NEW).count(),
             "url": reverse("dashboard:inquiries") + "?status=neu", "icon": "inbox", "highlight": True},
        ]
        if "sales" in inq_depts:
            stats.append({"label": "Offene Fahrzeuganfragen", "icon": "car",
                          "value": inquiries.filter(kind__in=[InquiryKind.VEHICLE, InquiryKind.CALLBACK])
                          .exclude(status=InquiryStatus.DONE).count(),
                          "url": reverse("dashboard:inquiries") + "?art=fahrzeug&offen=1"})
    if "workshop" in appt_depts:
        stats.append({"label": "Neue Werkstattanfragen", "icon": "tool", "highlight": True,
                      "value": appts.filter(department=Department.WORKSHOP, status=AppointmentStatus.NEW).count()
                      + inquiries.filter(department=Department.WORKSHOP, status=InquiryStatus.NEW).count(),
                      "url": reverse("dashboard:appointments") + "?bereich=workshop&status=neu"})
    if appt_depts:
        upcoming = appts.filter(date__gte=today).exclude(status__in=list(RELEASING_STATUSES) + ["abgeschlossen"])
        stats += [
            {"label": "Anstehende Termine", "value": upcoming.count(), "icon": "calendar",
             "url": reverse("dashboard:appointments") + "?ansicht=anstehend"},
            {"label": "Bestätigte Termine", "value": upcoming.filter(status=AppointmentStatus.CONFIRMED).count(),
             "icon": "check", "url": reverse("dashboard:appointments") + "?ansicht=anstehend&status=bestaetigt"},
        ]

    site = SiteSettings.load()
    warnings = []
    if u.has_perm("core.change_sitesettings"):
        if site.legal_texts_are_placeholders:
            warnings.append(("Impressum und Datenschutzerklärung sind noch Platzhalter.", reverse("dashboard:settings") + "#recht"))
        if not site.has_address or not site.phone or not site.email:
            warnings.append(("Adresse, Telefon oder E-Mail sind noch nicht vollständig hinterlegt.",
                             reverse("dashboard:settings")))
        if not OpeningHours.objects.exists():
            warnings.append(("Es sind keine Öffnungszeiten hinterlegt – die Online-Terminbuchung bietet daher "
                             "keine Zeiten an.", reverse("dashboard:opening_hours")))
    if u.has_perm("workshop.change_servicecategory") and not ServiceCategory.objects.public().exists():
        warnings.append(("Es ist noch keine Werkstattleistung freigegeben – der Werkstattbereich zeigt keine Leistungen.",
                         reverse("dashboard:services")))
    if u.has_perm("vehicles.view_vehicle") and Vehicle.objects.filter(is_demo=True).exists():
        warnings.append(("Es existieren Beispielfahrzeuge (Demo). Bitte vor dem Livegang löschen.",
                         reverse("dashboard:vehicles") + "?demo=1"))

    return render(request, "dashboard/home.html", {
        "stats": stats,
        "warnings": warnings,
        "next_appointments": appts.filter(date__gte=today).exclude(status__in=RELEASING_STATUSES)
        .exclude(status=AppointmentStatus.DONE).select_related("appointment_type")[:8],
        "latest_inquiries": inquiries.exclude(status=InquiryStatus.DONE)[:8],
        "role": user_role(u),
    })


# =========================================================================== Fahrzeuge
@permission_required("vehicles.view_vehicle", raise_exception=True)
def vehicle_list(request):
    qs = Vehicle.objects.annotate(image_count=Count("images", distinct=True),
                                  inquiry_count=Count("inquiries", distinct=True)).prefetch_related("images")
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    if q:
        qs = qs.filter(Q(make__icontains=q) | Q(model__icontains=q) | Q(variant__icontains=q)
                       | Q(internal_number__icontains=q))
    if status in Status.values:
        qs = qs.filter(status=status)
    if request.GET.get("demo"):
        qs = qs.filter(is_demo=True)
    if request.GET.get("zustand") in ("neu", "gebraucht"):
        qs = qs.filter(condition="neu") if request.GET["zustand"] == "neu" else qs.exclude(condition="neu")
    qs = qs.order_by("-updated_at")
    page = Paginator(qs, 25).get_page(request.GET.get("seite"))
    counts = dict(Vehicle.objects.values_list("status").annotate(c=Count("id")))
    return render(request, "dashboard/vehicles/list.html", {
        "page": page, "q": q, "status": status, "statuses": Status.choices, "counts": counts,
        "total": sum(counts.values()),
    })


def _vehicle_form(request, vehicle=None):
    perm = "vehicles.change_vehicle" if vehicle else "vehicles.add_vehicle"
    if not request.user.has_perm(perm):
        raise PermissionDenied
    form = f.VehicleForm(request.POST or None, instance=vehicle)
    if request.method == "POST" and form.is_valid():
        vehicle = form.save()
        messages.success(request, f"„{vehicle.full_title}“ wurde gespeichert.")
        if vehicle.consumption_missing_warning and vehicle.is_public:
            messages.warning(request, "Hinweis: Für Neuwagen sind Verbrauchs-, CO₂-Angaben und CO₂-Klasse in der "
                                      "Regel gesetzlich vorgeschrieben (Pkw-EnVKV).")
        if "_add_images" in request.POST or not vehicle.images.exists():
            return redirect(reverse("dashboard:vehicle_edit", args=[vehicle.pk]) + "#bilder")
        return redirect("dashboard:vehicle_edit", vehicle.pk)
    images = vehicle.images.order_by("-is_main", "order", "id") if vehicle else []
    return render(request, "dashboard/vehicles/form.html", {
        "form": form, "vehicle": vehicle, "images": images, "upload_form": f.VehicleImageUploadForm(),
    })


@login_required
def vehicle_create(request):
    return _vehicle_form(request)


@login_required
def vehicle_edit(request, pk):
    return _vehicle_form(request, get_object_or_404(Vehicle, pk=pk))


@permission_required("vehicles.delete_vehicle", raise_exception=True)
def vehicle_delete(request, pk):
    vehicle = get_object_or_404(Vehicle, pk=pk)
    if request.method == "POST":
        title = vehicle.full_title
        vehicle.delete()
        messages.success(request, f"„{title}“ wurde gelöscht.")
        return redirect("dashboard:vehicles")
    return render(request, "dashboard/confirm_delete.html", {
        "object": vehicle, "title": "Fahrzeug löschen", "cancel_url": reverse("dashboard:vehicle_edit", args=[pk]),
        "hint": "Alle Bilder werden ebenfalls gelöscht. Verknüpfte Anfragen und Termine bleiben erhalten. "
                "Tipp: Verkaufte Fahrzeuge besser als „Verkauft“ markieren statt löschen."})


@require_POST
@permission_required("vehicles.change_vehicle", raise_exception=True)
def vehicle_quick(request, pk):
    vehicle = get_object_or_404(Vehicle, pk=pk)
    action = request.POST.get("action")
    actions = {
        "publish": (Status.PUBLISHED, "veröffentlicht"), "deactivate": (Status.INACTIVE, "deaktiviert"),
        "sold": (Status.SOLD, "als verkauft markiert"), "reserve": (Status.RESERVED, "als reserviert markiert"),
    }
    if action in actions:
        if action == "publish" and not vehicle.images.exists():
            messages.warning(request, "Hinweis: Das Fahrzeug hat noch keine Bilder.")
        vehicle.status = actions[action][0]
        vehicle.save()
        messages.success(request, f"„{vehicle.full_title}“ wurde {actions[action][1]}.")
    elif action == "feature":
        vehicle.is_featured = not vehicle.is_featured
        vehicle.save(update_fields=["is_featured", "updated_at"])
        messages.success(request, "Hervorhebung " + ("aktiviert." if vehicle.is_featured else "entfernt."))
    nxt = request.POST.get("next", "")
    return redirect(nxt if nxt.startswith("/verwaltung/") else reverse("dashboard:vehicles"))


@require_POST
@permission_required("vehicles.add_vehicleimage", raise_exception=True)
def vehicle_images_upload(request, pk):
    vehicle = get_object_or_404(Vehicle, pk=pk)
    files = request.FILES.getlist("images")
    if not files:
        messages.error(request, "Bitte wählen Sie mindestens ein Bild aus.")
    from core.images import validate_image_upload
    from django.core.exceptions import ValidationError

    start = (vehicle.images.order_by("-order").values_list("order", flat=True).first() or 0) + 1
    ok, failed = 0, []
    for i, upload in enumerate(files[:30]):
        try:
            validate_image_upload(upload)
            VehicleImage(vehicle=vehicle, image=upload, order=start + i).save()
            ok += 1
        except ValidationError as exc:
            failed.append(f"{upload.name}: {exc.messages[0]}")
    if ok:
        messages.success(request, f"{ok} Bild(er) hochgeladen und optimiert.")
    for msg in failed:
        messages.error(request, msg)
    if len(files) > 30:
        messages.warning(request, "Es wurden nur die ersten 30 Bilder verarbeitet.")
    if request.headers.get("x-requested-with") == "fetch":
        return JsonResponse({"ok": ok, "failed": failed})
    return redirect(reverse("dashboard:vehicle_edit", args=[pk]) + "#bilder")


@require_POST
@permission_required("vehicles.change_vehicleimage", raise_exception=True)
def vehicle_image_action(request, pk):
    image = get_object_or_404(VehicleImage, pk=pk)
    vehicle_id = image.vehicle_id
    action = request.POST.get("action")
    if action == "main":
        image.is_main = True
        image.save()
        messages.success(request, "Hauptbild festgelegt.")
    elif action == "delete":
        if not request.user.has_perm("vehicles.delete_vehicleimage"):
            raise PermissionDenied
        image.delete()
        messages.success(request, "Bild gelöscht.")
    elif action in ("up", "down"):
        imgs = list(VehicleImage.objects.filter(vehicle_id=vehicle_id).order_by("-is_main", "order", "id"))
        idx = imgs.index(image)
        swap = idx - 1 if action == "up" else idx + 1
        if 0 <= swap < len(imgs):
            imgs[idx], imgs[swap] = imgs[swap], imgs[idx]
            for n, img in enumerate(imgs):
                VehicleImage.objects.filter(pk=img.pk).update(order=n)
    elif action == "alt":
        image.alt_text = request.POST.get("alt_text", "")[:160]
        image.save(update_fields=["alt_text"])
        messages.success(request, "Bildbeschreibung gespeichert.")
    return redirect(reverse("dashboard:vehicle_edit", args=[vehicle_id]) + "#bilder")


@require_POST
@permission_required("vehicles.change_vehicleimage", raise_exception=True)
def vehicle_images_sort(request, pk):
    """Speichert die per Drag & Drop festgelegte Reihenfolge. Das erste Bild wird Hauptbild."""
    vehicle = get_object_or_404(Vehicle, pk=pk)
    try:
        ids = [int(x) for x in json.loads(request.body or b"[]")]
    except (ValueError, TypeError):
        return JsonResponse({"error": "Ungültige Daten"}, status=400)
    valid = set(vehicle.images.values_list("pk", flat=True))
    ids = [i for i in ids if i in valid]
    with transaction.atomic():
        for n, img_id in enumerate(ids):
            VehicleImage.objects.filter(pk=img_id).update(order=n, is_main=(n == 0))
    return JsonResponse({"ok": True})


@permission_required("vehicles.import_vehicles", raise_exception=True)
def vehicle_import(request):
    form = f.CSVImportForm(request.POST or None, request.FILES or None)
    result = None
    if request.method == "POST" and form.is_valid():
        upload = form.cleaned_data["file"]
        if upload.size > 10 * 1024 * 1024:
            form.add_error("file", "Die Datei ist zu groß (max. 10 MB).")
        else:
            try:
                result = import_vehicles(upload.read(), update_existing=form.cleaned_data["update_existing"],
                                         publish=form.cleaned_data["publish"])
            except Exception as exc:  # noqa: BLE001 – Meldung für Anwender
                form.add_error("file", f"Die Datei konnte nicht verarbeitet werden: {exc}")
            if result and (result.created or result.updated):
                messages.success(request, f"Import abgeschlossen: {result.created} neu angelegt, "
                                          f"{result.updated} aktualisiert.")
    return render(request, "dashboard/vehicles/import.html", {"form": form, "result": result})


@permission_required("vehicles.import_vehicles", raise_exception=True)
def vehicle_import_template(request):
    response = HttpResponse(template_csv(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="fahrzeuge-vorlage.csv"'
    return response


# =========================================================================== Termine
def _appointments_for(user):
    depts = allowed_departments(user, "appointments")
    if not depts:
        raise PermissionDenied
    return Appointment.objects.filter(department__in=depts), depts


@login_required
def appointment_list(request):
    qs, depts = _appointments_for(request.user)
    view = request.GET.get("ansicht", "offen" if not request.GET else "")
    dept = request.GET.get("bereich", "")
    status = request.GET.get("status", "")
    q = request.GET.get("q", "").strip()
    today = timezone.localdate()
    if dept in depts:
        qs = qs.filter(department=dept)
    if status in AppointmentStatus.values:
        qs = qs.filter(status=status)
    if view == "offen":
        qs = qs.filter(status__in=OPEN_STATUSES)
    elif view == "anstehend":
        qs = qs.filter(date__gte=today).exclude(status__in=list(RELEASING_STATUSES) + ["abgeschlossen"])
    elif view == "heute":
        qs = qs.filter(date=today)
    elif view == "vergangen":
        qs = qs.filter(date__lt=today)
    if q:
        qs = qs.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(email__icontains=q)
                       | Q(phone__icontains=q) | Q(reference__icontains=q) | Q(car_license_plate__icontains=q))
    qs = qs.select_related("vehicle", "appointment_type")
    qs = qs.order_by("-date", "-time") if view == "vergangen" else qs.order_by("date", "time")
    page = Paginator(qs, 30).get_page(request.GET.get("seite"))
    return render(request, "dashboard/appointments/list.html", {
        "page": page, "view": view, "dept": dept, "status": status, "q": q, "depts": depts,
        "statuses": AppointmentStatus.choices, "departments": [d for d in Department.choices if d[0] in depts],
    })


@login_required
def appointment_detail(request, pk):
    qs, _ = _appointments_for(request.user)
    appt = get_object_or_404(qs.select_related("vehicle", "appointment_type", "service_category"), pk=pk)
    can_change = request.user.has_perm("bookings.change_appointment")
    status_form = f.AppointmentUpdateForm(initial={"status": appt.status})
    notes_form = f.AppointmentNotesForm(instance=appt)
    reschedule_form = f.RescheduleForm(initial={"date": appt.date})

    if request.method == "POST":
        if not can_change:
            raise PermissionDenied
        action = request.POST.get("action")
        if action == "status":
            status_form = f.AppointmentUpdateForm(request.POST)
            if status_form.is_valid():
                ok = change_status(appt, status_form.cleaned_data["status"], user=request.user,
                                   notify=status_form.cleaned_data["notify"],
                                   customer_note=status_form.cleaned_data["customer_note"])
                if ok:
                    messages.success(request, f"Status geändert: {appt.get_status_display()}.")
                    return redirect("dashboard:appointment_detail", pk)
                messages.error(request, "Der Termin kann nicht reaktiviert werden, da das Zeitfenster inzwischen "
                                        "belegt ist. Bitte verschieben Sie den Termin.")
        elif action in ("confirm", "decline"):
            new = AppointmentStatus.CONFIRMED if action == "confirm" else AppointmentStatus.DECLINED
            change_status(appt, new, user=request.user, notify=True)
            messages.success(request, f"Termin {'bestätigt' if action == 'confirm' else 'abgelehnt'}. "
                                      f"Der Kunde wurde per E-Mail informiert.")
            return redirect("dashboard:appointment_detail", pk)
        elif action == "notes":
            notes_form = f.AppointmentNotesForm(request.POST, instance=appt)
            if notes_form.is_valid():
                notes_form.save()
                messages.success(request, "Angaben gespeichert.")
                return redirect("dashboard:appointment_detail", pk)
        elif action == "reschedule":
            reschedule_form = f.RescheduleForm(request.POST)
            if reschedule_form.is_valid():
                d, t = reschedule_form.cleaned_data["date"], reschedule_form.cleaned_data["time"]
                free = availability.available_slots(appt.department, d, availability.slots_needed_for(appt),
                                                    staff=True, exclude_appointment=appt)
                if t not in free:
                    reschedule_form.add_error("time", "Dieses Zeitfenster ist nicht verfügbar.")
                else:
                    try:
                        reschedule(appt, d, t, user=request.user, notify=reschedule_form.cleaned_data["notify"],
                                   customer_note=reschedule_form.cleaned_data["customer_note"])
                        messages.success(request, f"Termin auf {d:%d.%m.%Y} um {t:%H:%M} Uhr verschoben.")
                        return redirect("dashboard:appointment_detail", pk)
                    except availability.SlotUnavailable as exc:
                        appt.refresh_from_db()
                        reschedule_form.add_error("time", str(exc))

    return render(request, "dashboard/appointments/detail.html", {
        "appointment": appt, "status_form": status_form, "notes_form": notes_form,
        "reschedule_form": reschedule_form, "can_change": can_change,
        "events": appt.events.select_related("user")[:30], "images": appt.images.all(),
        "related_inquiries": Inquiry.objects.filter(email__iexact=appt.email).exclude(email="")[:5],
    })


@login_required
def appointment_slots(request, pk):
    """Freie Zeitfenster für das Verschieben (für Mitarbeitende, ohne Vorlauf-Beschränkung)."""
    qs, _ = _appointments_for(request.user)
    appt = get_object_or_404(qs, pk=pk)
    from datetime import date as _date

    try:
        day = _date.fromisoformat(request.GET.get("datum", ""))
    except ValueError:
        return JsonResponse({"error": "Ungültiges Datum"}, status=400)
    slots = availability.available_slots(appt.department, day, availability.slots_needed_for(appt), staff=True,
                                         exclude_appointment=appt)
    return JsonResponse({"slots": [t.strftime("%H:%M") for t in slots]})


@login_required
def appointment_image(request, pk):
    """Liefert Kundenbilder nur an berechtigte Mitarbeitende aus (nicht öffentlich erreichbar)."""
    image = get_object_or_404(AppointmentImage.objects.select_related("appointment"), pk=pk)
    if image.appointment.department not in allowed_departments(request.user, "appointments"):
        raise PermissionDenied
    try:
        fh = image.image.open("rb")
    except FileNotFoundError:
        raise Http404
    resp = FileResponse(fh, content_type="image/webp")
    resp["Cache-Control"] = "private, max-age=3600"
    return resp


@permission_required("bookings.delete_appointment", raise_exception=True)
def appointment_delete(request, pk):
    appt = get_object_or_404(Appointment, pk=pk)
    if request.method == "POST":
        appt.delete()
        messages.success(request, "Termin endgültig gelöscht.")
        return redirect("dashboard:appointments")
    return render(request, "dashboard/confirm_delete.html", {
        "object": appt, "title": "Termin löschen", "cancel_url": reverse("dashboard:appointment_detail", args=[pk]),
        "hint": "Der Termin und hochgeladene Bilder werden dauerhaft gelöscht (z. B. auf Wunsch des Kunden "
                "nach DSGVO). Der Kunde wird nicht benachrichtigt."})


# =========================================================================== Anfragen
@login_required
def inquiry_list(request):
    depts = allowed_departments(request.user, "inquiries")
    if not depts:
        raise PermissionDenied
    qs = Inquiry.objects.filter(department__in=depts).select_related("vehicle", "service_category")
    status, kind, dept = request.GET.get("status", ""), request.GET.get("art", ""), request.GET.get("bereich", "")
    q = request.GET.get("q", "").strip()
    if status in InquiryStatus.values:
        qs = qs.filter(status=status)
    if request.GET.get("offen"):
        qs = qs.exclude(status=InquiryStatus.DONE)
    if kind == "fahrzeug":
        qs = qs.filter(Q(vehicle__isnull=False) | Q(kind__in=[InquiryKind.VEHICLE, InquiryKind.CALLBACK]))
    elif kind in InquiryKind.values:
        qs = qs.filter(kind=kind)
    if dept in depts:
        qs = qs.filter(department=dept)
    if q:
        qs = qs.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(email__icontains=q)
                       | Q(phone__icontains=q) | Q(subject__icontains=q) | Q(vehicle_label__icontains=q))
    page = Paginator(qs, 30).get_page(request.GET.get("seite"))
    return render(request, "dashboard/inquiries/list.html", {
        "page": page, "status": status, "kind": kind, "dept": dept, "q": q,
        "statuses": InquiryStatus.choices, "kinds": InquiryKind.choices,
        "departments": [d for d in Department.choices if d[0] in depts],
    })


@login_required
def inquiry_detail(request, pk):
    depts = allowed_departments(request.user, "inquiries")
    inquiry = get_object_or_404(Inquiry.objects.filter(department__in=depts), pk=pk)
    form = f.InquiryUpdateForm(request.POST or None, instance=inquiry)
    if request.method == "POST":
        if not request.user.has_perm("inquiries.change_inquiry"):
            raise PermissionDenied
        if request.POST.get("action") == "done":
            inquiry.status = InquiryStatus.DONE
            inquiry.save(update_fields=["status", "updated_at"])
            messages.success(request, "Anfrage als erledigt markiert.")
            return redirect("dashboard:inquiries")
        if form.is_valid():
            form.save()
            messages.success(request, "Anfrage aktualisiert.")
            return redirect("dashboard:inquiry_detail", pk)
    elif inquiry.status == InquiryStatus.NEW and request.user.has_perm("inquiries.change_inquiry"):
        inquiry.status = InquiryStatus.IN_PROGRESS  # beim ersten Öffnen automatisch „in Bearbeitung“
        inquiry.save(update_fields=["status", "updated_at"])
        form = f.InquiryUpdateForm(instance=inquiry)
    return render(request, "dashboard/inquiries/detail.html", {
        "inquiry": inquiry, "form": form,
        "related": Inquiry.objects.filter(department__in=depts, email__iexact=inquiry.email)
        .exclude(pk=inquiry.pk).exclude(email="")[:5],
    })


@permission_required("inquiries.delete_inquiry", raise_exception=True)
def inquiry_delete(request, pk):
    inquiry = get_object_or_404(Inquiry, pk=pk)
    if request.method == "POST":
        inquiry.delete()
        messages.success(request, "Anfrage gelöscht.")
        return redirect("dashboard:inquiries")
    return render(request, "dashboard/confirm_delete.html", {
        "object": inquiry, "title": "Anfrage löschen", "cancel_url": reverse("dashboard:inquiry_detail", args=[pk]),
        "hint": "Die Anfrage wird dauerhaft gelöscht."})


# =========================================================================== Werkstattleistungen
@permission_required("workshop.view_servicecategory", raise_exception=True)
def service_list(request):
    categories = ServiceCategory.objects.annotate(
        item_count=Count("items", distinct=True),
        active_count=Count("items", filter=Q(items__is_active=True), distinct=True))
    return render(request, "dashboard/services/list.html", {"categories": categories})


def _service_form(request, category=None):
    perm = "workshop.change_servicecategory" if category else "workshop.add_servicecategory"
    if not request.user.has_perm(perm):
        raise PermissionDenied
    form = f.ServiceCategoryForm(request.POST or None, request.FILES or None, instance=category)
    items = f.ServiceItemFormSet(request.POST or None, instance=category or ServiceCategory(), prefix="items")
    faqs = f.ServiceFAQFormSet(request.POST or None, instance=category or ServiceCategory(), prefix="faqs")
    if request.method == "POST" and form.is_valid() and items.is_valid() and faqs.is_valid():
        with transaction.atomic():
            category = form.save()
            items.instance = category
            faqs.instance = category
            items.save()
            faqs.save()
        messages.success(request, f"„{category.name}“ gespeichert.")
        if category.is_active and not category.items.filter(is_active=True).exists():
            messages.warning(request, "Die Kategorie ist aktiviert, aber keine Einzelleistung wird angeboten – "
                                      "sie erscheint daher nicht öffentlich.")
        return redirect("dashboard:service_edit", category.pk)
    return render(request, "dashboard/services/form.html", {
        "form": form, "items": items, "faqs": faqs, "category": category})


@login_required
def service_create(request):
    return _service_form(request)


@login_required
def service_edit(request, pk):
    return _service_form(request, get_object_or_404(ServiceCategory, pk=pk))


@require_POST
@permission_required("workshop.change_servicecategory", raise_exception=True)
def service_toggle(request, pk):
    category = get_object_or_404(ServiceCategory, pk=pk)
    category.is_active = not category.is_active
    category.save()
    if category.is_active and not category.items.filter(is_active=True).exists():
        messages.warning(request, f"„{category.name}“ ist aktiviert, aber ohne aktive Einzelleistung nicht öffentlich.")
    else:
        messages.success(request, f"„{category.name}“ ist jetzt {'öffentlich' if category.is_active else 'ausgeblendet'}.")
    return redirect("dashboard:services")


@permission_required("workshop.delete_servicecategory", raise_exception=True)
def service_delete(request, pk):
    category = get_object_or_404(ServiceCategory, pk=pk)
    if request.method == "POST":
        category.delete()
        messages.success(request, "Werkstattleistung gelöscht.")
        return redirect("dashboard:services")
    return render(request, "dashboard/confirm_delete.html", {
        "object": category, "title": "Werkstattleistung löschen",
        "cancel_url": reverse("dashboard:service_edit", args=[pk]),
        "hint": "Einzelleistungen und FAQs werden mit gelöscht. Tipp: Zum Ausblenden genügt das Deaktivieren."})


# =========================================================================== Einstellungen
@permission_required("core.change_sitesettings", raise_exception=True)
def settings_view(request):
    site = SiteSettings.load()
    site = SiteSettings.objects.get(pk=site.pk)  # frische Instanz (nicht aus dem Cache) bearbeiten
    form = f.SiteSettingsForm(request.POST or None, request.FILES or None, instance=site)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "Einstellungen gespeichert.")
            return redirect(reverse("dashboard:settings") + "#" + request.POST.get("_tab", "unternehmen"))
        messages.error(request, "Bitte prüfen Sie die markierten Felder.")
    return render(request, "dashboard/settings.html", {"form": form})


@permission_required("core.change_openinghours", raise_exception=True)
def opening_hours(request):
    formset = f.OpeningHoursFormSet(request.POST or None, queryset=OpeningHours.objects.all())
    if request.method == "POST":
        if formset.is_valid():
            formset.save()
            messages.success(request, "Öffnungszeiten gespeichert. Die Online-Terminbuchung verwendet sie sofort.")
            return redirect("dashboard:opening_hours")
        messages.error(request, "Bitte prüfen Sie die markierten Zeilen.")
    return render(request, "dashboard/opening_hours.html", {"formset": formset})


# =========================================================================== Benutzer
@permission_required("auth.view_user", raise_exception=True)
def user_list(request):
    users = User.objects.prefetch_related("groups").order_by("username")
    return render(request, "dashboard/users/list.html", {
        "users": [(u, user_role(u)) for u in users]})


def _user_form(request, user=None):
    perm = "auth.change_user" if user else "auth.add_user"
    if not request.user.has_perm(perm):
        raise PermissionDenied
    if user and user.is_superuser and not request.user.is_superuser:
        raise PermissionDenied
    form = f.UserForm(request.POST or None, instance=user)
    if request.method == "POST" and form.is_valid():
        if user and user.pk == request.user.pk and (not form.cleaned_data["is_active"]
                                                    or form.cleaned_data["role"] != ROLE_ADMIN):
            form.add_error(None, "Sie können Ihr eigenes Konto nicht deaktivieren oder herabstufen.")
        else:
            saved = form.save()
            messages.success(request, f"Benutzer „{saved.username}“ gespeichert.")
            return redirect("dashboard:users")
    return render(request, "dashboard/users/form.html", {"form": form, "edit_user": user})


@login_required
def user_create(request):
    return _user_form(request)


@login_required
def user_edit(request, pk):
    return _user_form(request, get_object_or_404(User, pk=pk))


# =========================================================================== Generische Verwaltung
class CrudMixin(LoginRequiredMixin, PermissionRequiredMixin):
    raise_exception = True
    title = ""
    columns: list = []
    list_url_name = ""
    help_text = ""

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update({
            "title": self.title, "columns": self.columns, "help_text": self.help_text,
            "list_url": reverse(f"dashboard:{self.list_url_name}"),
            "create_url": reverse(f"dashboard:{self.list_url_name}_add"),
            "url_prefix": self.list_url_name,
            "can_add": self.request.user.has_perm(f"{self.model._meta.app_label}.add_{self.model._meta.model_name}"),
        })
        return ctx

    def get_success_url(self):
        messages.success(self.request, "Gespeichert.")
        return reverse(f"dashboard:{self.list_url_name}")


def crud_views(model, form_class, list_url_name, title, columns, help_text="", ordering=None):
    app, name = model._meta.app_label, model._meta.model_name
    attrs = {"model": model, "title": title, "columns": columns, "list_url_name": list_url_name,
             "help_text": help_text}

    list_view = type(f"{name}List", (CrudMixin, ListView), {
        **attrs, "permission_required": f"{app}.view_{name}", "template_name": "dashboard/crud_list.html",
        "paginate_by": 50, "ordering": ordering})
    create_view = type(f"{name}Create", (CrudMixin, CreateView), {
        **attrs, "permission_required": f"{app}.add_{name}", "form_class": form_class,
        "template_name": "dashboard/crud_form.html"})
    update_view = type(f"{name}Update", (CrudMixin, UpdateView), {
        **attrs, "permission_required": f"{app}.change_{name}", "form_class": form_class,
        "template_name": "dashboard/crud_form.html"})

    class _Delete(CrudMixin, DeleteView):
        template_name = "dashboard/confirm_delete.html"

        def get_context_data(self, **kwargs):
            ctx = super().get_context_data(**kwargs)
            ctx["cancel_url"] = ctx["list_url"]
            return ctx

        def get_success_url(self):
            messages.success(self.request, "Gelöscht.")
            return reverse(f"dashboard:{self.list_url_name}")

    delete_view = type(f"{name}Delete", (_Delete,), {**attrs, "permission_required": f"{app}.delete_{name}"})
    return list_view.as_view(), create_view.as_view(), update_view.as_view(), delete_view.as_view()


CRUD = {
    "closed_days": crud_views(
        ClosedDay, f.ClosedDayForm, "closed_days", "Schließtage",
        [("date", "Datum"), ("get_department_display", "Bereich"), ("reason", "Anlass")],
        "An Schließtagen sind keine Online-Termine buchbar (z. B. Feiertage, Betriebsurlaub).",
        ordering=["-date"]),
    "highlights": crud_views(
        Highlight, f.HighlightForm, "highlights", "Vorteile",
        [("title", "Titel"), ("get_place_display", "Anzeige"), ("order", "Reihenfolge"), ("is_active", "Sichtbar")],
        "Kurze Vorteile Ihres Unternehmens, die auf der Startseite, „Über uns“ oder im Werkstattbereich erscheinen."),
    "team": crud_views(
        TeamMember, f.TeamMemberForm, "team", "Team",
        [("name", "Name"), ("position", "Position"), ("get_department_display", "Bereich"), ("is_active", "Sichtbar")],
        "Mitarbeitende werden auf „Über uns“ und – bei Bereich Werkstatt – im Werkstattbereich angezeigt. "
        "Bitte nur mit Einwilligung der Personen veröffentlichen."),
    "appointment_types": crud_views(
        AppointmentType, f.AppointmentTypeForm, "appointment_types", "Terminarten",
        [("name", "Bezeichnung"), ("get_department_display", "Bereich"), ("service_category", "Leistung"),
         ("slots", "Zeitfenster"), ("is_active", "Buchbar")],
        "Terminarten, die Kunden bei der Online-Buchung auswählen können. Werkstatt-Terminarten mit verknüpfter "
        "Leistung sind nur buchbar, wenn die Leistung freigegeben ist."),
}
