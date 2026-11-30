"""DSGVO: Löscht abgeschlossene Anfragen und vergangene Termine nach Ablauf der Aufbewahrungsfrist.

Empfehlung: täglich per Cronjob / Aufgabenplanung ausführen.
    python manage.py purge_old_data            (Frist aus DATA_RETENTION_MONTHS, Standard 24)
    python manage.py purge_old_data --dry-run
"""
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from bookings.models import Appointment
from inquiries.models import Inquiry


class Command(BaseCommand):
    help = "Löscht alte Anfragen und Termine nach Ablauf der Aufbewahrungsfrist."

    def add_arguments(self, parser):
        parser.add_argument("--months", type=int, default=settings.DATA_RETENTION_MONTHS)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, months, dry_run, **options):
        cutoff = timezone.now() - timedelta(days=30 * months)
        inquiries = Inquiry.objects.filter(updated_at__lt=cutoff)
        appointments = Appointment.objects.filter(date__lt=cutoff.date(), updated_at__lt=cutoff)
        self.stdout.write(f"Älter als {months} Monate: {inquiries.count()} Anfragen, {appointments.count()} Termine.")
        if not dry_run:
            inquiries.delete()
            appointments.delete()
            self.stdout.write(self.style.SUCCESS("Gelöscht."))
