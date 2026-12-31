from django.contrib import admin

from .models import AcademicYear, AuditLog, PublicEnquiry, SchoolProfile, Term

admin.site.register(AcademicYear)
admin.site.register(Term)
@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Audit trail is evidence: view it, never edit or delete it."""

    list_display = ["created_at", "user", "action", "details"]
    readonly_fields = ["created_at", "user", "action", "details"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
admin.site.register(SchoolProfile)
admin.site.register(PublicEnquiry)
admin.site.site_header = "G.A.W EDU APP administration"
admin.site.site_title = "G.A.W EDU APP"
admin.site.index_title = "School administration"
