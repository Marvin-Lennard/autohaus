import re
from datetime import date, datetime

from django import forms
from django.conf import settings

from core.images import validate_image_upload
from core.models import Department
from core.security import PrivacyConsentMixin, SpamFieldsMixin
from vehicles.models import Vehicle

from .availability import available_slots
from .models import Appointment, AppointmentType

MAX_CUSTOMER_IMAGES = 5


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        files = data if isinstance(data, (list, tuple)) else ([data] if data else [])
        files = [f for f in files if f]
        if len(files) > MAX_CUSTOMER_IMAGES:
            raise forms.ValidationError(f"Bitte laden Sie höchstens {MAX_CUSTOMER_IMAGES} Bilder hoch.")
        for f in files:
            if f.size > settings.MAX_IMAGE_UPLOAD_MB * 1024 * 1024:
                raise forms.ValidationError(f"„{f.name}“ ist größer als {settings.MAX_IMAGE_UPLOAD_MB} MB.")
            validate_image_upload(f)
        return files


class BaseBookingForm(SpamFieldsMixin, PrivacyConsentMixin, forms.ModelForm):
    department: str = ""

    appointment_type = forms.ModelChoiceField(queryset=AppointmentType.objects.none(), label="Terminart",
                                              empty_label="Bitte wählen")
    date = forms.DateField(label="Wunschdatum", widget=forms.DateInput(attrs={"type": "date"}))
    time = forms.CharField(label="Uhrzeit", widget=forms.Select(choices=[("", "Bitte zuerst Datum wählen")]))

    class Meta:
        model = Appointment
        fields = ["appointment_type", "date", "time", "first_name", "last_name", "phone", "email", "message"]
        widgets = {
            "message": forms.Textarea(attrs={"rows": 4}),
            "first_name": forms.TextInput(attrs={"autocomplete": "given-name"}),
            "last_name": forms.TextInput(attrs={"autocomplete": "family-name"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel", "type": "tel"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["appointment_type"].queryset = AppointmentType.objects.bookable(self.department)
        self.fields["phone"].required = True
        # Bei erneuter Anzeige (z. B. Validierungsfehler) gewählte Uhrzeit als Option erhalten
        if self.is_bound and self.data.get("time"):
            t = self.data.get("time")
            self.fields["time"].widget.choices = [("", "Bitte wählen"), (t, t)]

    def clean_phone(self):
        phone = (self.cleaned_data.get("phone") or "").strip()
        if not all(c.isdigit() or c in "+ /()-" for c in phone) or sum(c.isdigit() for c in phone) < 6:
            raise forms.ValidationError("Bitte geben Sie eine gültige Telefonnummer ein.")
        return phone

    def clean_time(self):
        value = (self.cleaned_data.get("time") or "").strip()
        try:
            return datetime.strptime(value, "%H:%M").time()
        except ValueError:
            raise forms.ValidationError("Bitte wählen Sie eine verfügbare Uhrzeit.")

    def clean(self):
        cleaned = super().clean()
        day, start, appt_type = cleaned.get("date"), cleaned.get("time"), cleaned.get("appointment_type")
        if day and start and appt_type:
            # Serverseitige Verfügbarkeitsprüfung – die Anzeige im Browser ist nur eine Hilfe
            if start not in available_slots(self.department, day, appt_type.slots):
                self.add_error("time", "Diese Uhrzeit ist leider nicht (mehr) verfügbar. Bitte wählen Sie eine andere.")
        return cleaned


class SalesBookingForm(BaseBookingForm):
    department = Department.SALES

    vehicle = forms.ModelChoiceField(queryset=Vehicle.objects.none(), required=False,
                                     label="Gewünschtes Fahrzeug (optional)", empty_label="Kein bestimmtes Fahrzeug",
                                     to_field_name="slug")

    class Meta(BaseBookingForm.Meta):
        fields = BaseBookingForm.Meta.fields + ["vehicle"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["vehicle"].queryset = Vehicle.objects.available().order_by("make", "model")
        self.fields["vehicle"].label_from_instance = lambda v: (
            f"{v.full_title} – {v.get_condition_display()}" + (f" (Nr. {v.internal_number})" if v.internal_number else ""))
        self.fields["message"].label = "Nachricht (optional)"
        self.order_fields(["appointment_type", "vehicle", "date", "time", "first_name", "last_name", "phone",
                           "email", "message", "privacy"])


class WorkshopBookingForm(BaseBookingForm):
    department = Department.WORKSHOP

    images = MultipleImageField(required=False, label=f"Bilder (optional, max. {MAX_CUSTOMER_IMAGES})")

    class Meta(BaseBookingForm.Meta):
        fields = BaseBookingForm.Meta.fields + ["car_make", "car_model", "car_first_registration",
                                                "car_license_plate", "car_mileage"]
        widgets = {
            **BaseBookingForm.Meta.widgets,
            "car_first_registration": forms.TextInput(attrs={"placeholder": "MM/JJJJ", "inputmode": "numeric"}),
            "car_license_plate": forms.TextInput(attrs={"placeholder": "z. B. AB-CD 123"}),
            "car_mileage": forms.NumberInput(attrs={"placeholder": "km", "min": 0}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["appointment_type"].label = "Gewünschte Werkstattleistung"
        self.fields["car_make"].required = True
        self.fields["car_model"].required = True
        self.fields["car_first_registration"].required = True
        self.fields["message"].label = "Beschreibung des Anliegens / Problems"
        self.order_fields(["appointment_type", "date", "time", "first_name", "last_name", "phone", "email",
                           "car_make", "car_model", "car_first_registration", "car_license_plate", "car_mileage",
                           "message", "images", "privacy"])

    def clean_car_first_registration(self):
        value = (self.cleaned_data.get("car_first_registration") or "").strip()
        m = re.fullmatch(r"(\d{1,2})[./-](\d{4})", value) or re.fullmatch(r"()(\d{4})", value)
        if not m:
            raise forms.ValidationError("Bitte im Format MM/JJJJ angeben, z. B. 03/2019.")
        month, year = m.group(1), int(m.group(2))
        if not (1950 <= year <= date.today().year + 1) or (month and not 1 <= int(month) <= 12):
            raise forms.ValidationError("Bitte prüfen Sie die Erstzulassung.")
        return f"{int(month):02d}/{year}" if month else str(year)

    def clean_car_license_plate(self):
        return (self.cleaned_data.get("car_license_plate") or "").strip().upper()
