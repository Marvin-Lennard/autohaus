import re
from datetime import date

from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.models import Group, User
from django.forms import inlineformset_factory, modelformset_factory

from bookings.models import Appointment, AppointmentStatus, AppointmentType
from core.models import ClosedDay, Highlight, OpeningHours, SiteSettings, TeamMember
from inquiries.models import Inquiry
from vehicles.models import Vehicle
from workshop.models import ServiceCategory, ServiceFAQ, ServiceItem

from .roles import ROLE_DESCRIPTIONS, ROLES


class MonthYearField(forms.DateField):
    """Eingabe als MM/JJJJ (oder JJJJ-MM vom Monats-Picker) → Datum am Monatsersten."""

    widget = forms.TextInput(attrs={"placeholder": "MM/JJJJ", "inputmode": "numeric"})

    def prepare_value(self, value):
        if isinstance(value, date):
            return value.strftime("%m/%Y")
        return value

    def to_python(self, value):
        if value in self.empty_values:
            return None
        if isinstance(value, date):
            return value.replace(day=1)
        value = str(value).strip()
        m = re.fullmatch(r"(\d{1,2})[./-](\d{4})", value)
        if m:
            month, year = int(m.group(1)), int(m.group(2))
        else:
            m = re.fullmatch(r"(\d{4})-(\d{1,2})(?:-\d{1,2})?", value)
            if not m:
                raise forms.ValidationError("Bitte im Format MM/JJJJ angeben.")
            year, month = int(m.group(1)), int(m.group(2))
        if not (1 <= month <= 12 and 1900 <= year <= 2100):
            raise forms.ValidationError("Ungültiges Datum.")
        return date(year, month, 1)


class VehicleForm(forms.ModelForm):
    first_registration = MonthYearField(label="Erstzulassung", required=False,
                                        help_text="MM/JJJJ – bei Neuwagen leer lassen.")
    hu_until = MonthYearField(label="HU gültig bis", required=False)

    class Meta:
        model = Vehicle
        exclude = ["created_at", "updated_at", "published_at", "sold_at"]
        widgets = {
            f: forms.Textarea(attrs={"rows": 6, "placeholder": "Eine Angabe pro Zeile"})
            for f in ["features_special", "features_standard", "features_safety", "features_comfort",
                      "features_multimedia"]
        } | {
            "description": forms.Textarea(attrs={"rows": 8}),
            "warranty": forms.Textarea(attrs={"rows": 3}),
            "financing_text": forms.Textarea(attrs={"rows": 3}),
            "consumption_details": forms.Textarea(attrs={"rows": 3}),
            "accident_free": forms.Select(choices=[("", "Keine Angabe"), (True, "Ja"), (False, "Nein")]),
        }

    FIELDSETS = [
        ("Status & Veröffentlichung", ["status", "condition", "is_featured", "internal_number", "is_demo"]),
        ("Fahrzeug", ["make", "model", "variant", "body_type", "first_registration", "mileage_km",
                      "exterior_color", "interior", "doors", "seats", "previous_owners", "hu_until", "accident_free"]),
        ("Technik", ["fuel", "transmission", "power_kw", "displacement_ccm", "drive", "emission_class"]),
        ("Verbrauch & Emissionen (Pflichtangaben)", ["consumption_combined", "power_consumption_combined",
                                                     "co2_emissions", "co2_class", "electric_range_km",
                                                     "consumption_details"]),
        ("Preis", ["price", "vat_type", "price_note"]),
        ("Ausstattung", ["features_special", "features_standard", "features_safety", "features_comfort",
                         "features_multimedia"]),
        ("Beschreibung & Leistungen", ["description", "warranty", "financing_available", "financing_text",
                                       "trade_in_available"]),
        ("Suchmaschinen (optional)", ["slug", "meta_title", "meta_description"]),
    ]

    def fieldsets(self):
        return [(title, [self[name] for name in names if name in self.fields]) for title, names in self.FIELDSETS]

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("condition") != "neu" and not cleaned.get("first_registration"):
            self.add_error("first_registration", "Bei Gebrauchtfahrzeugen ist die Erstzulassung erforderlich.")
        return cleaned


