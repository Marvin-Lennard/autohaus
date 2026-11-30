"""E-Mail-Versand für Benachrichtigungen und Kundenbestätigungen.

Fehler beim Versand werden protokolliert und als Rückgabewert gemeldet – die Anfrage selbst
bleibt in der Datenbank gespeichert und ist im Verwaltungsbereich sichtbar.
"""
import logging

from django.conf import settings
from django.core.mail import EmailMessage
from django.template.loader import render_to_string

from .models import SiteSettings

logger = logging.getLogger("autohaus")


def send_templated_mail(template: str, context: dict, to: list[str], reply_to: list[str] | None = None) -> bool:
    recipients = [r for r in to if r]
    if not recipients:
        logger.warning("E-Mail '%s' nicht versendet: kein Empfänger konfiguriert.", template)
        return False
    site = SiteSettings.load()
    ctx = {"site": site, "SITE_URL": settings.SITE_URL, **context}
    subject = render_to_string(f"emails/{template}_subject.txt", ctx).strip().replace("\n", " ")
    body = render_to_string(f"emails/{template}.txt", ctx)
    from_email = settings.DEFAULT_FROM_EMAIL
    if site.company_name and "<" not in from_email:
        from_email = f"{site.company_name} <{from_email}>"
    try:
        EmailMessage(subject, body, from_email, recipients, reply_to=reply_to or None).send(fail_silently=False)
        return True
    except Exception:  # noqa: BLE001 – Versandfehler dürfen die Anfrage nicht verlieren
        logger.exception("E-Mail-Versand fehlgeschlagen (%s an %s)", template, recipients)
        return False
