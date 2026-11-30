from django import forms

from core.models import Department
from core.security import PrivacyConsentMixin, SpamFieldsMixin

from .models import Inquiry, InquiryKind

TOPICS = [
    ("sales", "Fahrzeugkauf / Fahrzeuganfrage"),
    ("workshop", "Werkstatt & Service"),
    ("other", "Sonstiges"),
]


class InquiryForm(SpamFieldsMixin, PrivacyConsentMixin, forms.ModelForm):
    """Ein Formular für alle Anfragearten.

    mode = "contact"  – zentrales Kontaktformular (Betreff + Nachricht Pflicht)
    mode = "vehicle"  – Anfrage oder Rückrufbitte zu einem Fahrzeug
    mode = "workshop" – Anfrage zu einer Werkstattleistung
    """

    class Meta:
        model = Inquiry
        fields = ["first_name", "last_name", "email", "phone", "subject", "message", "callback_time"]
        widgets = {
            "message": forms.Textarea(attrs={"rows": 5}),
            "first_name": forms.TextInput(attrs={"autocomplete": "given-name"}),
            "last_name": forms.TextInput(attrs={"autocomplete": "family-name"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel", "type": "tel"}),
            "callback_time": forms.TextInput(attrs={"placeholder": "z. B. werktags ab 16 Uhr"}),
        }

    def __init__(self, *args, mode: str = "contact", **kwargs):
        super().__init__(*args, **kwargs)
        self.mode = mode
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True
        if mode == "contact":
            self.fields["topic"] = forms.ChoiceField(label="Ihr Anliegen", choices=TOPICS, initial="sales")
            self.fields["subject"].required = True
            self.fields["message"].required = True
            self.fields["email"].required = True
            del self.fields["callback_time"]
        elif mode == "vehicle":
            self.fields["kind"] = forms.ChoiceField(
                label="Art der Anfrage", widget=forms.RadioSelect,
                choices=[(InquiryKind.VEHICLE, "Fahrzeug anfragen"), (InquiryKind.CALLBACK, "Rückruf anfordern")],
                initial=InquiryKind.VEHICLE)
            del self.fields["subject"]
        elif mode == "workshop":
            self.fields["message"].required = True
            self.fields["message"].label = "Ihr Anliegen"
            self.fields["email"].required = True
            del self.fields["subject"]
            del self.fields["callback_time"]
        self.order_fields(["topic", "kind", "first_name", "last_name", "email", "phone", "callback_time",
                           "subject", "message", "privacy"])

    def clean_phone(self):
        phone = (self.cleaned_data.get("phone") or "").strip()
        if phone and not all(c.isdigit() or c in "+ /()-" for c in phone):
            raise forms.ValidationError("Bitte geben Sie eine gültige Telefonnummer ein.")
        if phone and sum(c.isdigit() for c in phone) < 6:
            raise forms.ValidationError("Die Telefonnummer ist zu kurz.")
        return phone

    def clean(self):
        cleaned = super().clean()
        kind = cleaned.get("kind")
        if kind == InquiryKind.CALLBACK:
            if not cleaned.get("phone"):
                self.add_error("phone", "Für einen Rückruf benötigen wir Ihre Telefonnummer.")
        elif self.mode == "vehicle" and not cleaned.get("email") and not cleaned.get("phone"):
            self.add_error("email", "Bitte geben Sie eine E-Mail-Adresse oder Telefonnummer an.")
        return cleaned

    @property
    def resolved_kind(self) -> str:
        if self.mode == "vehicle":
            return self.cleaned_data.get("kind") or InquiryKind.VEHICLE
        if self.mode == "workshop":
            return InquiryKind.WORKSHOP
        return InquiryKind.GENERAL

    @property
    def resolved_department(self) -> str:
        if self.mode == "workshop":
            return Department.WORKSHOP
        if self.mode == "contact" and self.cleaned_data.get("topic") == "workshop":
            return Department.WORKSHOP
        return Department.SALES
