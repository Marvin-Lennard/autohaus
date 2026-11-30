"""Fahrzeugsuche: Filter, Freitextsuche und Sortierung – alles serverseitig auf der Datenbank."""
from datetime import date

from django import forms
from django.db.models import Q

from .models import USED_CONDITIONS, BodyType, Condition, Fuel, Transmission, Vehicle

SORT_CHOICES = [
    ("neu", "Neueste Angebote"),
    ("preis_auf", "Preis aufsteigend"),
    ("preis_ab", "Preis absteigend"),
    ("km_auf", "Kilometerstand aufsteigend"),
]
SORT_ORDER = {
    "neu": ["-published_at", "-id"],
    "preis_auf": ["price", "id"],
    "preis_ab": ["-price", "id"],
    "km_auf": ["mileage_km", "id"],
}
CONDITION_FILTER = [("", "Alle"), ("neu", "Neuwagen"), ("gebraucht", "Gebrauchtwagen")]


def _blank(choices):
    return [("", "Alle")] + list(choices)


class VehicleSearchForm(forms.Form):
    q = forms.CharField(label="Suchbegriff", required=False, max_length=100,
                        widget=forms.TextInput(attrs={"placeholder": "z. B. Kombi, Navi, Modellname …", "type": "search"}))
    zustand = forms.ChoiceField(label="Neu / Gebraucht", choices=CONDITION_FILTER, required=False)
    marke = forms.ChoiceField(label="Hersteller", required=False)
    modell = forms.CharField(label="Modell", required=False, max_length=80)
    typ = forms.ChoiceField(label="Fahrzeugtyp", choices=_blank(BodyType.choices), required=False)
    preis_von = forms.IntegerField(label="Preis von", required=False, min_value=0)
    preis_bis = forms.IntegerField(label="Preis bis", required=False, min_value=0)
    ez_von = forms.IntegerField(label="Erstzulassung von", required=False, min_value=1950, max_value=2100)
    ez_bis = forms.IntegerField(label="Erstzulassung bis", required=False, min_value=1950, max_value=2100)
    km_von = forms.IntegerField(label="Kilometer von", required=False, min_value=0)
    km_bis = forms.IntegerField(label="Kilometer bis", required=False, min_value=0)
    kraftstoff = forms.ChoiceField(label="Kraftstoff", choices=_blank(Fuel.choices), required=False)
    getriebe = forms.ChoiceField(label="Getriebe", choices=_blank(Transmission.choices), required=False)
    ps_von = forms.IntegerField(label="Leistung von (PS)", required=False, min_value=0)
    ps_bis = forms.IntegerField(label="Leistung bis (PS)", required=False, min_value=0)
    sortierung = forms.ChoiceField(label="Sortierung", choices=SORT_CHOICES, required=False)

    ADVANCED = ["typ", "ez_von", "ez_bis", "km_von", "km_bis", "kraftstoff", "getriebe", "ps_von", "ps_bis"]

    def __init__(self, *args, base_queryset=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.base_queryset = base_queryset if base_queryset is not None else Vehicle.objects.public()
        makes = sorted(set(self.base_queryset.values_list("make", flat=True)), key=str.lower)
        self.fields["marke"].choices = [("", "Alle Hersteller")] + [(m, m) for m in makes]
        year = date.today().year
        for name in ("ez_von", "ez_bis"):
            self.fields[name].widget.attrs.update({"placeholder": "Jahr", "max": year + 1})
        self.fields["preis_von"].widget.attrs["placeholder"] = "€"
        self.fields["preis_bis"].widget.attrs["placeholder"] = "€"
        self.fields["km_von"].widget.attrs["placeholder"] = "km"
        self.fields["km_bis"].widget.attrs["placeholder"] = "km"

    def models_by_make(self) -> dict[str, list[str]]:
        result: dict[str, set] = {}
        for make, model in self.base_queryset.values_list("make", "model").distinct():
            result.setdefault(make, set()).add(model)
        return {k: sorted(v, key=str.lower) for k, v in result.items()}

    @property
    def advanced_active(self) -> bool:
        if not self.is_bound or not self.is_valid():
            return False
        return any(self.cleaned_data.get(f) not in (None, "") for f in self.ADVANCED)

    @property
    def active_count(self) -> int:
        if not self.is_bound or not self.is_valid():
            return 0
        return sum(1 for k, v in self.cleaned_data.items() if k != "sortierung" and v not in (None, ""))

    def filter(self, qs=None):
        qs = self.base_queryset if qs is None else qs
        if not self.is_valid():
            return qs.order_by(*SORT_ORDER["neu"])
        d = self.cleaned_data

        if d.get("q"):
            for word in d["q"].split()[:6]:
                qs = qs.filter(
                    Q(make__icontains=word) | Q(model__icontains=word) | Q(variant__icontains=word)
                    | Q(description__icontains=word) | Q(internal_number__iexact=word)
                    | Q(exterior_color__icontains=word) | Q(features_special__icontains=word)
                    | Q(features_comfort__icontains=word) | Q(features_multimedia__icontains=word)
                    | Q(features_safety__icontains=word) | Q(features_standard__icontains=word)
                )
        if d.get("zustand") == "neu":
            qs = qs.filter(condition=Condition.NEW)
        elif d.get("zustand") == "gebraucht":
            qs = qs.filter(condition__in=USED_CONDITIONS)
        if d.get("marke"):
            qs = qs.filter(make__iexact=d["marke"])
        if d.get("modell"):
            qs = qs.filter(model__iexact=d["modell"])
        if d.get("typ"):
            qs = qs.filter(body_type=d["typ"])
        if d.get("preis_von") is not None:
            qs = qs.filter(price__gte=d["preis_von"])
        if d.get("preis_bis") is not None:
            qs = qs.filter(price__lte=d["preis_bis"])
        if d.get("ez_von") is not None:
            # Neuwagen ohne Erstzulassung gelten als aktuelles Baujahr
            qs = qs.filter(Q(first_registration__year__gte=d["ez_von"])
                           | Q(first_registration__isnull=True, condition=Condition.NEW))
        if d.get("ez_bis") is not None:
            qs = qs.filter(first_registration__year__lte=d["ez_bis"])
        if d.get("km_von") is not None:
            qs = qs.filter(mileage_km__gte=d["km_von"])
        if d.get("km_bis") is not None:
            qs = qs.filter(mileage_km__lte=d["km_bis"])
        if d.get("kraftstoff"):
            qs = qs.filter(fuel=d["kraftstoff"])
        if d.get("getriebe"):
            qs = qs.filter(transmission=d["getriebe"])
        # PS -> kW (1 PS = 0,73549875 kW); Grenzwerte großzügig runden
        if d.get("ps_von") is not None:
            qs = qs.filter(power_kw__gte=int(d["ps_von"] * 0.73549875))
        if d.get("ps_bis") is not None:
            qs = qs.filter(power_kw__lte=int(d["ps_bis"] * 0.73549875 + 0.999))
        return qs.order_by(*SORT_ORDER.get(d.get("sortierung") or "neu", SORT_ORDER["neu"]))
