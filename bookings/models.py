import secrets
import uuid

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.db.models import Q
from django.db.models.signals import post_delete
from django.dispatch import receiver

from core.models import Department


def private_storage():
    """Speicher außerhalb des öffentlichen Media-Ordners (nur über den Verwaltungsbereich abrufbar)."""
    return FileSystemStorage(location=settings.PRIVATE_MEDIA_ROOT, base_url=None)


class AppointmentTypeQuerySet(models.QuerySet):
    def bookable(self, department: str):
        from workshop.models import ServiceCategory

        qs = self.filter(department=department, is_active=True)
        if department == Department.WORKSHOP:
            public_ids = ServiceCategory.objects.public().values("pk")
            # Terminarten mit verknüpfter Leistung nur, wenn diese Leistung öffentlich angeboten wird
            qs = qs.filter(Q(service_category__isnull=True) | Q(service_category__in=public_ids))
        return qs.order_by("order", "name")


class AppointmentType(models.Model):
    department = models.CharField("Bereich", max_length=20, choices=Department.choices)
    name = models.CharField("Bezeichnung", max_length=100)
    service_category = models.ForeignKey(
        "workshop.ServiceCategory", on_delete=models.SET_NULL, null=True, blank=True,
        verbose_name="Verknüpfte Werkstattleistung",
        help_text="Nur Werkstatt: Die Terminart ist nur buchbar, solange diese Leistung öffentlich angeboten wird.")
    slots = models.PositiveSmallIntegerField(
        "Belegte Zeitfenster", default=1,
        help_text="Anzahl aufeinanderfolgender Zeitfenster, die ein Termin belegt (z. B. 2 = doppelte Dauer).")
    is_active = models.BooleanField("Buchbar", default=True)
    order = models.PositiveSmallIntegerField("Reihenfolge", default=0)

    objects = AppointmentTypeQuerySet.as_manager()

    class Meta:
        verbose_name = "Terminart"
        verbose_name_plural = "Terminarten"
        ordering = ["department", "order", "name"]

    def __str__(self):
        return self.name


class AppointmentStatus(models.TextChoices):
    NEW = "neu", "Neu eingegangen"
    IN_PROGRESS = "in_bearbeitung", "In Bearbeitung"
    CONFIRMED = "bestaetigt", "Bestätigt"
    DONE = "abgeschlossen", "Abgeschlossen"
    CANCELLED = "storniert", "Storniert"
    DECLINED = "abgelehnt", "Abgelehnt"


# Diese Status geben das Zeitfenster wieder frei
RELEASING_STATUSES = {AppointmentStatus.CANCELLED, AppointmentStatus.DECLINED}
OPEN_STATUSES = [AppointmentStatus.NEW, AppointmentStatus.IN_PROGRESS]


def _reference():
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "T-" + "".join(secrets.choice(alphabet) for _ in range(7))


class Appointment(models.Model):
    reference = models.CharField("Vorgangsnummer", max_length=12, unique=True, default=_reference, editable=False)
    public_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    department = models.CharField("Bereich", max_length=20, choices=Department.choices, db_index=True)
    appointment_type = models.ForeignKey(AppointmentType, on_delete=models.SET_NULL, null=True, blank=True,
                                         verbose_name="Terminart")
    type_label = models.CharField("Terminart (Bezeichnung)", max_length=100)
    date = models.DateField("Datum", db_index=True)
    time = models.TimeField("Uhrzeit")
    status = models.CharField("Status", max_length=20, choices=AppointmentStatus.choices,
                              default=AppointmentStatus.NEW, db_index=True)

    # Kunde
    first_name = models.CharField("Vorname", max_length=80)
    last_name = models.CharField("Nachname", max_length=80)
    phone = models.CharField("Telefon", max_length=40)
    email = models.EmailField("E-Mail")
    message = models.TextField("Nachricht / Problembeschreibung", blank=True)

    # Verkauf
    vehicle = models.ForeignKey("vehicles.Vehicle", on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="appointments", verbose_name="Fahrzeug aus dem Bestand")
    vehicle_label = models.CharField("Fahrzeug (Bezeichnung)", max_length=200, blank=True)

    # Werkstatt
    service_category = models.ForeignKey("workshop.ServiceCategory", on_delete=models.SET_NULL, null=True,
                                         blank=True, verbose_name="Werkstattleistung")
    car_make = models.CharField("Hersteller", max_length=60, blank=True)
    car_model = models.CharField("Modell", max_length=80, blank=True)
    car_first_registration = models.CharField("Erstzulassung", max_length=7, blank=True)
    car_license_plate = models.CharField("Kennzeichen", max_length=15, blank=True)
    car_mileage = models.PositiveIntegerField("Kilometerstand", null=True, blank=True)

    internal_notes = models.TextField("Interne Notizen", blank=True)
    privacy_consent_at = models.DateTimeField("Datenschutz bestätigt am", null=True, blank=True)
    notification_sent = models.BooleanField("Benachrichtigung versendet", default=False)
    customer_mail_sent = models.BooleanField("Kundenbestätigung versendet", default=False)
    created_at = models.DateTimeField("Eingegangen", auto_now_add=True)
    updated_at = models.DateTimeField("Geändert", auto_now=True)

    class Meta:
        verbose_name = "Termin"
        verbose_name_plural = "Termine"
        ordering = ["date", "time"]
        permissions = [
            ("manage_sales_appointments", "Verkaufstermine verwalten"),
            ("manage_workshop_appointments", "Werkstatttermine verwalten"),
        ]

    def __str__(self):
        return f"{self.reference} – {self.full_name} ({self.date:%d.%m.%Y} {self.time:%H:%M})"

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def is_request(self) -> bool:
        return self.status in OPEN_STATUSES

    @property
    def is_active(self) -> bool:
        return self.status not in RELEASING_STATUSES

    @property
    def customer_vehicle(self) -> str:
        parts = [self.car_make, self.car_model]
        return " ".join(p for p in parts if p)


class SlotReservation(models.Model):
    """Belegung eines einzelnen Zeitfensters.

    Ein Termin kann mehrere aufeinanderfolgende Zeitfenster belegen. Der Unique-Constraint auf
    (Bereich, Datum, Uhrzeit, Platz) verhindert Doppelbuchungen auch bei gleichzeitigen Anfragen
    zuverlässig auf Datenbankebene.
    """

    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name="reservations")
    department = models.CharField(max_length=20, choices=Department.choices)
    date = models.DateField()
    time = models.TimeField()
    seat = models.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["department", "date", "time", "seat"], name="unique_slot_seat"),
        ]
        indexes = [models.Index(fields=["department", "date"])]

    def __str__(self):
        return f"{self.department} {self.date} {self.time} Platz {self.seat}"


def appointment_image_path(instance, filename):
    return f"termine/{instance.appointment.public_token}/{uuid.uuid4().hex}.webp"


class AppointmentImage(models.Model):
    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(storage=private_storage, upload_to=appointment_image_path)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Kundenbild"
        verbose_name_plural = "Kundenbilder"


class AppointmentEvent(models.Model):
    """Verlauf: Statusänderungen, Verschiebungen und Notizen (Nachvollziehbarkeit)."""

    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name="events")
    created_at = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    text = models.CharField(max_length=300)

    class Meta:
        ordering = ["-created_at"]


@receiver(post_delete, sender=AppointmentImage)
def _delete_private_image(sender, instance, **kwargs):
    if instance.image and instance.image.name:
        instance.image.storage.delete(instance.image.name)
