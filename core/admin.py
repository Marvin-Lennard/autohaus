from django.contrib import admin

from bookings.models import Appointment, AppointmentType
from inquiries.models import Inquiry
from vehicles.models import Vehicle, VehicleImage
from workshop.models import ServiceCategory, ServiceFAQ, ServiceItem

from .models import ClosedDay, Highlight, OpeningHours, SiteSettings, TeamMember

# Die tägliche Pflege erfolgt im Verwaltungsbereich (/verwaltung/). Die Systemadministration
# (/systemadmin/) ist ein technischer Notfallzugang für Superuser.

admin.site.register([SiteSettings, OpeningHours, ClosedDay, Highlight, TeamMember, AppointmentType,
                     ServiceItem, ServiceFAQ])


class VehicleImageInline(admin.TabularInline):
    model = VehicleImage
    extra = 0


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ["__str__", "variant", "status", "condition", "price", "is_demo"]
    list_filter = ["status", "condition", "is_demo"]
    search_fields = ["make", "model", "variant", "internal_number"]
    inlines = [VehicleImageInline]


@admin.register(ServiceCategory)
class ServiceCategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "is_active", "order"]


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ["reference", "department", "date", "time", "status", "last_name"]
    list_filter = ["department", "status"]
    readonly_fields = ["reference"]


@admin.register(Inquiry)
class InquiryAdmin(admin.ModelAdmin):
    list_display = ["created_at", "kind", "department", "status", "last_name"]
    list_filter = ["kind", "department", "status"]
