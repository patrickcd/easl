from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import (
    Borough,
    CaseNote,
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
    model = CaseNote
    extra = 0
    fields = ("timestamp", "category", "risk_level", "content")
    readonly_fields = ("timestamp",)


class TaskRecordInline(admin.TabularInline):
    model = TaskRecord
    extra = 0
    fields = ("date", "task_type", "interaction_type", "details")


# --- Custom User Admin ---


class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email_address", "first_name", "last_name", "user_type", "is_staff")
    list_filter = ("user_type", "is_staff", "is_superuser")
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name", "email_address")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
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
                    "user_type",
                    "profession",
                    "hours_per_week",
                ),
            },
        ),
    )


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
    inlines = [TargetInline]


@admin.register(Target)
class TargetAdmin(admin.ModelAdmin):
    list_display = ("name", "project", "target_value", "start_date", "end_date")
    list_filter = ("project",)


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ("display_name", "alias", "borough", "identity_status")
    list_filter = ("borough", "identity_status")
    search_fields = ("first_name", "last_name", "alias", "chain_id")
    inlines = [CaseNoteInline, TaskRecordInline]


@admin.register(TaskRecord)
class TaskRecordAdmin(admin.ModelAdmin):
    list_display = ("date", "client", "project", "task_type", "staff", "is_chargeable")
    list_filter = ("task_type", "interaction_type", "project", "staff", "date")
    search_fields = ("details", "client__last_name", "client__alias")
    date_hierarchy = "date"


@admin.register(CaseNote)
class CaseNoteAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "client", "author", "category", "risk_level")
    list_filter = ("category", "risk_level", "timestamp", "client")
    search_fields = ("content", "client__last_name", "client__alias")


# Register User with our custom admin
admin.site.register(User, UserAdmin)
