"""Rollen- und Rechteverwaltung.

Drei vordefinierte Rollen (Django-Gruppen). Berechtigungen werden bei jeder Migration abgeglichen.
"""
from django.db.utils import OperationalError, ProgrammingError

ROLE_ADMIN = "Administrator"
ROLE_SALES = "Verkauf"
ROLE_WORKSHOP = "Werkstatt"
ROLES = [ROLE_ADMIN, ROLE_SALES, ROLE_WORKSHOP]

ROLE_DESCRIPTIONS = {
    ROLE_ADMIN: "Vollzugriff inkl. Einstellungen, Rechtstexten und Benutzerverwaltung",
    ROLE_SALES: "Fahrzeuge, Fahrzeuganfragen und Verkaufstermine",
    ROLE_WORKSHOP: "Werkstattleistungen, Werkstattanfragen und Werkstatttermine",
}

CRUD = ("view", "add", "change", "delete")


def _perms(app, model, actions=CRUD):
    return [f"{app}.{a}_{model}" for a in actions]


ROLE_PERMISSIONS = {
    ROLE_SALES: [
        *_perms("vehicles", "vehicle"), *_perms("vehicles", "vehicleimage"), "vehicles.import_vehicles",
        "inquiries.view_inquiry", "inquiries.change_inquiry", "inquiries.manage_sales_inquiries",
        "bookings.view_appointment", "bookings.change_appointment", "bookings.manage_sales_appointments",
        *_perms("core", "closedday"),
    ],
    ROLE_WORKSHOP: [
        *_perms("workshop", "servicecategory"), *_perms("workshop", "serviceitem"), *_perms("workshop", "servicefaq"),
        *_perms("bookings", "appointmenttype"),
        "inquiries.view_inquiry", "inquiries.change_inquiry", "inquiries.manage_workshop_inquiries",
        "bookings.view_appointment", "bookings.change_appointment", "bookings.manage_workshop_appointments",
        *_perms("core", "closedday"),
        "vehicles.view_vehicle",
    ],
}


def admin_permissions():
    perms = set(ROLE_PERMISSIONS[ROLE_SALES]) | set(ROLE_PERMISSIONS[ROLE_WORKSHOP])
    perms |= {
        *_perms("core", "sitesettings", ("view", "change")), *_perms("core", "openinghours"),
        *_perms("core", "highlight"), *_perms("core", "teammember"),
        "inquiries.delete_inquiry", "bookings.delete_appointment",
        *_perms("auth", "user"),
    }
    return sorted(perms)


def ensure_roles():
    from django.contrib.auth.models import Group, Permission

    try:
        mapping = {ROLE_ADMIN: admin_permissions(), **ROLE_PERMISSIONS}
        for role, codes in mapping.items():
            group, _ = Group.objects.get_or_create(name=role)
            perms = []
            for code in codes:
                app_label, codename = code.split(".")
                p = Permission.objects.filter(content_type__app_label=app_label, codename=codename).first()
                if p:
                    perms.append(p)
            group.permissions.set(perms)
    except (OperationalError, ProgrammingError):
        # Tabellen existieren noch nicht (z. B. während der ersten Migration)
        pass


def user_role(user) -> str:
    if user.is_superuser:
        return ROLE_ADMIN
    names = set(user.groups.values_list("name", flat=True))
    for role in ROLES:
        if role in names:
            return role
    return ""


def allowed_departments(user, area: str) -> list[str]:
    """Welche Bereiche (sales/workshop) darf der Benutzer bei Terminen bzw. Anfragen sehen?"""
    model = {"appointments": "bookings", "inquiries": "inquiries"}[area]
    depts = []
    if user.has_perm(f"{model}.manage_sales_{area}"):
        depts.append("sales")
    if user.has_perm(f"{model}.manage_workshop_{area}"):
        depts.append("workshop")
    return depts
