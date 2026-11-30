import uuid

from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from core.images import make_variant, process_image_field, validate_image_upload


class Condition(models.TextChoices):
    NEW = "neu", "Neuwagen"
    USED = "gebraucht", "Gebrauchtwagen"
    YEAR = "jahreswagen", "Jahreswagen"
    DEMO = "vorfuehrwagen", "Vorführwagen"


USED_CONDITIONS = [Condition.USED, Condition.YEAR, Condition.DEMO]


class Status(models.TextChoices):
    DRAFT = "entwurf", "Entwurf"
    PUBLISHED = "veroeffentlicht", "Veröffentlicht"
    INACTIVE = "deaktiviert", "Deaktiviert"
    RESERVED = "reserviert", "Reserviert"
    SOLD = "verkauft", "Verkauft"


# Öffentlich sichtbar sind veröffentlichte und reservierte Fahrzeuge
PUBLIC_STATUSES = [Status.PUBLISHED, Status.RESERVED]


class BodyType(models.TextChoices):
    SEDAN = "limousine", "Limousine"
    ESTATE = "kombi", "Kombi"
    SUV = "suv", "SUV / Geländewagen"
    HATCH = "kleinwagen", "Kleinwagen"
    COMPACT = "kompakt", "Kompaktklasse"
    COUPE = "coupe", "Coupé"
    CABRIO = "cabrio", "Cabrio / Roadster"
    VAN = "van", "Van / Minibus"
    TRANSPORTER = "transporter", "Transporter"
    PICKUP = "pickup", "Pick-up"
    OTHER = "sonstige", "Sonstige"


class Fuel(models.TextChoices):
    PETROL = "benzin", "Benzin"
    DIESEL = "diesel", "Diesel"
    ELECTRIC = "elektro", "Elektro"
    HYBRID = "hybrid", "Hybrid (Benzin/Elektro)"
    HYBRID_DIESEL = "hybrid_diesel", "Hybrid (Diesel/Elektro)"
    PHEV = "plugin_hybrid", "Plug-in-Hybrid"
    CNG = "erdgas", "Erdgas (CNG)"
    LPG = "autogas", "Autogas (LPG)"
    HYDROGEN = "wasserstoff", "Wasserstoff"
    OTHER = "sonstige", "Sonstige"


class Transmission(models.TextChoices):
    MANUAL = "schaltgetriebe", "Schaltgetriebe"
    AUTOMATIC = "automatik", "Automatik"
    SEMI = "halbautomatik", "Halbautomatik"


class Drive(models.TextChoices):
    FRONT = "front", "Frontantrieb"
    REAR = "heck", "Heckantrieb"
    AWD = "allrad", "Allradantrieb"


class VatType(models.TextChoices):
    VAT = "ausweisbar", "MwSt. ausweisbar"
    MARGIN = "differenz", "Differenzbesteuert (§ 25a UStG), MwSt. nicht ausweisbar"
    NONE = "privat", "Keine MwSt. (Kommissionsverkauf / privat)"


class CO2Class(models.TextChoices):
    A = "A", "A"
    B = "B", "B"
    C = "C", "C"
    D = "D", "D"
    E = "E", "E"
    F = "F", "F"
    G = "G", "G"


class VehicleQuerySet(models.QuerySet):
    def public(self):
        return self.filter(status__in=PUBLIC_STATUSES)

    def available(self):
        return self.filter(status=Status.PUBLISHED)


