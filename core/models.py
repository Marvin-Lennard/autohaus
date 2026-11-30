from django.core.cache import cache
from django.db import models

from .images import process_image_field, validate_image_upload

PLACEHOLDER = "[Platzhalter]"

DEFAULT_IMPRESSUM = """[PLATZHALTER – IMPRESSUM]

Dieser Text ist ein Platzhalter und muss durch ein rechtlich geprüftes Impressum ersetzt werden
(Angaben gemäß § 5 DDG, u. a. Firmenname, Rechtsform, vertretungsberechtigte Personen, Anschrift,
Kontakt, Registereintrag, Umsatzsteuer-ID, ggf. Aufsichtsbehörde und Angaben zur Streitbeilegung).

Bearbeitung: Verwaltung → Einstellungen → Rechtstexte."""

DEFAULT_PRIVACY = """[PLATZHALTER – DATENSCHUTZERKLÄRUNG]

Dieser Text ist ein Platzhalter und muss durch eine rechtlich geprüfte Datenschutzerklärung ersetzt werden.

Technische Hinweise für die Erstellung (bitte durch Fachperson prüfen lassen):
• Verantwortliche Stelle und Kontaktdaten, ggf. Datenschutzbeauftragte/r
• Hosting und Server-Logfiles
• Technisch notwendige Cookies (Sitzung, CSRF-Schutz, gespeicherte Einwilligung)
• Kontaktformular, Fahrzeuganfragen, Rückrufwünsche und Online-Terminbuchung
  (gespeicherte Daten, Zweck, Rechtsgrundlage, Speicherdauer)
• Hochgeladene Bilder bei Werkstattanfragen
• E-Mail-Versand von Bestätigungen und Benachrichtigungen
• Google Maps (wird erst nach aktiver Einwilligung geladen; Datenübermittlung an Google)
• WhatsApp-Verlinkung (Weiterleitung an WhatsApp/Meta erst nach Klick)
• Selbst gehostete Schriftarten (keine Verbindung zu Drittanbietern)
• Rechte der betroffenen Personen

Bearbeitung: Verwaltung → Einstellungen → Rechtstexte."""


class Department(models.TextChoices):
    SALES = "sales", "Fahrzeugverkauf"
    WORKSHOP = "workshop", "Werkstatt & Service"


