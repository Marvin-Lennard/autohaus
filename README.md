# Autohaus-Website mit Werkstattbereich

Vollständige Website für ein Autohaus mit Fahrzeughandel und eigener Kfz-Werkstatt:
öffentliche Website, Online-Terminbuchung, Kundenanfragen und ein geschützter Verwaltungsbereich.

**Technik:** Python 3.12+ · Django 5.2 LTS · SQLite (lokal) / PostgreSQL (Produktion) · serverseitig
gerenderte Seiten mit eigenem CSS/JS (keine externen Skripte, keine Google-Fonts – DSGVO-freundlich).

## Schnellstart (lokal)

```bash
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py init_autohaus    # Rollen, vorbereitete (deaktivierte) Werkstattleistungen, Terminarten
python manage.py createsuperuser
python manage.py runserver
```

- Website: http://localhost:8000/
- Verwaltung: http://localhost:8000/verwaltung/
- Technischer Notfallzugang (nur Superuser): http://localhost:8000/systemadmin/

Lokal werden E-Mails nicht verschickt, sondern als Dateien in `sent_emails/` abgelegt.

### Optionale Testdaten (nur lokal!)

```bash
python manage.py demo_data --hours --services   # Beispielfahrzeuge, Test-Öffnungszeiten, alle Leistungen aktiv
python manage.py demo_data --remove             # Beispielfahrzeuge wieder löschen
```

Beispielfahrzeuge sind öffentlich deutlich als „Beispiel – kein echtes Angebot“ gekennzeichnet, stehen
nicht in der Sitemap und werden mit `noindex` ausgeliefert. Das Dashboard warnt, solange welche existieren.

## Tests

```bash
python manage.py test tests
```

Abgedeckt sind u. a. Fahrzeuganlage/-bearbeitung/-löschung, Bildupload inkl. Optimierung, Hauptbild,
Reihenfolge, CSV-Import, alle Filter und Sortierungen, Fahrzeug-, Rückruf-, Werkstatt- und Kontaktanfragen,
Spam-Schutz, Rate-Limits, Sichtbarkeit von Werkstattleistungen, Verfügbarkeitslogik, Schutz vor
Doppelbuchungen (auch auf Datenbankebene), Bestätigen/Ablehnen/Verschieben/Stornieren, Rollenrechte,
Login-Sperre, private Kundenbilder, Einstellungen sowie Sitemap/robots/strukturierte Daten.

## Funktionsüberblick

| Bereich | Inhalt |
|---|---|
| Fahrzeuge | Fahrzeugbörse mit Filtern (Hersteller, Modell, Typ, Preis, EZ, km, Kraftstoff, Getriebe, PS, Neu/Gebraucht), Freitext, Sortierung, Detailseiten mit Galerie/Lightbox, Pflichtangaben (MwSt., Verbrauch, CO₂, CO₂-Klasse) |
| Werkstatt | Übersicht, SEO-Detailseiten je Leistung mit FAQ; jede Einzelleistung einzeln aktivierbar |
| Termine | Gemeinsames Buchungssystem für Verkauf und Werkstatt; freie Zeiten aus Öffnungszeiten, Schließtagen und Kapazität; Werkstatttermine sind zunächst Anfragen |
| Anfragen | Kontaktformular, Fahrzeuganfrage, Rückrufbitte, Werkstattanfrage – automatisch dem Fahrzeug bzw. der Leistung zugeordnet |
| WhatsApp | Schwebender Button, vorausgefüllte Nachrichten (Fahrzeug/Leistung), Hinweisdialog vor Weiterleitung |
| Verwaltung | Kennzahlen, Fahrzeuge inkl. Bilder & CSV-Import, Leistungen, Termine, Anfragen, Einstellungen, Öffnungszeiten, Schließtage, Vorteile, Team, Benutzer & Rollen |
| SEO | Individuelle Titel/Beschreibungen, sprechende URLs, JSON-LD (AutoDealer, AutoRepair, Car, Service, FAQ, Breadcrumbs), `sitemap.xml`, `robots.txt`, lokale Keywords über den hinterlegten Ort |
| Datenschutz | Nur notwendige Cookies; Google Maps erst nach Einwilligung; selbst gehostete Schriften; Kundenbilder nicht öffentlich; Löschbefehl für Altdaten |

### Rollen

- **Administrator** – alles, inkl. Einstellungen, Rechtstexte, Öffnungszeiten, Benutzer
- **Verkauf** – Fahrzeuge, CSV-Import, Verkaufsanfragen und -termine, Schließtage
- **Werkstatt** – Werkstattleistungen, Terminarten, Werkstattanfragen und -termine, Schließtage

### Doppelbuchungsschutz

Jedes belegte Zeitfenster wird als `SlotReservation` mit eindeutigem Schlüssel
(Bereich, Datum, Uhrzeit, Platz) gespeichert. Selbst zeitgleiche Anfragen können ein Zeitfenster daher nicht
über die eingestellte Kapazität hinaus belegen. Stornierte und abgelehnte Termine geben ihr Zeitfenster frei.

### CSV-Import

Vorlage unter *Verwaltung → CSV-Import → CSV-Vorlage herunterladen*. Semikolon oder Komma, UTF-8 oder
Windows-1252, deutsche Zahlenformate. Fahrzeuge mit gleicher `interne_nummer` werden aktualisiert.
Bilder werden anschließend je Fahrzeug hochgeladen.

## Produktion

1. `.env.example` nach `.env` kopieren und ausfüllen (insbesondere `DJANGO_SECRET_KEY`, `SITE_URL`,
   `DATABASE_URL`, SMTP-Zugang).
2. ```bash
   pip install -r requirements.txt
   python manage.py migrate
   python manage.py init_autohaus
   python manage.py collectstatic --noinput
   python manage.py check --deploy
   gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 3
   ```
3. Davor einen Webserver (z. B. nginx oder Caddy) mit HTTPS betreiben, der `/media/` direkt ausliefert
   und an Gunicorn weiterleitet (`X-Forwarded-Proto` setzen). `private_media/` darf **nicht** öffentlich
   ausgeliefert werden.
4. Täglicher Cronjob: `python manage.py purge_old_data` (DSGVO-Aufbewahrungsfrist, Standard 24 Monate).
5. Regelmäßige Datensicherung von Datenbank, `media/` und `private_media/`.

## Vor dem Livegang – Checkliste

Das Dashboard zeigt offene Punkte als Hinweise an. Insbesondere:

- [ ] Unternehmensname, Logo, Adresse, Telefon, E-Mail, WhatsApp-Nummer (Verwaltung → Einstellungen)
- [ ] **Impressum und Datenschutzerklärung durch rechtlich geprüfte Texte ersetzen** (derzeit Platzhalter)
- [ ] Rechtlichen Hinweis bei Fahrzeugangeboten prüfen lassen (Pkw-EnVKV, Preisangaben)
- [ ] Echte Öffnungszeiten und Schließtage eintragen (bestimmen die buchbaren Termine)
- [ ] Werkstattleistungen prüfen, Texte anpassen, tatsächlich angebotene Einzelleistungen aktivieren
- [ ] Hero-, Werkstatt- und Über-uns-Bilder hochladen (eigene oder lizenzierte Bilder)
- [ ] Unternehmensbeschreibung, Vorteile, ggf. Team (nur mit Einwilligung der Personen)
- [ ] Beispieldaten entfernen: `python manage.py demo_data --remove`
- [ ] E-Mail-Versand testen (Kontaktformular und Terminbuchung einmal selbst durchspielen)
- [ ] Benutzerkonten für Mitarbeitende mit passender Rolle anlegen
