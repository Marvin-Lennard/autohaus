from django.apps import AppConfig
from django.db.models.signals import post_migrate


class DashboardConfig(AppConfig):
    name = "dashboard"
    verbose_name = "Verwaltung"

    def ready(self):
        from .roles import ensure_roles

        post_migrate.connect(lambda **kw: ensure_roles(), dispatch_uid="dashboard-ensure-roles", weak=False)
