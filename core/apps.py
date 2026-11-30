from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "core"
    verbose_name = "Website"

    def ready(self):
        from django.core.cache import cache
        from django.db.models.signals import post_delete, post_save

        from workshop.models import ServiceCategory, ServiceItem

        from .models import OpeningHours

        def clear_opening(**kwargs):
            cache.delete("opening_hours_v1")

        def clear_services(**kwargs):
            cache.delete("nav_services_v1")

        for sig in (post_save, post_delete):
            sig.connect(clear_opening, sender=OpeningHours, dispatch_uid=f"oh-{sig}")
            sig.connect(clear_services, sender=ServiceCategory, dispatch_uid=f"sc-{sig}")
            sig.connect(clear_services, sender=ServiceItem, dispatch_uid=f"si-{sig}")
