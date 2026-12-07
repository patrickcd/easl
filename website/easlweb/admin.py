from auditlog.mixins import AuditlogHistoryAdminMixin
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm

from .models import (
    Borough,
    CaseNote,
    CaseNoteAttachment,
    Client,
    Contract,
    Project,
    Target,
    TaskRecord,
    User,
)

# Site

admin.site.site_header = "EASL Case Management"
admin.site.site_title = "EASL Admin"
admin.site.index_title = "Organization Dashboard"

# --- Inlines ---


class TargetInline(admin.TabularInline):
    model = Target
    extra = 0


class CaseNoteInline(admin.TabularInline):
    model = CaseNote.clients.through
    extra = 0
    verbose_name = "Case Note"
    verbose_name_plural = "Case Notes"


class TaskRecordInline(admin.TabularInline):
    model = TaskRecord.clients.through
    extra = 0
    verbose_name = "Task Record"
    verbose_name_plural = "Task Records"


class AttachmentInline(admin.TabularInline):
    model = CaseNoteAttachment
    extra = 0
    fields = ("original_filename", "description", "size_bytes", "uploaded_at")
    readonly_fields = ("size_bytes", "uploaded_at")


# --- Custom User Forms ---


class EASLUserChangeForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = User

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["is_staff"].label = "Administrator"


class EASLUserCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email_address", "is_staff")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["is_staff"].label = "Administrator"


# --- Custom User Admin ---


class UserAdmin(BaseUserAdmin):
    form = EASLUserChangeForm
    add_form = EASLUserCreationForm
    list_display = (
        "username",
        "email_address",
        "first_name",
        "last_name",
        "user_type",
        "administrator",
    )
    list_filter = ("user_type", "is_staff", "is_superuser")
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name", "email_address")}),
        (
            "Permissions",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
        (
            "EASL Professional Info",
            {
                "fields": (
                    "user_type",
                    "profession",
                    "hours_per_week",
                    "assigned_projects",
                )
            },
        ),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "username",
                    "email_address",
                    "password1",
                    "password2",
                    "is_staff",
                    "user_type",
                    "profession",
                    "hours_per_week",
                ),
            },
        ),
    )

    def administrator(self, obj):
        return obj.is_staff

    administrator.short_description = "Administrator"
    administrator.boolean = True
    administrator.admin_order_field = "is_staff"


# --- Main Admins ---


@admin.register(Borough)
class BoroughAdmin(admin.ModelAdmin):
    list_display = ("name", "ordering_value")
    search_fields = ("name",)


@admin.register(Contract)
class ContractAdmin(admin.ModelAdmin):
    list_display = ("name", "is_gla_contract")


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("name", "contract", "lead_practitioner")
    list_filter = ("contract", "lead_practitioner")
    search_fields = ("name",)
    inlines = (TargetInline,)


@admin.register(Target)
class TargetAdmin(admin.ModelAdmin):
    list_display = ("name", "project", "target_value", "start_date", "end_date")
    list_filter = ("project",)


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ("display_name", "alias", "borough", "identity_status")
    list_filter = ("borough", "identity_status")
    search_fields = ("sqid__exact", "first_name", "last_name", "alias", "chain_id")
    inlines = (CaseNoteInline, TaskRecordInline)


@admin.register(TaskRecord)
class TaskRecordAdmin(AuditlogHistoryAdminMixin, admin.ModelAdmin):
    show_auditlog_history_link = True
    list_display = (
        "date",
        "client_list",
        "project",
        "task_type",
        "staff",
    )
    list_filter = ("task_type", "interaction_type", "project", "staff", "date")
    search_fields = (
        "sqid__exact",
        "details",
    )
    date_hierarchy = "date"
    filter_horizontal = ("clients",)

    def client_list(self, obj):
        return ", ".join(c.display_name for c in obj.clients.all()) or "—"

    client_list.short_description = "Clients"


@admin.register(CaseNote)
class CaseNoteAdmin(AuditlogHistoryAdminMixin, admin.ModelAdmin):
    show_auditlog_history_link = True
    list_display = ("timestamp", "client_list", "project", "author", "category")
    list_filter = ("category", "timestamp", "project")
    search_fields = (
        "sqid__exact",
        "content",
    )
    filter_horizontal = ("clients",)
    inlines = (AttachmentInline,)

    def client_list(self, obj):
        return ", ".join(c.display_name for c in obj.clients.all()) or "—"

    client_list.short_description = "Clients"


@admin.register(CaseNoteAttachment)
class CaseNoteAttachmentAdmin(AuditlogHistoryAdminMixin, admin.ModelAdmin):
    show_auditlog_history_link = True
    list_display = (
        "original_filename",
        "case_note",
        "uploaded_by",
        "uploaded_at",
        "size_kb",
    )
    list_filter = ("uploaded_at", "mime_type", "storage_backend")
    search_fields = ("original_filename", "description", "case_note__content")
    readonly_fields = ("mime_type", "size_bytes", "uploaded_at")
    date_hierarchy = "uploaded_at"

    def size_kb(self, obj):
        if obj.size_bytes:
            return f"{obj.size_bytes / 1024:.1f} KB"
        return "—"

    size_kb.short_description = "Size"


# Register User with our custom admin
admin.site.register(User, UserAdmin)
