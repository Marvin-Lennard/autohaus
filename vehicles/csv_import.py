"""CSV-Import für Fahrzeugbestände.

- Trennzeichen Semikolon oder Komma (automatisch erkannt), Kodierung UTF-8 (mit/ohne BOM) oder Windows-1252
- Zahlen im deutschen (24.990,50) oder englischen Format (24990.50)
- Ausstattungslisten innerhalb einer Zelle mit „|“ trennen
- Auswahlfelder akzeptieren Schlüssel oder Bezeichnung (z. B. „automatik“ oder „Automatik“)
"""
import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import BodyType, CO2Class, Condition, Drive, Fuel, Status, Transmission, Vehicle, VatType

# CSV-Spalte -> (Modellfeld, Typ, Pflicht)
COLUMNS = [
    ("interne_nummer", "internal_number", "str", False),
    ("zustand", "condition", Condition, True),
    ("status", "status", Status, False),
    ("hersteller", "make", "str", True),
    ("modell", "model", "str", True),
    ("variante", "variant", "str", False),
    ("fahrzeugtyp", "body_type", BodyType, False),
    ("erstzulassung", "first_registration", "month", False),
    ("kilometer", "mileage_km", "int", False),
    ("kraftstoff", "fuel", Fuel, True),
    ("getriebe", "transmission", Transmission, True),
    ("leistung_kw", "power_kw", "int", False),
    ("hubraum", "displacement_ccm", "int", False),
    ("antrieb", "drive", Drive, False),
    ("aussenfarbe", "exterior_color", "str", False),
    ("innenausstattung", "interior", "str", False),
    ("tueren", "doors", "int", False),
    ("sitze", "seats", "int", False),
    ("schadstoffklasse", "emission_class", "str", False),
    ("vorbesitzer", "previous_owners", "int", False),
    ("hu_bis", "hu_until", "month", False),
    ("unfallfrei", "accident_free", "bool", False),
    ("verbrauch_kombiniert", "consumption_combined", "decimal", False),
    ("stromverbrauch_kombiniert", "power_consumption_combined", "decimal", False),
    ("co2_g_km", "co2_emissions", "int", False),
    ("co2_klasse", "co2_class", CO2Class, False),
    ("elektrische_reichweite", "electric_range_km", "int", False),
    ("preis", "price", "decimal", True),
    ("mwst", "vat_type", VatType, False),
    ("preishinweis", "price_note", "str", False),
    ("sonderausstattung", "features_special", "list", False),
    ("serienausstattung", "features_standard", "list", False),
    ("sicherheit", "features_safety", "list", False),
    ("komfort", "features_comfort", "list", False),
    ("multimedia", "features_multimedia", "list", False),
    ("beschreibung", "description", "str", False),
    ("garantie", "warranty", "str", False),
    ("finanzierung", "financing_available", "bool", False),
    ("inzahlungnahme", "trade_in_available", "bool", False),
    ("angebot", "is_featured", "bool", False),
]
HEADER = [c[0] for c in COLUMNS]

EXAMPLE_ROW = {
    "interne_nummer": "BEISPIEL-001", "zustand": "gebraucht", "status": "entwurf", "hersteller": "Hersteller",
    "modell": "Modell", "variante": "Ausstattungslinie", "fahrzeugtyp": "kombi", "erstzulassung": "03/2021",
    "kilometer": "45000", "kraftstoff": "diesel", "getriebe": "automatik", "leistung_kw": "110",
    "hubraum": "1968", "antrieb": "front", "aussenfarbe": "Grau Metallic", "innenausstattung": "Stoff Schwarz",
    "tueren": "5", "sitze": "5", "schadstoffklasse": "Euro 6d", "vorbesitzer": "1", "hu_bis": "03/2027",
    "unfallfrei": "ja", "verbrauch_kombiniert": "", "stromverbrauch_kombiniert": "", "co2_g_km": "",
    "co2_klasse": "", "elektrische_reichweite": "", "preis": "24.990", "mwst": "ausweisbar",
    "preishinweis": "", "sonderausstattung": "Navigationssystem|Sitzheizung", "serienausstattung": "",
    "sicherheit": "Spurhalteassistent", "komfort": "Klimaautomatik", "multimedia": "Apple CarPlay",
    "beschreibung": "Diese Zeile ist nur ein Beispiel und vor dem Import zu löschen.", "garantie": "",
    "finanzierung": "nein", "inzahlungnahme": "ja", "angebot": "nein",
}

TRUE_VALUES = {"1", "ja", "j", "yes", "y", "true", "wahr", "x"}
FALSE_VALUES = {"0", "nein", "n", "no", "false", "falsch"}


