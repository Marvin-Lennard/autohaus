from django.db import models
from django.db.models import Exists, OuterRef
from django.urls import reverse
from django.utils.text import slugify

from core.images import process_image_field, validate_image_upload


class ServiceCategoryQuerySet(models.QuerySet):
    def public(self):
        """Nur freigegebene Kategorien mit mindestens einer freigegebenen Einzelleistung."""
        active_items = ServiceItem.objects.filter(category=OuterRef("pk"), is_active=True)
        return self.filter(is_active=True).filter(Exists(active_items)).order_by("order", "name")


class ServiceCategory(models.Model):
    ICONS = [
        ("tool", "Werkzeug"), ("gauge", "Tacho"), ("shield", "Schild"), ("bolt", "Elektronik"),
        ("leaf", "Klima / Umwelt"), ("check", "Prüfung"), ("car", "Fahrzeug"), ("star", "Stern"),
    ]

    name = models.CharField("Bezeichnung", max_length=100)
    slug = models.SlugField("URL-Kürzel", max_length=120, unique=True, blank=True)
    icon = models.CharField("Symbol", max_length=20, choices=ICONS, default="tool")
    short_description = models.CharField("Kurzbeschreibung", max_length=240, blank=True)
    description = models.TextField("Beschreibung", blank=True)
    scope = models.TextField("Serviceumfang (Erläuterung)", blank=True)
    benefits = models.TextField("Vorteile für Kunden", blank=True, help_text="Ein Vorteil pro Zeile.")
    image = models.ImageField("Bild", upload_to="werkstatt/", blank=True, validators=[validate_image_upload])
    order = models.PositiveSmallIntegerField("Reihenfolge", default=0)
    is_active = models.BooleanField(
        "Öffentlich anzeigen", default=False,
        help_text="Erscheint nur, wenn aktiviert UND mindestens eine Einzelleistung aktiviert ist.")
    meta_title = models.CharField("Seitentitel (SEO)", max_length=70, blank=True,
                                  help_text="Leer = automatisch, z. B. „Inspektion und Wartung in [Ort]“.")
    meta_description = models.CharField("Meta-Beschreibung (SEO)", max_length=170, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ServiceCategoryQuerySet.as_manager()

    class Meta:
        verbose_name = "Werkstattleistung (Kategorie)"
        verbose_name_plural = "Werkstattleistungen"
        ordering = ["order", "name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name)[:100] or "leistung"
            slug, i = base, 2
            while ServiceCategory.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, i = f"{base}-{i}", i + 1
            self.slug = slug
        process_image_field(self.image, max_px=2000)
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("workshop:detail", kwargs={"slug": self.slug})

    @property
    def is_public(self) -> bool:
        return self.is_active and self.items.filter(is_active=True).exists()

    def active_items(self):
        return self.items.filter(is_active=True)

    def benefit_list(self):
        return [b.strip().lstrip("-•* ") for b in self.benefits.splitlines() if b.strip()]


class ServiceItem(models.Model):
    category = models.ForeignKey(ServiceCategory, on_delete=models.CASCADE, related_name="items",
                                 verbose_name="Kategorie")
    name = models.CharField("Leistung", max_length=120)
    description = models.CharField("Kurzbeschreibung", max_length=240, blank=True)
    is_active = models.BooleanField("Wird angeboten", default=False)
    order = models.PositiveSmallIntegerField("Reihenfolge", default=0)

    class Meta:
        verbose_name = "Einzelleistung"
        verbose_name_plural = "Einzelleistungen"
        ordering = ["order", "id"]

    def __str__(self):
        return self.name


class ServiceFAQ(models.Model):
    category = models.ForeignKey(ServiceCategory, on_delete=models.CASCADE, related_name="faqs",
                                 verbose_name="Kategorie")
    question = models.CharField("Frage", max_length=200)
    answer = models.TextField("Antwort")
    order = models.PositiveSmallIntegerField("Reihenfolge", default=0)
    is_active = models.BooleanField("Sichtbar", default=True)

    class Meta:
        verbose_name = "Häufige Frage"
        verbose_name_plural = "Häufige Fragen"
        ordering = ["order", "id"]

    def __str__(self):
        return self.question
