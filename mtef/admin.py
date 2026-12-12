from django.contrib import admin
from .models import (
    MTEFFramework,
    MacroeconomicAssumption,
    MTEFRevenueProjection,
    MTEFExpenditureCeiling,
    MTEFDocument,
)


class ApprovedFrameworkProtection:
    def is_approved(self, obj):
        if obj is None:
            return False

        if isinstance(obj, MTEFFramework):
            return obj.status == "APPROVED"

        return (
            obj.framework_id is not None
            and obj.framework.status == "APPROVED"
        )

    def has_change_permission(self, request, obj=None):
        if obj is not None and self.is_approved(obj):
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and self.is_approved(obj):
            return False
        return super().has_delete_permission(request, obj)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "framework":
            kwargs["queryset"] = MTEFFramework.objects.exclude(
                status="APPROVED"
            )
        return super().formfield_for_foreignkey(
            db_field, request, **kwargs
        )

    def save_model(self, request, obj, form, change):
        if not isinstance(obj, MTEFFramework):
            if obj.framework.status == "APPROVED":
                from django.core.exceptions import PermissionDenied
                raise PermissionDenied(
                    "Approved MTEF frameworks cannot be modified."
                )
        super().save_model(request, obj, form, change)


@admin.register(MTEFFramework)
class MTEFFrameworkAdmin(
    ApprovedFrameworkProtection,
    admin.ModelAdmin
):
    list_display = (
        "title",
        "start_year",
        "end_year",
        "status",
        "created_by",
        "created_at",
    )
    list_filter = ("status", "start_year")
    search_fields = ("title",)
    readonly_fields = ("created_at", "updated_at")

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(MacroeconomicAssumption)
class MacroeconomicAssumptionAdmin(
    ApprovedFrameworkProtection,
    admin.ModelAdmin
):
    list_display = (
        "framework",
        "fiscal_year",
        "gdp_growth_rate",
        "inflation_rate",
        "exchange_rate",
    )
    list_filter = ("fiscal_year",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(MTEFRevenueProjection)
class MTEFRevenueProjectionAdmin(
    ApprovedFrameworkProtection,
    admin.ModelAdmin
):
    list_display = (
        "framework",
        "fiscal_year",
        "economic_code",
        "revenue_category",
        "projected_amount",
    )
    list_filter = ("fiscal_year", "revenue_category")
    readonly_fields = ("created_at", "updated_at")


@admin.register(MTEFExpenditureCeiling)
class MTEFExpenditureCeilingAdmin(
    ApprovedFrameworkProtection,
    admin.ModelAdmin
):
    list_display = (
        "framework",
        "fiscal_year",
        "mda",
        "expenditure_category",
        "ceiling_amount",
    )
    list_filter = ("fiscal_year", "expenditure_category")
    readonly_fields = ("created_at", "updated_at")


@admin.register(MTEFDocument)
class MTEFDocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "framework", "document_type", "is_public", "uploaded_by", "created_at")
    list_filter = ("document_type", "is_public")
    search_fields = ("title", "framework__title")
    readonly_fields = ("uploaded_by", "created_at")

    def save_model(self, request, obj, form, change):
        if not change:
            obj.uploaded_by = request.user
        super().save_model(request, obj, form, change)

# Official source schedule, mapping and data-quality audit register.
from .official_mtef_models import (
    MTEFOfficialScheduleLine, MTEFOfficialMappingRule, MTEFOfficialReviewFlag,
)

for _official_model in (MTEFOfficialScheduleLine, MTEFOfficialMappingRule, MTEFOfficialReviewFlag):
    try:
        admin.site.register(_official_model)
    except admin.sites.AlreadyRegistered:
        pass