class Vehicle(models.Model):
    # Kennung & Status
    internal_number = models.CharField("Interne Fahrzeugnummer", max_length=40, blank=True, db_index=True,
                                       help_text="Optional, z. B. aus dem Warenwirtschaftssystem. Wird beim CSV-Import "
                                                 "zur Aktualisierung bestehender Fahrzeuge verwendet.")
    slug = models.SlugField("URL-Kürzel", max_length=160, unique=True, blank=True,
                            help_text="Wird automatisch erzeugt, wenn leer.")
    status = models.CharField("Status", max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    condition = models.CharField("Zustand", max_length=20, choices=Condition.choices, default=Condition.USED,
                                 db_index=True)
    is_featured = models.BooleanField("Als besonderes Angebot hervorheben", default=False)
    is_demo = models.BooleanField(
        "Beispieldatensatz", default=False,
        help_text="Nur für Test-/Demozwecke. Wird öffentlich deutlich als Beispiel gekennzeichnet.")

    # Fahrzeug
    make = models.CharField("Hersteller", max_length=60, db_index=True)
    model = models.CharField("Modell", max_length=80, db_index=True)
    variant = models.CharField("Modellvariante", max_length=140, blank=True)
    body_type = models.CharField("Fahrzeugtyp", max_length=20, choices=BodyType.choices, default=BodyType.SEDAN)
    first_registration = models.DateField("Erstzulassung", null=True, blank=True,
                                          help_text="Monat/Jahr. Bei Neuwagen leer lassen.")
    mileage_km = models.PositiveIntegerField("Kilometerstand (km)", default=0)
    fuel = models.CharField("Kraftstoffart", max_length=20, choices=Fuel.choices, default=Fuel.PETROL)
    transmission = models.CharField("Getriebe", max_length=20, choices=Transmission.choices,
                                    default=Transmission.AUTOMATIC)
    power_kw = models.PositiveIntegerField("Leistung (kW)", null=True, blank=True)
    displacement_ccm = models.PositiveIntegerField("Hubraum (cm³)", null=True, blank=True)
    drive = models.CharField("Antriebsart", max_length=20, choices=Drive.choices, blank=True)
    exterior_color = models.CharField("Außenfarbe", max_length=80, blank=True)
    interior = models.CharField("Innenausstattung", max_length=120, blank=True, help_text="z. B. Leder Schwarz")
    doors = models.PositiveSmallIntegerField("Türen", null=True, blank=True)
    seats = models.PositiveSmallIntegerField("Sitzplätze", null=True, blank=True)
    emission_class = models.CharField("Schadstoffklasse", max_length=30, blank=True, help_text="z. B. Euro 6e")
    previous_owners = models.PositiveSmallIntegerField("Vorbesitzer", null=True, blank=True)
    hu_until = models.DateField("HU gültig bis", null=True, blank=True)
    accident_free = models.BooleanField("Unfallfrei", null=True, blank=True)

    # Verbrauch & Emissionen (Pkw-EnVKV / WLTP)
    consumption_combined = models.DecimalField("Kraftstoffverbrauch kombiniert (l/100 km bzw. kg/100 km)",
                                               max_digits=5, decimal_places=1, null=True, blank=True)
    power_consumption_combined = models.DecimalField("Stromverbrauch kombiniert (kWh/100 km)",
                                                     max_digits=5, decimal_places=1, null=True, blank=True)
    co2_emissions = models.PositiveIntegerField("CO₂-Emissionen kombiniert (g/km)", null=True, blank=True)
    co2_class = models.CharField("CO₂-Klasse", max_length=1, choices=CO2Class.choices, blank=True)
    electric_range_km = models.PositiveIntegerField("Elektrische Reichweite (km)", null=True, blank=True)
    consumption_details = models.TextField(
        "Weitere Verbrauchsangaben", blank=True,
        help_text="z. B. gewichtet kombinierte Werte bei Plug-in-Hybriden, Werte bei entladener Batterie, "
                  "CO₂-Kosten-Angaben. Eine Angabe pro Zeile.")

    # Preis
    price = models.DecimalField("Preis (€)", max_digits=10, decimal_places=2)
    vat_type = models.CharField("Umsatzsteuer", max_length=20, choices=VatType.choices, default=VatType.VAT)
    price_note = models.CharField("Preishinweis", max_length=200, blank=True,
                                  help_text="z. B. „zzgl. Überführung 990 €“")

    # Ausstattung (eine Angabe pro Zeile)
    features_special = models.TextField("Sonderausstattung", blank=True)
    features_standard = models.TextField("Serienausstattung", blank=True)
    features_safety = models.TextField("Sicherheit", blank=True)
    features_comfort = models.TextField("Komfort", blank=True)
    features_multimedia = models.TextField("Multimedia & Navigation", blank=True)

    # Texte & Zusatzleistungen
    description = models.TextField("Fahrzeugbeschreibung", blank=True)
    warranty = models.TextField("Garantie & Gewährleistung", blank=True)
    financing_available = models.BooleanField("Finanzierung möglich", default=False)
    financing_text = models.TextField("Hinweise zur Finanzierung", blank=True,
                                      help_text="Konkrete Finanzierungsbeispiele nur mit vollständigen Pflichtangaben.")
    trade_in_available = models.BooleanField("Inzahlungnahme möglich", default=False)

    # SEO
    meta_title = models.CharField("Seitentitel (SEO)", max_length=70, blank=True,
                                  help_text="Leer = automatisch aus Hersteller, Modell und Ort.")
    meta_description = models.CharField("Meta-Beschreibung (SEO)", max_length=170, blank=True)

    created_at = models.DateTimeField("Angelegt", auto_now_add=True)
    updated_at = models.DateTimeField("Geändert", auto_now=True)
    published_at = models.DateTimeField("Veröffentlicht am", null=True, blank=True, db_index=True)
    sold_at = models.DateTimeField("Verkauft am", null=True, blank=True)

    objects = VehicleQuerySet.as_manager()

    class Meta:
        verbose_name = "Fahrzeug"
        verbose_name_plural = "Fahrzeuge"
        ordering = ["-published_at", "-created_at"]
        permissions = [("import_vehicles", "Fahrzeuge per CSV importieren")]
        indexes = [models.Index(fields=["status", "price"]), models.Index(fields=["status", "mileage_km"])]

    def __str__(self):
        return self.title

    # ------------------------------------------------------------ Darstellung
    @property
    def title(self) -> str:
        return f"{self.make} {self.model}".strip()

    @property
    def full_title(self) -> str:
        return f"{self.title} {self.variant}".strip()

    @property
    def power_ps(self) -> int | None:
        return round(self.power_kw * 1.35962) if self.power_kw else None

    @property
    def is_new(self) -> bool:
        return self.condition == Condition.NEW

    @property
    def is_public(self) -> bool:
        return self.status in PUBLIC_STATUSES

    @property
    def is_electric(self) -> bool:
        return self.fuel == Fuel.ELECTRIC

    @property
    def vat_label(self) -> str:
        if self.vat_type == VatType.VAT:
            return "inkl. 19 % MwSt."
        if self.vat_type == VatType.MARGIN:
            return "MwSt. nicht ausweisbar (Differenzbesteuerung nach § 25a UStG)"
        return "keine MwSt. ausweisbar"

    @property
    def has_consumption_data(self) -> bool:
        return any(v not in (None, "") for v in (
            self.consumption_combined, self.power_consumption_combined, self.co2_emissions, self.co2_class))

    @property
    def consumption_missing_warning(self) -> bool:
        """Neuwagen benötigen i. d. R. Verbrauchs-/CO₂-Angaben nach Pkw-EnVKV."""
        return self.is_new and not (self.co2_class and (self.co2_emissions is not None))

    def feature_groups(self):
        groups = [
            ("Sonderausstattung", self.features_special), ("Serienausstattung", self.features_standard),
            ("Sicherheit", self.features_safety), ("Komfort", self.features_comfort),
            ("Multimedia & Navigation", self.features_multimedia),
        ]
        return [(label, [l.strip().lstrip("-•* ") for l in text.splitlines() if l.strip()])
                for label, text in groups if text.strip()]

    def main_image(self):
        images = getattr(self, "_prefetched_objects_cache", {}).get("images")
        if images is not None:
            imgs = list(images)
            return next((i for i in imgs if i.is_main), imgs[0] if imgs else None)
        return self.images.filter(is_main=True).first() or self.images.first()

    def get_absolute_url(self):
        return reverse("vehicles:detail", kwargs={"slug": self.slug})

    def whatsapp_message(self) -> str:
        ref = f" (Nr. {self.internal_number})" if self.internal_number else ""
        return f"Hallo, ich interessiere mich für den {self.full_title}{ref}: {self.get_absolute_url()}"

    # ------------------------------------------------------------ Speichern
    def _build_slug(self) -> str:
        parts = [self.make, self.model, self.variant[:40] if self.variant else ""]
        base = slugify(" ".join(p for p in parts if p))[:120] or "fahrzeug"
        return f"{base}-{uuid.uuid4().hex[:6]}"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self._build_slug()
        now = timezone.now()
        if self.status in PUBLIC_STATUSES and not self.published_at:
            self.published_at = now
        if self.status == Status.SOLD and not self.sold_at:
            self.sold_at = now
        if self.status != Status.SOLD:
            self.sold_at = None
        if self.condition == Condition.NEW and self.mileage_km is None:
            self.mileage_km = 0
        super().save(*args, **kwargs)


def vehicle_image_path(instance, filename):
    return f"fahrzeuge/{instance.vehicle_id}/{filename}"


class VehicleImage(models.Model):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField("Bild", upload_to=vehicle_image_path, validators=[validate_image_upload])
    thumbnail = models.ImageField(upload_to=vehicle_image_path, blank=True, editable=False)
    card = models.ImageField(upload_to=vehicle_image_path, blank=True, editable=False)
    alt_text = models.CharField("Bildbeschreibung (Alt-Text)", max_length=160, blank=True)
    order = models.PositiveSmallIntegerField("Reihenfolge", default=0)
    is_main = models.BooleanField("Hauptbild", default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Fahrzeugbild"
        verbose_name_plural = "Fahrzeugbilder"
        ordering = ["-is_main", "order", "id"]

    def __str__(self):
        return f"Bild {self.pk} – {self.vehicle}"

    @property
    def alt(self) -> str:
        return self.alt_text or self.vehicle.full_title

    def save(self, *args, **kwargs):
        is_new_upload = process_image_field(self.image, max_px=2200, quality=82)
        super().save(*args, **kwargs)
        if is_new_upload or not self.thumbnail:
            self.card.save(f"card-{self.pk}.webp", make_variant(self.image, 900), save=False)
            self.thumbnail.save(f"thumb-{self.pk}.webp", make_variant(self.image, 320, quality=72), save=False)
            super().save(update_fields=["card", "thumbnail"])
        if self.is_main:
            VehicleImage.objects.filter(vehicle_id=self.vehicle_id).exclude(pk=self.pk).update(is_main=False)
        elif not VehicleImage.objects.filter(vehicle_id=self.vehicle_id, is_main=True).exists():
            VehicleImage.objects.filter(pk=self.pk).update(is_main=True)
            self.is_main = True

    def delete(self, *args, **kwargs):
        vehicle_id, was_main = self.vehicle_id, self.is_main
        result = super().delete(*args, **kwargs)
        if was_main:
            nxt = VehicleImage.objects.filter(vehicle_id=vehicle_id).order_by("order", "id").first()
            if nxt:
                VehicleImage.objects.filter(pk=nxt.pk).update(is_main=True)
        return result


@receiver(post_delete, sender=VehicleImage)
def _delete_image_files(sender, instance, **kwargs):
    """Entfernt Bilddateien auch beim kaskadierenden Löschen eines Fahrzeugs."""
    for f in (instance.image, instance.card, instance.thumbnail):
        if f and f.name:
            f.storage.delete(f.name)
