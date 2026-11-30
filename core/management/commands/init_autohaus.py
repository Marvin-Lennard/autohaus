"""Legt die Grundstruktur an (idempotent, kann beliebig oft ausgeführt werden):

- Website-Einstellungen (mit Platzhaltern)
- Rollen und Berechtigungen
- Vorbereitete Werkstattleistungen – ALLE DEAKTIVIERT, bis der Betreiber sie freigibt
- Terminarten für Verkauf und Werkstatt

Es werden KEINE Fahrzeuge, Öffnungszeiten oder Kontaktdaten erfunden.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from bookings.models import AppointmentType
from core.models import Department, SiteSettings
from dashboard.roles import ensure_roles
from workshop.models import ServiceCategory, ServiceFAQ, ServiceItem

SERVICES = [
    {
        "name": "Inspektion und Wartung", "slug": "inspektion-wartung", "icon": "gauge",
        "short": "Regelmäßige Inspektion nach Herstellervorgaben – für Werterhalt, Sicherheit und Zuverlässigkeit.",
        "description": "Eine regelmäßige Inspektion hält Ihr Fahrzeug zuverlässig und sicher. Wir führen die Wartung "
                       "nach den Vorgaben des Herstellers durch und informieren Sie, bevor zusätzliche Arbeiten "
                       "anfallen.",
        "scope": "Der Umfang richtet sich nach Fahrzeug, Laufleistung und Wartungsplan des Herstellers. Vor Beginn "
                 "besprechen wir die anstehenden Arbeiten und die voraussichtlichen Kosten mit Ihnen.",
        "benefits": "Arbeiten nach Herstellervorgaben\nTransparente Kosten vor Auftragsbeginn\n"
                    "Zusätzliche Arbeiten nur nach Rücksprache",
        "items": ["Inspektionen nach Herstellervorgaben", "Ölwechsel", "Filterwechsel", "Wartungsarbeiten",
                  "Prüfung von Flüssigkeitsständen"],
        "faqs": [("Wie oft sollte mein Fahrzeug zur Inspektion?",
                  "Die Intervalle legt der Hersteller fest – meist nach Zeit oder Laufleistung. Häufig zeigt das "
                  "Fahrzeug den nächsten Termin selbst an. Wir prüfen das gern für Sie."),
                 ("Wie lange dauert eine Inspektion?",
                  "Das hängt vom Umfang ab. Bei der Terminbestätigung nennen wir Ihnen die voraussichtliche Dauer.")],
        "booking": ["Inspektion", "Ölwechsel"],
    },
    {
        "name": "Reparaturen", "slug": "reparaturen", "icon": "tool",
        "short": "Fachgerechte Reparaturen an Motor, Getriebe, Fahrwerk und Lenkung.",
        "description": "Ob Geräusch, Warnleuchte oder Verschleiß: Wir finden die Ursache und reparieren Ihr Fahrzeug "
                       "fachgerecht.",
        "scope": "Nach einer Diagnose erhalten Sie eine Einschätzung des Reparaturumfangs und der Kosten. "
                 "Die Reparatur beginnt erst nach Ihrer Freigabe.",
        "benefits": "Klare Diagnose vor der Reparatur\nKostentransparenz\nFreigabe durch Sie vor Arbeitsbeginn",
        "items": ["Allgemeine Kfz-Reparaturen", "Motorreparaturen", "Getriebereparaturen", "Fahrwerk und Lenkung",
                  "Austausch von Verschleißteilen"],
        "faqs": [("Erhalte ich vorab einen Kostenvoranschlag?",
                  "Ja, vor größeren Reparaturen besprechen wir den Umfang und die voraussichtlichen Kosten mit Ihnen.")],
        "booking": ["Reparatur"],
    },
    {
        "name": "Bremsen und Fahrwerk", "slug": "bremsen-fahrwerk", "icon": "shield",
        "short": "Prüfung und Wechsel von Bremsbelägen, Bremsscheiben und Stoßdämpfern.",
        "description": "Bremsen und Fahrwerk sind entscheidend für Ihre Sicherheit. Wir prüfen den Zustand und "
                       "tauschen verschlissene Teile fachgerecht aus.",
        "scope": "Sichtprüfung, Messung von Belag- und Scheibenstärke, Prüfung der Bremsflüssigkeit sowie "
                 "Kontrolle von Stoßdämpfern und Fahrwerkskomponenten.",
        "benefits": "Mehr Sicherheit im Straßenverkehr\nPrüfung vor dem Austausch\nTransparente Beratung",
        "items": ["Bremsenprüfung", "Bremsbelagwechsel", "Bremsscheibenwechsel", "Fahrwerksprüfung",
                  "Stoßdämpferwechsel"],
        "faqs": [("Woran erkenne ich verschlissene Bremsen?",
                  "Typische Anzeichen sind Quietsch- oder Schleifgeräusche, ein längerer Bremsweg, Vibrationen "
                  "oder eine Warnleuchte. Lassen Sie die Bremsen dann zeitnah prüfen.")],
        "booking": ["Bremsenservice"],
    },
    {
        "name": "Reifen und Räder", "slug": "reifen-raeder", "icon": "car",
        "short": "Reifenwechsel, Montage, Auswuchten und Einlagerung.",
        "description": "Vom saisonalen Radwechsel bis zur Montage neuer Reifen – sorgfältig und mit Prüfung des "
                       "Reifenzustands.",
        "scope": "Wechsel und Montage, Auswuchten, Prüfung von Profiltiefe, Alter und Luftdruck sowie auf Wunsch "
                 "die Einlagerung Ihrer Räder.",
        "benefits": "Prüfung von Profil und Reifenalter\nAuswuchten für ruhigen Lauf\nOptionale Einlagerung",
        "items": ["Reifenwechsel", "Reifenmontage", "Auswuchten", "Reifenprüfung", "Reifeneinlagerung"],
        "faqs": [("Wann sollte ich auf Winterreifen wechseln?",
                  "Als Faustregel gilt „von O bis O“ (Oktober bis Ostern). Entscheidend sind die tatsächlichen "
                  "Witterungsverhältnisse.")],
        "booking": ["Reifenwechsel"],
    },
    {
        "name": "Diagnose und Elektronik", "slug": "diagnose-elektronik", "icon": "bolt",
        "short": "Fahrzeugdiagnose, Fehlerspeicher auslesen und Behebung elektronischer Fehler.",
        "description": "Moderne Fahrzeuge sind komplex vernetzt. Mit geeigneter Diagnosetechnik lesen wir den "
                       "Fehlerspeicher aus und grenzen Ursachen gezielt ein.",
        "scope": "Auslesen des Fehlerspeichers, Prüfung elektronischer Komponenten und Eingrenzung der Ursache. "
                 "Anschließend beraten wir Sie zur Behebung.",
        "benefits": "Gezielte Fehlersuche\nVerständliche Erklärung des Befunds\nKeine unnötigen Teiletausche",
        "items": ["Fahrzeugdiagnose", "Fehlerspeicher auslesen", "Elektronikprüfung",
                  "Behebung elektronischer Fehler"],
        "faqs": [("Eine Warnleuchte ist an – kann ich weiterfahren?",
                  "Das hängt von der Leuchte ab. Bei roten Warnleuchten sollten Sie nicht weiterfahren. Rufen Sie uns "
                  "im Zweifel an.")],
        "booking": ["Fahrzeugdiagnose"],
    },
    {
        "name": "Klimaanlage", "slug": "klimaanlage", "icon": "leaf",
        "short": "Wartung, Prüfung und Service Ihrer Klimaanlage.",
        "description": "Eine gewartete Klimaanlage kühlt zuverlässig und sorgt für gute Luft im Innenraum.",
        "scope": "Funktionsprüfung, Kontrolle auf Dichtheit und – je nach Bedarf – Wartung und Befüllung.",
        "benefits": "Zuverlässige Kühlleistung\nBessere Luftqualität\nFrüherkennung von Undichtigkeiten",
        "items": ["Klimaanlagenwartung", "Klimaanlagenprüfung", "Klimaservice"],
        "faqs": [("Wie oft sollte die Klimaanlage gewartet werden?",
                  "Viele Hersteller empfehlen eine regelmäßige Prüfung. Wir beraten Sie gern zu Ihrem Fahrzeug.")],
        "booking": ["Klimaservice"],
    },
    {
        "name": "Fahrzeugprüfung", "slug": "fahrzeugpruefung", "icon": "check",
        "short": "Vorbereitung auf Hauptuntersuchung und Abgasuntersuchung sowie allgemeine Fahrzeugchecks.",
        "description": "Wir bereiten Ihr Fahrzeug auf die Hauptuntersuchung und Abgasuntersuchung vor und prüfen "
                       "es vorab auf typische Mängel.",
        "scope": "Vorab-Check relevanter Prüfpunkte wie Beleuchtung, Bremsen, Reifen und Abgasanlage. "
                 "Gefundene Mängel beheben wir nach Rücksprache.",
        "benefits": "Bessere Vorbereitung auf die Prüfung\nMängel vorab erkennen\nBehebung nach Rücksprache",
        "items": ["Vorbereitung auf die Hauptuntersuchung", "Vorbereitung auf die Abgasuntersuchung",
                  "Allgemeine Fahrzeugchecks"],
        "faqs": [("Führen Sie die Hauptuntersuchung selbst durch?",
                  "[Platzhalter: Bitte angeben, ob eine Prüforganisation im Haus prüft oder nur die Vorbereitung "
                  "angeboten wird.]")],
        "booking": [],
    },
]

SALES_TYPES = [("Probefahrt", 1), ("Fahrzeugbesichtigung", 1), ("Beratungsgespräch", 1), ("Allgemeiner Termin", 1)]


class Command(BaseCommand):
    help = "Legt Grundstruktur, Rollen sowie vorbereitete (deaktivierte) Werkstattleistungen an."

    @transaction.atomic
    def handle(self, *args, **options):
        SiteSettings.load()
        ensure_roles()

        created = 0
        type_order = 0
        for order, svc in enumerate(SERVICES):
            cat, was_created = ServiceCategory.objects.get_or_create(
                slug=svc["slug"],
                defaults={"name": svc["name"], "icon": svc["icon"], "short_description": svc["short"],
                          "description": svc["description"], "scope": svc["scope"], "benefits": svc["benefits"],
                          "order": order, "is_active": False})
            if was_created:
                created += 1
                for i, item in enumerate(svc["items"]):
                    ServiceItem.objects.create(category=cat, name=item, order=i, is_active=False)
                for i, (q, a) in enumerate(svc["faqs"]):
                    ServiceFAQ.objects.create(category=cat, question=q, answer=a, order=i,
                                              is_active="[Platzhalter" not in a)
            for name in svc["booking"]:
                type_order += 1
                AppointmentType.objects.get_or_create(
                    department=Department.WORKSHOP, name=name,
                    defaults={"service_category": cat, "order": type_order})

        AppointmentType.objects.get_or_create(department=Department.WORKSHOP, name="Sonstiger Werkstatttermin",
                                              defaults={"order": 99})
        for i, (name, slots) in enumerate(SALES_TYPES):
            AppointmentType.objects.get_or_create(department=Department.SALES, name=name,
                                                  defaults={"order": i, "slots": slots})

        self.stdout.write(self.style.SUCCESS(
            f"Grundstruktur bereit. {created} Werkstattkategorien neu angelegt (alle deaktiviert – bitte im "
            f"Verwaltungsbereich prüfen und freigeben)."))