class SiteSettings(models.Model):
    """Zentrale Website-Einstellungen (genau ein Datensatz)."""

    CACHE_KEY = "site_settings_v1"

    # Unternehmen
    company_name = models.CharField("Unternehmensname", max_length=120, default="[Firmenname]")
    tagline = models.CharField("Kurzbeschreibung / Slogan", max_length=200, blank=True)
    logo = models.ImageField("Logo (dunkel, für helle Flächen)", upload_to="branding/", blank=True,
                             validators=[validate_image_upload])
    logo_light = models.ImageField("Logo (hell, für dunkle Flächen)", upload_to="branding/", blank=True,
                                   validators=[validate_image_upload])
    street = models.CharField("Straße und Hausnummer", max_length=120, blank=True)
    postal_code = models.CharField("PLZ", max_length=10, blank=True)
    city = models.CharField("Ort", max_length=80, blank=True,
                            help_text="Wird auch für die lokale Suchmaschinenoptimierung verwendet.")
    region = models.CharField("Bundesland", max_length=80, blank=True)
    latitude = models.DecimalField("Breitengrad", max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField("Längengrad", max_digits=9, decimal_places=6, null=True, blank=True)
    phone = models.CharField("Telefon (Verkauf / Zentrale)", max_length=40, blank=True)
    phone_workshop = models.CharField("Telefon Werkstatt", max_length=40, blank=True,
                                      help_text="Leer lassen, wenn identisch mit der Zentrale.")
    email = models.EmailField("E-Mail (öffentlich)", blank=True)
    whatsapp_number = models.CharField(
        "WhatsApp-Nummer", max_length=30, blank=True,
        help_text="Internationales Format ohne Leerzeichen, z. B. 491701234567. Leer = WhatsApp-Button ausblenden.")
    notification_email_sales = models.EmailField(
        "Benachrichtigungen Verkauf an", blank=True,
        help_text="Empfänger für Fahrzeuganfragen und Verkaufstermine. Leer = öffentliche E-Mail.")
    notification_email_workshop = models.EmailField(
        "Benachrichtigungen Werkstatt an", blank=True,
        help_text="Empfänger für Werkstattanfragen und -termine. Leer = öffentliche E-Mail.")

    # Startseite
    hero_title = models.CharField("Startseite: Überschrift", max_length=140,
                                  default="Fahrzeuge mit Anspruch. Service mit Verstand.")
    hero_subtitle = models.TextField(
        "Startseite: Einleitung", blank=True,
        default="Neu- und Gebrauchtwagen, persönliche Beratung und eine eigene Werkstatt – alles an einem Ort.")
    hero_image = models.ImageField("Startseite: Hero-Bild", upload_to="branding/", blank=True,
                                   validators=[validate_image_upload])
    hero_video = models.FileField("Startseite: Hero-Video (MP4, optional)", upload_to="branding/", blank=True)
    offers_title = models.CharField("Startseite: Titel Angebote", max_length=120, default="Besondere Angebote")
    offers_text = models.TextField("Startseite: Text Angebote", blank=True)

    # Werkstatt
    workshop_title = models.CharField("Werkstatt: Überschrift", max_length=140, default="Werkstatt & Service")
    workshop_intro = models.TextField(
        "Werkstatt: Einleitung", blank=True,
        default="Wartung, Reparatur und Diagnose – sorgfältig ausgeführt und transparent erklärt.")
    workshop_image = models.ImageField("Werkstatt: Bild", upload_to="branding/", blank=True,
                                       validators=[validate_image_upload])
    workshop_process = models.TextField(
        "Werkstatt: Serviceablauf", blank=True,
        default=(
            "Termin anfragen | Online, telefonisch oder per WhatsApp – mit Beschreibung Ihres Anliegens.\n"
            "Bestätigung | Wir prüfen Ihre Anfrage und bestätigen den Termin verbindlich.\n"
            "Fahrzeugannahme | Gemeinsame Besprechung des Auftrags und der voraussichtlichen Kosten.\n"
            "Ausführung | Fachgerechte Arbeit – zusätzliche Arbeiten nur nach Rücksprache.\n"
            "Übergabe | Erläuterung der durchgeführten Arbeiten und transparente Rechnung."
        ),
        help_text="Ein Schritt pro Zeile im Format: Titel | Beschreibung")

    # Über uns
    about_title = models.CharField("Über uns: Überschrift", max_length=140, default="Über uns")
    about_text = models.TextField("Über uns: Text", blank=True,
                                  default="[Platzhalter: Unternehmensbeschreibung im Verwaltungsbereich ergänzen]")
    about_image = models.ImageField("Über uns: Bild", upload_to="branding/", blank=True,
                                    validators=[validate_image_upload])
    founded_year = models.PositiveIntegerField("Gründungsjahr", null=True, blank=True)

    # Social Media
    facebook_url = models.URLField("Facebook", blank=True)
    instagram_url = models.URLField("Instagram", blank=True)
    youtube_url = models.URLField("YouTube", blank=True)
    tiktok_url = models.URLField("TikTok", blank=True)
    linkedin_url = models.URLField("LinkedIn", blank=True)

    # SEO
    meta_description = models.CharField(
        "Standard-Meta-Beschreibung", max_length=300, blank=True,
        help_text="Wird verwendet, wenn eine Seite keine eigene Beschreibung hat.")

    # Terminbuchung
    sales_slot_minutes = models.PositiveSmallIntegerField("Verkauf: Termindauer (Min.)", default=60)
    sales_capacity = models.PositiveSmallIntegerField(
        "Verkauf: parallele Termine", default=1, help_text="Wie viele Termine pro Zeitfenster gleichzeitig möglich sind.")
    sales_auto_confirm = models.BooleanField(
        "Verkaufstermine sofort bestätigen", default=False,
        help_text="Wenn deaktiviert, werden Verkaufstermine ebenfalls zuerst als Anfrage behandelt.")
    workshop_slot_minutes = models.PositiveSmallIntegerField("Werkstatt: Zeitfenster (Min.)", default=60)
    workshop_capacity = models.PositiveSmallIntegerField("Werkstatt: parallele Annahmen", default=1)
    booking_lead_hours = models.PositiveSmallIntegerField(
        "Mindestvorlauf (Stunden)", default=24, help_text="Frühester buchbarer Zeitpunkt ab jetzt.")
    booking_max_days = models.PositiveSmallIntegerField("Buchbar bis (Tage im Voraus)", default=60)

    # Rechtstexte
    impressum_text = models.TextField("Impressum", default=DEFAULT_IMPRESSUM)
    privacy_text = models.TextField("Datenschutzerklärung", default=DEFAULT_PRIVACY)
    vehicle_legal_note = models.TextField(
        "Rechtlicher Hinweis bei Fahrzeugangeboten", blank=True,
        default=("Alle Angaben ohne Gewähr. Irrtümer und Zwischenverkauf vorbehalten. "
                 "[Platzhalter: Hinweis rechtlich prüfen lassen, z. B. zu Verbrauchs- und CO₂-Angaben nach Pkw-EnVKV.]"))

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Website-Einstellungen"
        verbose_name_plural = "Website-Einstellungen"

    def __str__(self):
        return "Website-Einstellungen"

    def save(self, *args, **kwargs):
        self.pk = 1
        for name in ("logo", "logo_light", "hero_image", "workshop_image", "about_image"):
            max_px = 600 if name.startswith("logo") else 2400
            process_image_field(getattr(self, name), max_px=max_px, keep_alpha=name.startswith("logo"))
        super().save(*args, **kwargs)
        cache.delete(self.CACHE_KEY)

    def delete(self, *args, **kwargs):  # Singleton darf nicht gelöscht werden
        return None

    @classmethod
    def load(cls) -> "SiteSettings":
        obj = cache.get(cls.CACHE_KEY)
        if obj is None:
            obj, _ = cls.objects.get_or_create(pk=1)
            cache.set(cls.CACHE_KEY, obj, 300)
        return obj

    # ------------------------------------------------------------ Hilfen
    @property
    def address_line(self) -> str:
        parts = [self.street, f"{self.postal_code} {self.city}".strip()]
        return ", ".join(p for p in parts if p)

    @property
    def has_address(self) -> bool:
        return bool(self.street and self.city)

    @property
    def city_or_region(self) -> str:
        return self.city or ""

    @property
    def phone_link(self) -> str:
        return "".join(c for c in self.phone if c.isdigit() or c == "+")

    @property
    def phone_workshop_display(self) -> str:
        return self.phone_workshop or self.phone

    @property
    def phone_workshop_link(self) -> str:
        return "".join(c for c in self.phone_workshop_display if c.isdigit() or c == "+")

    @property
    def whatsapp_digits(self) -> str:
        return "".join(c for c in self.whatsapp_number if c.isdigit())

    def notification_recipients(self, department: str) -> list[str]:
        if department == Department.WORKSHOP:
            addr = self.notification_email_workshop or self.email
        else:
            addr = self.notification_email_sales or self.email
        return [addr] if addr else []

    def process_steps(self):
        steps = []
        for line in self.workshop_process.splitlines():
            if not line.strip():
                continue
            title, _, text = line.partition("|")
            steps.append({"title": title.strip(), "text": text.strip()})
        return steps

    def social_links(self):
        links = [
            ("Facebook", self.facebook_url), ("Instagram", self.instagram_url), ("YouTube", self.youtube_url),
            ("TikTok", self.tiktok_url), ("LinkedIn", self.linkedin_url),
        ]
        return [{"name": n, "url": u} for n, u in links if u]

    @property
    def legal_texts_are_placeholders(self) -> bool:
        return "[PLATZHALTER" in self.impressum_text or "[PLATZHALTER" in self.privacy_text


class Weekday(models.IntegerChoices):
    MONDAY = 0, "Montag"
    TUESDAY = 1, "Dienstag"
    WEDNESDAY = 2, "Mittwoch"
    THURSDAY = 3, "Donnerstag"
    FRIDAY = 4, "Freitag"
    SATURDAY = 5, "Samstag"
    SUNDAY = 6, "Sonntag"


class OpeningHours(models.Model):
    """Öffnungszeiten je Bereich. Mehrere Zeilen pro Tag (z. B. Mittagspause) sind möglich.
    Die Online-Terminbuchung bietet ausschließlich Zeitfenster innerhalb dieser Zeiten an."""

    department = models.CharField("Bereich", max_length=20, choices=Department.choices)
    weekday = models.PositiveSmallIntegerField("Wochentag", choices=Weekday.choices)
    opens = models.TimeField("Von")
    closes = models.TimeField("Bis")

    class Meta:
        verbose_name = "Öffnungszeit"
        verbose_name_plural = "Öffnungszeiten"
        ordering = ["department", "weekday", "opens"]

    def __str__(self):
        return f"{self.get_department_display()} – {self.get_weekday_display()} {self.opens:%H:%M}–{self.closes:%H:%M}"

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.opens and self.closes and self.opens >= self.closes:
            raise ValidationError("Die Endzeit muss nach der Startzeit liegen.")


class ClosedDay(models.Model):
    """Feiertage, Betriebsurlaub o. Ä. – an diesen Tagen sind keine Termine buchbar."""

    date = models.DateField("Datum")
    department = models.CharField("Bereich", max_length=20, choices=Department.choices, blank=True,
                                  help_text="Leer = gilt für beide Bereiche.")
    reason = models.CharField("Anlass", max_length=120, blank=True)

    class Meta:
        verbose_name = "Schließtag"
        verbose_name_plural = "Schließtage"
        ordering = ["date"]

    def __str__(self):
        return f"{self.date:%d.%m.%Y} {self.reason}".strip()


class Highlight(models.Model):
    """Vorteile des Autohauses (Startseite / Über uns / Werkstatt)."""

    ICONS = [
        ("shield", "Schild / Sicherheit"), ("tool", "Werkzeug"), ("star", "Stern / Qualität"),
        ("clock", "Uhr / Zeit"), ("handshake", "Handschlag / Vertrauen"), ("car", "Fahrzeug"),
        ("euro", "Euro / Preis"), ("check", "Haken"), ("leaf", "Blatt / Umwelt"),
    ]
    PLACES = [("all", "Startseite & Über uns"), ("workshop", "Werkstatt")]

    title = models.CharField("Titel", max_length=80)
    text = models.CharField("Text", max_length=240)
    icon = models.CharField("Symbol", max_length=20, choices=ICONS, default="check")
    place = models.CharField("Anzeige auf", max_length=20, choices=PLACES, default="all")
    order = models.PositiveSmallIntegerField("Reihenfolge", default=0)
    is_active = models.BooleanField("Sichtbar", default=True)

    class Meta:
        verbose_name = "Vorteil"
        verbose_name_plural = "Vorteile"
        ordering = ["order", "id"]

    def __str__(self):
        return self.title


class TeamMember(models.Model):
    name = models.CharField("Name", max_length=100)
    position = models.CharField("Position", max_length=100, blank=True)
    department = models.CharField("Bereich", max_length=20, choices=Department.choices, blank=True)
    photo = models.ImageField("Foto", upload_to="team/", blank=True, validators=[validate_image_upload])
    bio = models.TextField("Kurzvorstellung", blank=True)
    order = models.PositiveSmallIntegerField("Reihenfolge", default=0)
    is_active = models.BooleanField("Sichtbar", default=True)

    class Meta:
        verbose_name = "Teammitglied"
        verbose_name_plural = "Team"
        ordering = ["order", "name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        process_image_field(self.photo, max_px=900)
        super().save(*args, **kwargs)