@dataclass
class ImportResult:
    created: int = 0
    updated: int = 0
    errors: list = field(default_factory=list)  # (Zeile, Meldung)

    @property
    def ok(self) -> bool:
        return not self.errors


def template_csv() -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=HEADER, delimiter=";")
    writer.writeheader()
    writer.writerow(EXAMPLE_ROW)
    return "﻿" + out.getvalue()


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValidationError("Die Datei konnte nicht gelesen werden (Kodierung).")


def _number(value: str) -> Decimal:
    v = value.strip().replace("€", "").replace(" ", "")
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", v) or ("," in v and "." not in v):
        v = v.replace(".", "").replace(",", ".")
    else:
        v = v.replace(",", "")
    try:
        return Decimal(v)
    except InvalidOperation:
        raise ValueError(f"„{value}“ ist keine gültige Zahl")


def _month(value: str) -> date:
    v = value.strip()
    m = re.fullmatch(r"(\d{1,2})[./-](\d{4})", v)
    if m:
        return date(int(m.group(2)), int(m.group(1)), 1)
    m = re.fullmatch(r"(\d{4})-(\d{1,2})(?:-\d{1,2})?", v)
    if m:
        return date(int(m.group(1)), int(m.group(2)), 1)
    m = re.fullmatch(r"\d{1,2}\.(\d{1,2})\.(\d{4})", v)
    if m:
        return date(int(m.group(2)), int(m.group(1)), 1)
    raise ValueError(f"„{value}“ ist kein gültiges Datum (MM/JJJJ)")


def _choice(choices_cls, value: str) -> str:
    v = value.strip().lower()
    for key, label in choices_cls.choices:
        if v in (str(key).lower(), str(label).lower()):
            return key
    raise ValueError(f"„{value}“ ist kein gültiger Wert (erlaubt: {', '.join(str(k) for k in choices_cls.values)})")


def _convert(kind, value: str):
    if kind == "str":
        return value.strip()
    if kind == "int":
        return int(_number(value))
    if kind == "decimal":
        return _number(value)
    if kind == "month":
        return _month(value)
    if kind == "list":
        return "\n".join(p.strip() for p in value.split("|") if p.strip())
    if kind == "bool":
        v = value.strip().lower()
        if v in TRUE_VALUES:
            return True
        if v in FALSE_VALUES:
            return False
        raise ValueError(f"„{value}“ ist kein Ja/Nein-Wert")
    return _choice(kind, value)


def import_vehicles(raw: bytes, *, update_existing=True, publish=False) -> ImportResult:
    result = ImportResult()
    text = _decode(raw)
    sample = text[:4096]
    delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if not reader.fieldnames:
        result.errors.append((0, "Die Datei enthält keine Kopfzeile."))
        return result
    headers = {h.strip().lower(): h for h in reader.fieldnames if h}
    missing = [c[0] for c in COLUMNS if c[3] and c[0] not in headers]
    if missing:
        result.errors.append((1, f"Fehlende Pflichtspalten: {', '.join(missing)}"))
        return result

    for line_no, row in enumerate(reader, start=2):
        if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
            continue
        values, errors = {}, []
        for col, field_name, kind, required in COLUMNS:
            raw_val = (row.get(headers.get(col, ""), "") or "").strip()
            if not raw_val:
                if required:
                    errors.append(f"{col}: Pflichtfeld fehlt")
                continue
            try:
                values[field_name] = _convert(kind, raw_val)
            except ValueError as exc:
                errors.append(f"{col}: {exc}")
        if errors:
            result.errors.append((line_no, "; ".join(errors)))
            continue
        if "status" not in values:
            values["status"] = Status.PUBLISHED if publish else Status.DRAFT
        if values.get("condition") != Condition.NEW and not values.get("first_registration"):
            result.errors.append((line_no, "erstzulassung: bei Gebrauchtfahrzeugen erforderlich"))
            continue

        try:
            with transaction.atomic():
                vehicle = None
                if update_existing and values.get("internal_number"):
                    vehicle = Vehicle.objects.filter(internal_number=values["internal_number"]).first()
                is_new = vehicle is None
                vehicle = vehicle or Vehicle()
                for k, v in values.items():
                    setattr(vehicle, k, v)
                vehicle.full_clean(exclude=["slug"])
                vehicle.save()
            if is_new:
                result.created += 1
            else:
                result.updated += 1
        except ValidationError as exc:
            msgs = "; ".join(f"{k}: {', '.join(v)}" for k, v in exc.message_dict.items())
            result.errors.append((line_no, msgs))
    return result
