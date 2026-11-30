from django.db import models

from core.models import Department


class InquiryKind(models.TextChoices):
    GENERAL = "allgemein", "Allgemeine Anfrage"
    VEHICLE = "fahrzeug", "Fahrzeuganfrage"
    CALLBACK = "rueckruf", "Rückrufbitte"
    WORKSHOP = "werkstatt", "Werkstattanfrage"


class InquiryStatus(models.TextChoices):
    NEW = "neu", "Neu"
    IN_PROGRESS = "in_bearbeitung", "In Bearbeitung"
    DONE = "erledigt", "Erledigt"


class Inquiry(models.Model):
    kind = models.CharField("Art", max_length=20, choices=InquiryKind.choices, default=InquiryKind.GENERAL,
                            db_index=True)
    department = models.CharField("Bereich", max_length=20, choices=Department.choices, default=Department.SALES,
                                  db_index=True)
    status = models.CharField("Status", max_length=20, choices=InquiryStatus.choices, default=InquiryStatus.NEW,
                              db_index=True)

    first_name = models.CharField("Vorname", max_length=80)
    last_name = models.CharField("Nachname", max_length=80)
    email = models.EmailField("E-Mail", blank=True)
    phone = models.CharField("Telefon", max_length=40, blank=True)
    subject = models.CharField("Betreff", max_length=160, blank=True)
    message = models.TextField("Nachricht", blank=True)
    callback_time = models.CharField("Bevorzugte Rückrufzeit", max_length=80, blank=True)

    vehicle = models.ForeignKey("vehicles.Vehicle", on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="inquiries", verbose_name="Fahrzeug")
    vehicle_label = models.CharField("Fahrzeug (Bezeichnung zum Zeitpunkt der Anfrage)", max_length=220, blank=True)
    service_category = models.ForeignKey("workshop.ServiceCategory", on_delete=models.SET_NULL, null=True,
                                         blank=True, related_name="inquiries", verbose_name="Werkstattleistung")
    service_label = models.CharField("Werkstattleistung (Bezeichnung)", max_length=120, blank=True)

    internal_notes = models.TextField("Interne Notizen", blank=True)
    privacy_consent_at = models.DateTimeField("Datenschutz bestätigt am", null=True, blank=True)
    notification_sent = models.BooleanField("Benachrichtigung versendet", default=False)
    customer_mail_sent = models.BooleanField("Eingangsbestätigung versendet", default=False)
    source_url = models.CharField("Gesendet von Seite", max_length=300, blank=True)
    created_at = models.DateTimeField("Eingegangen", auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField("Geändert", auto_now=True)

    class Meta:
        verbose_name = "Anfrage"
        verbose_name_plural = "Anfragen"
        ordering = ["-created_at"]
        permissions = [
            ("manage_sales_inquiries", "Verkaufsanfragen verwalten"),
            ("manage_workshop_inquiries", "Werkstattanfragen verwalten"),
        ]

    def __str__(self):
        return f"{self.get_kind_display()} von {self.full_name}"

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()
