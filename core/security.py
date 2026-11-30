"""Spam-Schutz für öffentliche Formulare und einfache Rate-Limits (ohne externe Dienste)."""
import time

from django import forms
from django.core import signing
from django.core.cache import cache

FORM_MIN_SECONDS = 3
FORM_MAX_SECONDS = 60 * 60 * 24 * 2
_SIGNER_SALT = "autohaus.form-timestamp"


def client_ip(request) -> str:
    # Hinter einem Reverse Proxy muss dieser REMOTE_ADDR korrekt setzen (z. B. via ProxyFix/Header-Konfiguration).
    return request.META.get("REMOTE_ADDR", "unknown")


def rate_limited(key: str, limit: int, window_seconds: int) -> bool:
    """Zählt einen Zugriff und gibt True zurück, wenn das Limit überschritten ist."""
    cache_key = f"rl:{key}"
    if cache.add(cache_key, 1, window_seconds):
        return False
    try:
        count = cache.incr(cache_key)
    except ValueError:
        cache.set(cache_key, 1, window_seconds)
        return False
    return count > limit


def new_form_token() -> str:
    return signing.dumps(time.time(), salt=_SIGNER_SALT)


def check_spam(form, cleaned: dict) -> dict:
    """Honeypot + Mindest-Ausfülldauer. Wirft ValidationError bei Verdacht."""
    if cleaned.get("website"):
        form.spam_detected = True
    token = cleaned.get("form_ts") or ""
    try:
        ts = float(signing.loads(token, salt=_SIGNER_SALT, max_age=FORM_MAX_SECONDS))
        if time.time() - ts < FORM_MIN_SECONDS:
            form.spam_detected = True
    except (signing.BadSignature, ValueError, TypeError):
        raise forms.ValidationError(
            "Das Formular ist abgelaufen. Bitte laden Sie die Seite neu und senden Sie es erneut.")
    if form.spam_detected:
        raise forms.ValidationError("Ihre Anfrage konnte nicht verarbeitet werden. Bitte versuchen Sie es erneut.")
    return cleaned


class SpamFieldsMixin:
    """Für Form und ModelForm: ergänzt unsichtbares Honeypot-Feld und signierten Zeitstempel."""

    spam_detected = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["website"] = forms.CharField(
            required=False, label="Bitte leer lassen",
            widget=forms.TextInput(attrs={"autocomplete": "off", "tabindex": "-1"}))
        self.fields["form_ts"] = forms.CharField(required=False, widget=forms.HiddenInput,
                                                 initial=new_form_token())

    def clean(self):
        cleaned = super().clean()
        return check_spam(self, cleaned)


class PrivacyConsentMixin:
    """Pflicht-Checkbox zur Datenschutzerklärung."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["privacy"] = forms.BooleanField(
            required=True,
            label="Ich habe die Datenschutzerklärung gelesen und bin mit der Verarbeitung meiner Angaben "
                  "zur Bearbeitung meiner Anfrage einverstanden.",
            error_messages={"required": "Bitte bestätigen Sie die Datenschutzhinweise."})
