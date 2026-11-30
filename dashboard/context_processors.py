"""Navigationsdaten für den Verwaltungsbereich (nur auf /verwaltung/-Seiten berechnet)."""
from bookings.models import Appointment, AppointmentStatus
from inquiries.models import Inquiry, InquiryStatus

from .roles import allowed_departments, user_role


def dashboard(request):
    if not request.path.startswith("/verwaltung/") or not request.user.is_authenticated:
        return {}
    u = request.user
    appt_depts = allowed_departments(u, "appointments")
    inq_depts = allowed_departments(u, "inquiries")
    return {
        "dash_role": user_role(u),
        "dash_new_appointments": Appointment.objects.filter(department__in=appt_depts,
                                                             status=AppointmentStatus.NEW).count() if appt_depts else 0,
        "dash_new_inquiries": Inquiry.objects.filter(department__in=inq_depts,
                                                     status=InquiryStatus.NEW).count() if inq_depts else 0,
        "dash_can": {
            "vehicles": u.has_perm("vehicles.view_vehicle"),
            "import": u.has_perm("vehicles.import_vehicles"),
            "appointments": bool(appt_depts),
            "inquiries": bool(inq_depts),
            "services": u.has_perm("workshop.view_servicecategory"),
            "types": u.has_perm("bookings.view_appointmenttype"),
            "settings": u.has_perm("core.change_sitesettings"),
            "hours": u.has_perm("core.change_openinghours"),
            "closed": u.has_perm("core.view_closedday"),
            "content": u.has_perm("core.view_highlight"),
            "users": u.has_perm("auth.view_user"),
        },
    }