class VehicleImageUploadForm(forms.Form):
    images = forms.FileField(label="Bilder hochladen", required=True,
                             widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["images"].widget.allow_multiple_selected = True


class CSVImportForm(forms.Form):
    file = forms.FileField(label="CSV-Datei", widget=forms.ClearableFileInput(attrs={"accept": ".csv,text/csv"}))
    update_existing = forms.BooleanField(
        label="Bestehende Fahrzeuge mit gleicher interner Fahrzeugnummer aktualisieren", required=False, initial=True)
    publish = forms.BooleanField(label="Importierte Fahrzeuge sofort veröffentlichen", required=False,
                                 help_text="Ohne Haken werden sie als Entwurf angelegt (empfohlen, um Bilder zu ergänzen).")


class ServiceCategoryForm(forms.ModelForm):
    class Meta:
        model = ServiceCategory
        exclude = ["updated_at"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 6}),
            "scope": forms.Textarea(attrs={"rows": 5}),
            "benefits": forms.Textarea(attrs={"rows": 5}),
        }


ServiceItemFormSet = inlineformset_factory(
    ServiceCategory, ServiceItem, fields=["name", "description", "is_active", "order"], extra=2, can_delete=True)
ServiceFAQFormSet = inlineformset_factory(
    ServiceCategory, ServiceFAQ, fields=["question", "answer", "is_active", "order"], extra=1, can_delete=True,
    widgets={"answer": forms.Textarea(attrs={"rows": 3})})


class SiteSettingsForm(forms.ModelForm):
    class Meta:
        model = SiteSettings
        exclude = ["updated_at"]
        widgets = {
            "hero_subtitle": forms.Textarea(attrs={"rows": 3}),
            "offers_text": forms.Textarea(attrs={"rows": 3}),
            "workshop_intro": forms.Textarea(attrs={"rows": 4}),
            "workshop_process": forms.Textarea(attrs={"rows": 6}),
            "about_text": forms.Textarea(attrs={"rows": 10}),
            "impressum_text": forms.Textarea(attrs={"rows": 18}),
            "privacy_text": forms.Textarea(attrs={"rows": 24}),
            "vehicle_legal_note": forms.Textarea(attrs={"rows": 3}),
        }

    FIELDSETS = [
        ("unternehmen", "Unternehmen & Kontakt", [
            "company_name", "tagline", "logo", "logo_light", "street", "postal_code", "city", "region",
            "latitude", "longitude", "phone", "phone_workshop", "email", "whatsapp_number",
            "notification_email_sales", "notification_email_workshop"]),
        ("startseite", "Startseite", ["hero_title", "hero_subtitle", "hero_image", "hero_video", "offers_title",
                                      "offers_text"]),
        ("werkstatt", "Werkstatt", ["workshop_title", "workshop_intro", "workshop_image", "workshop_process"]),
        ("ueber-uns", "Über uns", ["about_title", "about_text", "about_image", "founded_year"]),
        ("social", "Social Media", ["facebook_url", "instagram_url", "youtube_url", "tiktok_url", "linkedin_url"]),
        ("seo", "SEO", ["meta_description"]),
        ("termine", "Terminbuchung", ["sales_slot_minutes", "sales_capacity", "sales_auto_confirm",
                                      "workshop_slot_minutes", "workshop_capacity", "booking_lead_hours",
                                      "booking_max_days"]),
        ("recht", "Rechtstexte", ["impressum_text", "privacy_text", "vehicle_legal_note"]),
    ]

    def fieldsets(self):
        return [(key, title, [self[n] for n in names]) for key, title, names in self.FIELDSETS]

    def clean_hero_video(self):
        f = self.cleaned_data.get("hero_video")
        if f and hasattr(f, "content_type"):
            if not f.name.lower().endswith((".mp4", ".webm")):
                raise forms.ValidationError("Bitte ein MP4- oder WebM-Video hochladen.")
            if f.size > 40 * 1024 * 1024:
                raise forms.ValidationError("Das Video ist zu groß (max. 40 MB).")
        return f

    def clean_whatsapp_number(self):
        value = (self.cleaned_data.get("whatsapp_number") or "").strip()
        digits = "".join(c for c in value if c.isdigit())
        if value and (len(digits) < 8 or digits.startswith("0")):
            raise forms.ValidationError("Bitte im internationalen Format ohne führende 0 angeben, z. B. 491701234567.")
        return digits


