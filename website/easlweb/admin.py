from auditlog.admin import LogEntryAdmin as AuditlogLogEntryAdmin
from auditlog.mixins import AuditlogHistoryAdminMixin
from auditlog.models import LogEntry as AuditLogEntry
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.urls import path, reverse
from django.utils.html import format_html

from .merging import (
    MERGEABLE_FIELDS,
    ClientMergeForm,
    display_value,
    field_label,
    merge_clients,
    merge_summary,
)
from .models import (
    Borough,
    CaseNote,
    CaseNoteAttachment,
    Client,
    Contract,
    Memo,
    Project,
    Target,
    TaskRecord,
    User,
)

# Site

admin.site.site_header = "EASL Case Management"
admin.site.site_title = "EASL Admin"
admin.site.index_title = "Database Home"

# --- Inlines ---


class TargetInline(admin.TabularInline):
    model = Target
    extra = 0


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
# is_staff / is_superuser are derived from user_type in User.save(); the
# admin only exposes the role so there is a single authorisation knob.


class EASLUserChangeForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = User


class EASLUserCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email_address")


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
    )
    list_filter = ("user_type", "is_active")
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name", "email_address")}),
        (
            "Permissions",
            {
                "description": (
                    "is_staff / is_superuser are derived from the EASL role."
                ),
                "fields": ("is_active", "groups", "user_permissions"),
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
    inlines = (TargetInline,)


@admin.register(Target)
class TargetAdmin(admin.ModelAdmin):
    list_display = ("name", "project", "target_value", "start_date", "end_date")
    list_filter = ("project",)


@admin.register(Client)
class ClientAdmin(AuditlogHistoryAdminMixin, admin.ModelAdmin):
    show_auditlog_history_link = True
    # Custom audit history template that badges entries carrying merge
    # context (see auditlog_history_view below).
    auditlog_history_template = "easlweb/admin/client_auditlog.html"
    list_display = ("display_name", "alias", "borough", "identity_status")
    list_filter = ("borough", "identity_status")
    search_fields = ("sqid__exact", "first_name", "last_name", "alias", "chain_id")
    actions = ("merge_selected",)

    # -- Duplicate merging ------------------------------------------------

    @admin.action(description="Merge selected clients")
    def merge_selected(self, request, queryset):
        """Intermediate step: send the selection to the merge view."""
        pks = list(queryset.order_by("pk").values_list("pk", flat=True))
        if len(pks) < 2:
            self.message_user(
                request,
                "Select at least two client records to merge.",
                level=messages.ERROR,
            )
            return None
        merge_url = reverse("admin:easlweb_client_merge")
        return HttpResponseRedirect(f"{merge_url}?ids={','.join(map(str, pks))}")

    def get_urls(self):
        return [
            path(
                "merge/",
                self.admin_site.admin_view(self.merge_view),
                name="easlweb_client_merge",
            ),
            *super().get_urls(),
        ]

    def merge_view(self, request):
        """Intermediate page: review records, pick survivor and field values."""
        if not self.has_change_permission(request):
            raise PermissionDenied
        clients = self._clients_from_ids(request.GET.get("ids", ""))
        if clients is None:
            self.message_user(
                request,
                "Select at least two existing client records to merge.",
                level=messages.ERROR,
            )
            return HttpResponseRedirect(reverse("admin:easlweb_client_changelist"))

        if request.method == "POST":
            form = ClientMergeForm(clients, data=request.POST)
            if form.is_valid():
                return self._apply_merge(request, form, clients)
        else:
            form = ClientMergeForm(clients)

        context = {
            **self.admin_site.each_context(request),
            "title": "Merge duplicate clients",
            "opts": self.model._meta,
            "clients": clients,
            "form": form,
            "comparison": [
                {
                    "label": field_label(field_name),
                    "values": [display_value(c, field_name) for c in clients],
                }
                for field_name in MERGEABLE_FIELDS
            ],
        }
        return render(request, "easlweb/admin/client_merge.html", context)

    def _apply_merge(self, request, form, clients):
        by_pk = {c.pk: c for c in clients}
        primary = by_pk[form.cleaned_data["primary"]]
        duplicates = [c for c in clients if c.pk != primary.pk]
        field_sources = {
            field_name: by_pk[form.cleaned_data[f"field_{field_name}"]]
            for field_name in MERGEABLE_FIELDS
            if f"field_{field_name}" in form.cleaned_data
        }
        merge_clients(
            primary=primary,
            duplicates=duplicates,
            field_sources=field_sources,
            user=request.user,
        )
        # Back to the changelist (not the surviving record's form) — the
        # merge came from there; the message links to the survivor.
        self.message_user(
            request,
            format_html(
                "Merged {} duplicate record(s) into {}. <a href='{}'>View the"
                " surviving record</a>.",
                len(duplicates),
                primary.display_name,
                reverse("admin:easlweb_client_change", args=(primary.pk,)),
            ),
            level=messages.SUCCESS,
        )
        return HttpResponseRedirect(reverse("admin:easlweb_client_changelist"))

    def auditlog_history_view(self, request, object_id, extra_context=None):
        """Audit history page, with merge entries summarised."""
        response = super().auditlog_history_view(request, object_id, extra_context)
        for entry in response.context_data["log_entries"]:
            merge = (entry.additional_data or {}).get("merge")
            if merge:
                entry.merge_summary = merge_summary(merge)
        return response

    @staticmethod
    def _clients_from_ids(raw: str) -> list[Client] | None:
        """Parse and validate a comma-separated pk list; None when invalid."""
        try:
            pks = [int(piece) for piece in raw.split(",") if piece.strip()]
        except ValueError:
            return None
        pks = list(dict.fromkeys(pks))  # dedupe, keep order
        if len(pks) < 2:
            return None
        clients = list(Client.objects.filter(pk__in=pks).order_by("pk"))
        if len(clients) != len(pks):
            return None
        return clients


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
    list_display = ("timestamp", "client_list", "project", "author")
    list_filter = ("timestamp", "project")
    search_fields = (
        "sqid__exact",
        "content",
    )
    # A note has exactly one client now (issue #62); the searchable
    # dropdown keeps the change form usable with a large client table.
    autocomplete_fields = ("client",)
    inlines = (AttachmentInline,)

    def client_list(self, obj):
        return obj.client.display_name if obj.client else "—"

    client_list.short_description = "Client"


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


@admin.register(Memo)
class MemoAdmin(AuditlogHistoryAdminMixin, admin.ModelAdmin):
    show_auditlog_history_link = True
    list_display = ("title", "project", "created_by", "created_at", "updated_at")
    list_filter = ("project", "created_by")
    search_fields = ("sqid__exact", "title", "content")
    date_hierarchy = "created_at"

    def save_model(self, request, obj, form, change):
        """Stamp attribution from the admin user: created_by on add,
        updated_by on every change — mirroring the API behaviour."""
        if not change and obj.created_by_id is None:
            obj.created_by = request.user
        if change:
            obj.save(updated_by=request.user)
        else:
            super().save_model(request, obj, form, change)


# --- Audit log admin -----------------------------------------------------
# Re-register auditlog's LogEntry admin with a Merge column and an event
# filter, so entries created by client merges are identifiable at a glance
# (the merge context itself lives in LogEntry.additional_data, written by
# easlweb.merging.merge_clients).


class MergeEventFilter(admin.SimpleListFilter):
    title = "event"
    parameter_name = "event"

    def lookups(self, request, model_admin):
        return (("merge", "Merge"), ("other", "Other"))

    def queryset(self, request, queryset):
        if self.value() == "merge":
            return queryset.filter(additional_data__merge__isnull=False)
        if self.value() == "other":
            return queryset.exclude(additional_data__merge__isnull=False)
        return queryset


try:
    admin.site.unregister(AuditLogEntry)
except admin.sites.NotRegistered:
    pass


@admin.register(AuditLogEntry)
class LogEntryAdmin(AuditlogLogEntryAdmin):
    list_display = (*AuditlogLogEntryAdmin.list_display, "merge_info")
    list_filter = (*AuditlogLogEntryAdmin.list_filter, MergeEventFilter)

    @admin.display(description="Merge")
    def merge_info(self, obj):
        merge = (obj.additional_data or {}).get("merge")
        if not merge:
            return "—"
        return merge_summary(merge)


# Register User with our custom admin
admin.site.register(User, UserAdmin)
