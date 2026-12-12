from django.contrib import admin

from .models import AuditLog, Publication, PublicationDocument


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("action", "entity", "object_id", "user", "created_at")
    list_filter = ("action", "entity", "created_at")
    search_fields = ("description", "object_id", "user__username")
    readonly_fields = ("user", "action", "entity", "object_id", "description", "ip_address", "metadata", "created_at")


@admin.register(Publication)
class PublicationAdmin(admin.ModelAdmin):
    list_display = ("title", "fiscal_year", "status", "record_count", "published_at")
    list_filter = ("status", "fiscal_year")
    search_fields = ("title", "description")
    readonly_fields = ("record_count", "total_amount", "dataset_sha256", "created_at", "updated_at")


@admin.register(PublicationDocument)
class PublicationDocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "publication", "document_type", "is_public", "uploaded_by", "created_at")
    list_filter = ("document_type", "is_public")
    search_fields = ("title", "publication__title")
    readonly_fields = ("uploaded_by", "created_at")

    def save_model(self, request, obj, form, change):
        if not change:
            obj.uploaded_by = request.user
        super().save_model(request, obj, form, change)