OpeningHoursFormSet = modelformset_factory(
    OpeningHours, fields=["department", "weekday", "opens", "closes"], extra=3, can_delete=True,
    widgets={"opens": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
             "closes": forms.TimeInput(attrs={"type": "time"}, format="%H:%M")})


class ClosedDayForm(forms.ModelForm):
    class Meta:
        model = ClosedDay
        fields = ["date", "department", "reason"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}


class HighlightForm(forms.ModelForm):
    class Meta:
        model = Highlight
        fields = ["title", "text", "icon", "place", "order", "is_active"]


class TeamMemberForm(forms.ModelForm):
    class Meta:
        model = TeamMember
        fields = ["name", "position", "department", "photo", "bio", "order", "is_active"]
        widgets = {"bio": forms.Textarea(attrs={"rows": 3})}


class AppointmentTypeForm(forms.ModelForm):
    class Meta:
        model = AppointmentType
        fields = ["department", "name", "service_category", "slots", "is_active", "order"]


class AppointmentUpdateForm(forms.Form):
    status = forms.ChoiceField(label="Status", choices=AppointmentStatus.choices)
    notify = forms.BooleanField(label="Kunden per E-Mail informieren (bei Bestätigung, Ablehnung, Stornierung)",
                                required=False, initial=True)
    customer_note = forms.CharField(label="Nachricht an den Kunden (optional)", required=False,
                                    widget=forms.Textarea(attrs={"rows": 2}))


class AppointmentNotesForm(forms.ModelForm):
    class Meta:
        model = Appointment
        fields = ["internal_notes", "car_make", "car_model", "car_first_registration", "car_license_plate",
                  "car_mileage", "vehicle"]
        widgets = {"internal_notes": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["vehicle"].queryset = Vehicle.objects.order_by("make", "model")
        self.fields["vehicle"].label = "Zugeordnetes Fahrzeug aus dem Bestand"
        self.fields["vehicle"].required = False


class RescheduleForm(forms.Form):
    date = forms.DateField(label="Neues Datum", widget=forms.DateInput(attrs={"type": "date"}))
    time = forms.TimeField(label="Neue Uhrzeit", widget=forms.Select(choices=[("", "Bitte Datum wählen")]))
    notify = forms.BooleanField(label="Kunden per E-Mail informieren", required=False, initial=True)
    customer_note = forms.CharField(label="Nachricht an den Kunden (optional)", required=False,
                                    widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.is_bound and self.data.get("time"):
            t = self.data.get("time")
            self.fields["time"].widget.choices = [("", "Bitte wählen"), (t, t)]


class InquiryUpdateForm(forms.ModelForm):
    class Meta:
        model = Inquiry
        fields = ["status", "internal_notes"]
        widgets = {"internal_notes": forms.Textarea(attrs={"rows": 5})}


class UserForm(forms.ModelForm):
    role = forms.ChoiceField(label="Rolle", choices=[(r, f"{r} – {ROLE_DESCRIPTIONS[r]}") for r in ROLES])
    password1 = forms.CharField(label="Passwort", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
                                required=False)
    password2 = forms.CharField(label="Passwort wiederholen", required=False,
                                widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "is_active"]
        labels = {"username": "Benutzername", "is_active": "Zugang aktiv"}
        help_texts = {"username": ""}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.creating = self.instance.pk is None
        if self.creating:
            self.fields["password1"].required = True
            self.fields["password2"].required = True
        else:
            self.fields["password1"].help_text = "Leer lassen, um das Passwort nicht zu ändern."
            current = self.instance.groups.filter(name__in=ROLES).first()
            if current:
                self.fields["role"].initial = current.name
            elif self.instance.is_superuser:
                self.fields["role"].initial = ROLES[0]

    def clean(self):
        cleaned = super().clean()
        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 or p2:
            if p1 != p2:
                self.add_error("password2", "Die Passwörter stimmen nicht überein.")
            else:
                try:
                    password_validation.validate_password(p1, self.instance)
                except forms.ValidationError as e:
                    self.add_error("password1", e)
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get("password1"):
            user.set_password(self.cleaned_data["password1"])
        if not user.is_superuser:
            user.is_staff = False  # Zugriff auf /systemadmin/ nur für Superuser
        if commit:
            user.save()
            user.groups.remove(*Group.objects.filter(name__in=ROLES))
            user.groups.add(Group.objects.get(name=self.cleaned_data["role"]))
        return user
