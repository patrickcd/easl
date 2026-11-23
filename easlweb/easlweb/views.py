import mimetypes
from pathlib import Path

from django import forms
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import models
from django.http import FileResponse, HttpResponse
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.html import escape
from django.views.generic import CreateView, ListView, TemplateView

from easlweb.models import CaseNote, CaseNoteAttachment, Client, Target, TaskRecord


class HomeView(LoginRequiredMixin, TemplateView):
    template_name = "easlweb/home.html"


# --- Task Records ---


class TaskRecordListView(LoginRequiredMixin, ListView):
    model = TaskRecord
    template_name = "easlweb/taskrecord_list.html"
    context_object_name = "tasks"
    paginate_by = 25
    ordering = ["-date"]

    def get_queryset(self):
        return (
            TaskRecord.objects.filter(staff=self.request.user)
            .select_related("project")
            .prefetch_related("clients")
            .order_by("-date")
        )


class TaskRecordForm(forms.ModelForm):
    class Meta:
        model = TaskRecord
        fields = [
            "project",
            "target",
            "date",
            "task_type",
            "interaction_type",
            "details",
            "sessions_taken",
            "duration_mins",
            "is_chargeable",
            "is_cancelled",
        ]
        widgets = {
            "details": forms.Textarea(attrs={"rows": 4, "class": "uk-textarea"}),
            "date": forms.DateTimeInput(attrs={"type": "datetime-local", "class": "uk-input"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["target"].required = False
        self.fields["details"].required = False
        self.fields["duration_mins"].required = False

        # Apply UIKit classes to all visible widgets
        for name, field in self.fields.items():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault("class", "uk-checkbox")
            elif isinstance(field.widget, (forms.Select, forms.SelectMultiple)):
                field.widget.attrs.setdefault("class", "uk-select")
            elif isinstance(field.widget, forms.Textarea):
                field.widget.attrs.setdefault("class", "uk-textarea")
            else:
                field.widget.attrs.setdefault("class", "uk-input")

        project_id = None
        if self.data.get("project"):
            project_id = self.data.get("project")
        elif self.instance and self.instance.project_id:
            project_id = self.instance.project_id

        if project_id:
            self.fields["target"].queryset = Target.objects.filter(
                project_id=project_id
            )
            self.fields["target"].widget.attrs.pop("disabled", None)
            self.fields["target"].empty_label = "---------"
        else:
            self.fields["target"].queryset = Target.objects.none()
            self.fields["target"].widget.attrs["disabled"] = True
            self.fields["target"].empty_label = "Select Project First"

        self.fields["project"].widget.attrs.update(
            {
                "class": "uk-select",
                "hx-get": reverse("target-options"),
                "hx-target": "#id_target",
                "hx-trigger": "change",
                "hx-swap": "outerHTML",
            }
        )


class TaskRecordCreateView(LoginRequiredMixin, CreateView):
    model = TaskRecord
    form_class = TaskRecordForm
    template_name = "easlweb/taskrecord_form.html"
    success_url = reverse_lazy("home")

    def get_initial(self):
        initial = super().get_initial()
        initial["date"] = timezone.now().strftime("%Y-%m-%dT%H:%M")
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        form = context.get("form")
        if form:
            client_ids_str = form.data.get("client_ids", "")
            if client_ids_str:
                ids = [int(x) for x in client_ids_str.split(",") if x.strip()]
                context["selected_clients"] = Client.objects.filter(id__in=ids)
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        client_ids_str = self.request.POST.get("client_ids", "")
        client_ids = [int(x) for x in client_ids_str.split(",") if x.strip()]
        self.object.clients.set(client_ids)

        sessions = form.cleaned_data.get("sessions_taken")
        if sessions and not form.cleaned_data.get("duration_mins"):
            self.object.duration_mins = TaskRecord.SESSION_MINUTES.get(sessions, 0)
            self.object.save()
        return response


# --- Case Notes ---


class CaseNoteForm(forms.ModelForm):
    class Meta:
        model = CaseNote
        fields = [
            "project",
            "task_record",
            "category",
            "risk_level",
            "content",
        ]
        widgets = {
            "content": forms.Textarea(attrs={"rows": 8, "class": "uk-textarea"}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)
        self.fields["project"].required = False
        self.fields["task_record"].required = False
        self.fields["content"].required = True

        # Apply UIKit classes to all visible widgets
        for name, field in self.fields.items():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault("class", "uk-checkbox")
            elif isinstance(field.widget, (forms.Select, forms.SelectMultiple)):
                field.widget.attrs.setdefault("class", "uk-select")
            elif isinstance(field.widget, forms.Textarea):
                field.widget.attrs.setdefault("class", "uk-textarea")
            else:
                field.widget.attrs.setdefault("class", "uk-input")

        # Limit task_record to the user's own recent tasks
        if user:
            self.fields["task_record"].queryset = (
                TaskRecord.objects.filter(staff=user)
                .order_by("-date")
                .select_related("project")
            )
        else:
            self.fields["task_record"].queryset = TaskRecord.objects.none()


class CaseNoteListView(LoginRequiredMixin, ListView):
    model = CaseNote
    template_name = "easlweb/casenote_list.html"
    context_object_name = "notes"
    paginate_by = 25
    ordering = ["-timestamp"]

    def get_queryset(self):
        return (
            CaseNote.objects.filter(author=self.request.user)
            .select_related("project", "task_record__project")
            .prefetch_related("clients", "attachments")
            .order_by("-timestamp")
        )


class CaseNoteCreateView(LoginRequiredMixin, CreateView):
    model = CaseNote
    form_class = CaseNoteForm
    template_name = "easlweb/casenote_form.html"
    success_url = reverse_lazy("note-list")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        form = context.get("form")
        if form:
            client_ids_str = form.data.get("client_ids", "")
            if client_ids_str:
                ids = [int(x) for x in client_ids_str.split(",") if x.strip()]
                context["selected_clients"] = Client.objects.filter(id__in=ids)
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        client_ids_str = self.request.POST.get("client_ids", "")
        client_ids = [int(x) for x in client_ids_str.split(",") if x.strip()]
        self.object.clients.set(client_ids)

        # Handle file attachments
        for uploaded in self.request.FILES.getlist("attachments"):
            CaseNoteAttachment.objects.create(
                case_note=self.object,
                file=uploaded,
                original_filename=uploaded.name,
                mime_type=uploaded.content_type or mimetypes.guess_type(uploaded.name)[0] or "",
                size_bytes=uploaded.size,
                uploaded_by=self.request.user,
            )
        return response


# --- HTMX helpers ---


@login_required
def target_options(request):
    project_id = request.GET.get("project")
    if not project_id:
        return HttpResponse(
            '<select name="target" id="id_target" class="uk-select" disabled>'
            '<option value="">Select Project First</option>'
            "</select>"
        )
    options = '<option value="">---------</option>'
    for t in Target.objects.filter(project_id=project_id).order_by("name"):
        options += f'<option value="{t.pk}">{escape(t.name)}</option>'
    return HttpResponse(f'<select name="target" id="id_target" class="uk-select">{options}</select>')


@login_required
def client_search(request):
    q = request.GET.get("client_search", "").strip()
    if len(q) < 2:
        return HttpResponse("<p><em>Type at least 2 characters…</em></p>")

    clients = Client.objects.filter(
        models.Q(first_name__icontains=q)
        | models.Q(last_name__icontains=q)
        | models.Q(alias__icontains=q)
        | models.Q(chain_id__icontains=q)
    )[:10]

    if not clients:
        return HttpResponse("<p><em>No clients found.</em></p>")

    html = '<ul class="client-results">'
    for c in clients:
        name = escape(c.display_name)
        html += (
            f'<li><button type="button" class="uk-button uk-button-default uk-width-1-1 uk-text-left" data-id="{c.pk}" '
            f'data-name="{name}" onclick="selectClient(this)">{name}</button></li>'
        )
    html += "</ul>"
    return HttpResponse(html)


@login_required
def attachment_download(request, pk):
    """Serve an attached file, enforcing basic access control."""
    attachment = CaseNoteAttachment.objects.select_related("case_note__author").get(pk=pk)
    note = attachment.case_note
    # Restrict to note author, superuser, or staff
    if request.user != note.author and not request.user.is_staff:
        raise PermissionDenied("You do not have permission to download this file.")
    response = FileResponse(
        attachment.file.open("rb"),
        as_attachment=True,
        filename=attachment.original_filename,
    )
    # Content-Type is guessed by FileResponse from filename, but we can override
    if attachment.mime_type:
        response["Content-Type"] = attachment.mime_type
    return response


# --- SPA catch-all ---

SPA_INDEX = Path(__file__).resolve().parent.parent.parent / "easlui" / "dist" / "index.html"


@login_required
def serve_spa(request, path=""):
    """Serve the Vue SPA index.html for all /field/ routes.

    Vue Router handles client-side routing; we just return the same HTML.
    """
    return HttpResponse(SPA_INDEX.read_text(), content_type="text/html")
