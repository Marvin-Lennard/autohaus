from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from core.mail import send_templated_mail
from core.models import SiteSettings
from core.security import client_ip, rate_limited

from .forms import InquiryForm
from .models import Inquiry, InquiryKind

SESSION_KEY = "last_inquiry"


def submit_inquiry(request, form: InquiryForm, *, vehicle=None, service=None) -> Inquiry | None:
    """Validiert, speichert und benachrichtigt. Gibt None zurück, wenn das Formular Fehler enthält."""
    if not form.is_valid():
        return None
    if rate_limited(f"inquiry:{client_ip(request)}", limit=8, window_seconds=3600):
        form.add_error(None, "Sie haben in kurzer Zeit sehr viele Anfragen gesendet. "
                             "Bitte versuchen Sie es später erneut oder rufen Sie uns an.")
        return None

    inquiry: Inquiry = form.save(commit=False)
    inquiry.kind = form.resolved_kind
    inquiry.department = form.resolved_department
    inquiry.privacy_consent_at = timezone.now()
    inquiry.source_url = request.path[:300]
    if vehicle is not None:
        inquiry.vehicle = vehicle
        nr = f" (Nr. {vehicle.internal_number})" if vehicle.internal_number else ""
        inquiry.vehicle_label = f"{vehicle.full_title}{nr}"[:220]
        if not inquiry.subject:
            prefix = "Rückrufbitte" if inquiry.kind == InquiryKind.CALLBACK else "Anfrage"
            inquiry.subject = f"{prefix}: {vehicle.full_title}"[:160]
    if service is not None:
        inquiry.service_category = service
        inquiry.service_label = service.name
        if not inquiry.subject:
            inquiry.subject = f"Werkstattanfrage: {service.name}"[:160]
    if not inquiry.subject:
        inquiry.subject = inquiry.get_kind_display()
    inquiry.save()

    site = SiteSettings.load()
    ctx = {"inquiry": inquiry,
           "admin_url": settings.SITE_URL + reverse("dashboard:inquiry_detail", args=[inquiry.pk])}
    inquiry.notification_sent = send_templated_mail(
        "inquiry_notification", ctx, site.notification_recipients(inquiry.department),
        reply_to=[inquiry.email] if inquiry.email else None)
    if inquiry.email:
        inquiry.customer_mail_sent = send_templated_mail("inquiry_confirmation", ctx, [inquiry.email])
    inquiry.save(update_fields=["notification_sent", "customer_mail_sent"])

    request.session[SESSION_KEY] = {"kind": inquiry.get_kind_display(), "email": bool(inquiry.email),
                                    "mail_ok": inquiry.customer_mail_sent, "department": inquiry.department}
    return inquiry
