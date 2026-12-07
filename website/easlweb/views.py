import json
from collections import defaultdict
from datetime import timedelta
from html.parser import HTMLParser
from pathlib import Path
from typing import ClassVar

from cmarkgfm import markdown_to_html
from django import forms
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import models
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.html import escape, escapejs
from django.views.generic import (
    CreateView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
    View,
)

from easlweb.models import (
    CaseNote,
    CaseNoteAttachment,
    Client,
    Contract,
    Project,
    TaskRecord,
)
from easlweb.reports.casenote_report import generate_casenote_document
from easlweb.reports.contract_report import generate_contract_report
from easlweb.services import ActivityService


class HomeView(LoginRequiredMixin, View):
    def get(self, request):
        context = self.get_context_data()
        if request.headers.get("HX-Request"):
            # htmx requests swap only a region, avoiding scroll jumps. The
            # fragment must match the hx-target that triggered the request:
            # the form+results area for Cancel and record-type changes (their
            # type-conditional controls live in the form), results-only for
            # plain searches and the My Activity checkbox.
            area = (
                request.headers.get("HX-Target") == "activity-search-area"
                or "panel" in request.GET
            )
            template = (
                "easlweb/includes/activity_search_area.html"
                if area
                else "easlweb/includes/activity_results.html"
            )
        else:
            template = "easlweb/home.html"
        return render(request, template, context)

    def get_context_data(self):
        context = {}
        mode = self.request.GET.get("mode", "my")
        project_id = self.request.GET.get("project", "")
        project = (
            Project.objects.filter(pk=int(project_id)).first()
            # isdecimal (not isdigit): "²".isdigit() is True but int("²")
            # raises ValueError.
            if project_id.isdecimal()
            else None
        )
        try:
            date_from = parse_date(self.request.GET.get("date_from", ""))
            date_to = parse_date(self.request.GET.get("date_to", ""))
        except ValueError:
            date_from = date_to = None

        if mode == "my":
            context["activities"] = ActivityService.get_recent_activities(
                user=self.request.user,
                limit=10,
                search=self.request.GET.get("q", ""),
                activity_type=self.request.GET.get("type", ""),
                project=project,
                task_type=self.request.GET.get("task_type", ""),
                interaction_type=self.request.GET.get("interaction_type", ""),
                note_category=self.request.GET.get("note_category", ""),
                date_from=date_from,
                date_to=date_to,
            )
        else:
            context["activities"] = ActivityService.get_recent_activities(
                limit=10,
                search=self.request.GET.get("q", ""),
                activity_type=self.request.GET.get("type", ""),
                project=project,
                task_type=self.request.GET.get("task_type", ""),
                interaction_type=self.request.GET.get("interaction_type", ""),
                note_category=self.request.GET.get("note_category", ""),
                date_from=date_from,
                date_to=date_to,
            )

        context["mode"] = mode
        context["activity_filters"] = self.request.GET
        context["projects"] = Project.objects.all().order_by("name")
        context["task_types"] = TaskRecord.TaskType.choices
        context["interaction_types"] = TaskRecord.InteractionType.choices
        context["note_categories"] = CaseNote.NoteCategory.choices
        # Note: presence of "type" counts even when empty ("All Records" tab
        # was clicked), so the panel doesn't collapse on tab switches.
        context["show_filters"] = "type" in self.request.GET or any(
            self.request.GET.get(name)
            for name in (
                "project",
                "task_type",
                "interaction_type",
                "note_category",
                "date_from",
                "date_to",
            )
        )
        # Reveal the search panel when a search or filter is active, or when
        # linked from another page (e.g. the Recent Activity search icon).
        context["show_search"] = (
            context["show_filters"]
            or bool(self.request.GET.get("q"))
            or "search" in self.request.GET
        )
        return context


# --- Task Records ---


class TaskRecordListView(LoginRequiredMixin, ListView):
    model = TaskRecord
    template_name = "easlweb/taskrecord_list.html"
    context_object_name = "tasks"
    paginate_by = 25
    ordering = ("-date",)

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
        fields = (
            "project",
            "date",
            "task_type",
            "interaction_type",
            "details",
            "sessions_taken",
        )
        widgets: ClassVar[dict] = {
            "details": forms.Textarea(attrs={"rows": 4, "class": "uk-textarea"}),
            "date": forms.DateTimeInput(
                attrs={"type": "datetime-local", "class": "uk-input"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["details"].required = False

        # Apply UIKit classes to all visible widgets
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault("class", "uk-checkbox")
            elif isinstance(field.widget, (forms.Select, forms.SelectMultiple)):
                field.widget.attrs.setdefault("class", "uk-select")
            elif isinstance(field.widget, forms.Textarea):
                field.widget.attrs.setdefault("class", "uk-textarea")
            else:
                field.widget.attrs.setdefault("class", "uk-input")


class TaskRecordCreateView(LoginRequiredMixin, CreateView):
    model = TaskRecord
    form_class = TaskRecordForm
    template_name = "easlweb/taskrecord_form.html"
    success_url = reverse_lazy("home")

    def get_initial(self):
        initial = super().get_initial()
        initial["date"] = timezone.now().strftime("%Y-%m-%dT%H:%M")
        client_sqid = self.request.GET.get("sqid")
        if client_sqid:
            try:
                client = Client.objects.get(sqid=client_sqid)
                initial["client_ids"] = str(client.id)
            except Client.DoesNotExist:
                pass
        project_id = self.request.GET.get("project_id")
        if project_id:
            try:
                project = Project.objects.get(pk=project_id)
                initial["project"] = project.pk
            except Project.DoesNotExist:
                pass
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        form = context.get("form")
        client_ids_str = ""
        if form:
            client_ids_str = form.data.get("client_ids", "") or ""
            if not client_ids_str:
                client_ids_str = form.initial.get("client_ids", "") or ""
        if client_ids_str:
            ids = [int(x) for x in client_ids_str.split(",") if x.strip()]
            context["selected_clients"] = Client.objects.filter(id__in=ids)
        return context

    def form_valid(self, form):
        form.instance.staff = self.request.user
        response = super().form_valid(form)
        client_ids_str = self.request.POST.get("client_ids", "")
        client_ids = [int(x) for x in client_ids_str.split(",") if x.strip()]
        self.object.clients.set(client_ids)

        return response


class TaskRecordDetailView(LoginRequiredMixin, DetailView):
    """Read-only detail view for a TaskRecord."""

    model = TaskRecord
    template_name = "easlweb/taskrecord_detail.html"
    context_object_name = "task"
    slug_field = "sqid"
    slug_url_kwarg = "sqid"

    def get_queryset(self):
        return TaskRecord.objects.select_related("project", "staff").prefetch_related(
            "clients"
        )


# --- Case Notes ---


class CaseNoteSetupForm(forms.ModelForm):
    """Setup form for creating a CaseNote header record (metadata only, no content)."""

    class Meta:
        model = CaseNote
        fields = ("project", "task_record")

    def __init__(self, *args, **kwargs):
        user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)
        self.fields["project"].required = False
        self.fields["task_record"].required = False

        # Apply UIKit classes to all visible widgets
        for field in self.fields.values():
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


class CaseNoteForm(forms.ModelForm):
    class Meta:
        model = CaseNote
        fields = (
            "project",
            "task_record",
            "category",
            "content",
            "contributors",
        )
        widgets: ClassVar[dict] = {
            "content": forms.Textarea(attrs={"rows": 10, "class": "uk-textarea"}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)
        self.fields["project"].required = False
        self.fields["task_record"].required = False
        self.fields["content"].required = True

        # Apply UIKit classes to all visible widgets
        for field in self.fields.values():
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


class CaseNoteSetupView(LoginRequiredMixin, CreateView):
    """Setup wizard: create a CaseNote header record, then redirect to the editor."""

    form_class = CaseNoteSetupForm
    template_name = "easlweb/casenote_setup.html"
    success_url = "note-list"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        # Create the CaseNote with empty content, anchored to a permanent ID
        self.object = form.save(commit=False)
        self.object.author = self.request.user
        self.object.content = ""
        self.object.save()

        # Handle client selection
        client_ids_str = self.request.POST.get("client_ids", "")
        if client_ids_str:
            ids = [int(x) for x in client_ids_str.split(",") if x.strip()]
            self.object.clients.set(ids)

        # Redirect to the editor (update view) for composing content
        return redirect("note-edit", pk=self.object.sqid)


class CaseNoteListView(LoginRequiredMixin, ListView):
    model = CaseNote
    template_name = "easlweb/casenote_list.html"
    context_object_name = "notes"
    paginate_by = 25
    ordering = ("-timestamp",)

    def get_queryset(self):
        return (
            CaseNote.objects.filter(author=self.request.user)
            .select_related("project", "task_record__project")
            .prefetch_related("clients", "attachments")
            .order_by("-timestamp")
        )


class CaseNoteDetailView(LoginRequiredMixin, DetailView):
    model = CaseNote
    template_name = "easlweb/casenote_detail.html"
    context_object_name = "note"
    slug_field = "sqid"
    slug_url_kwarg = "pk"
    pk_url_kwarg = None

    def get_queryset(self):
        qs = CaseNote.objects.select_related(
            "project", "author", "task_record"
        ).prefetch_related("clients", "attachments")
        # Allow note author or staff to view any note
        if self.request.user.is_staff:
            return qs
        return qs.filter(author=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        note = self.object
        if note.content:
            # cmarkgfm omits raw HTML by default, so this is safe to inject.
            context["rendered_content"] = markdown_to_html(note.content)
        return context

    def get(self, request, *args, **kwargs):
        # Check for export parameter
        if request.GET.get("export") == "docx":
            case_note = self.get_object()
            buf = generate_casenote_document(case_note)
            filename = f"CaseNote_{case_note.pk}_{case_note.timestamp.strftime('%Y%m%d_%H%M')}.docx"
            response = HttpResponse(
                buf.read(),
                content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
            response["Content-Disposition"] = f'attachment; filename="{filename}"'
            return response
        return super().get(request, *args, **kwargs)


class CaseNoteUpdateView(LoginRequiredMixin, UpdateView):
    model = CaseNote
    form_class = CaseNoteForm
    template_name = "easlweb/casenote_update.html"
    context_object_name = "note"
    slug_field = "sqid"
    slug_url_kwarg = "pk"
    pk_url_kwarg = None

    def get_queryset(self):
        if self.request.user.is_staff:
            return CaseNote.objects.all()
        return CaseNote.objects.filter(author=self.request.user)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        note = self.get_object()
        client_ids_str = self.request.POST.get("client_ids", "")
        if client_ids_str:
            ids = [int(x) for x in client_ids_str.split(",") if x.strip()]
            context["selected_clients"] = Client.objects.filter(id__in=ids)
        else:
            context["selected_clients"] = note.clients.all()
        return context

    def form_valid(self, form):
        self.object = form.save(commit=False)
        self.object.save(updated_by=self.request.user)
        client_ids_str = self.request.POST.get("client_ids", "")
        if client_ids_str:
            ids = [int(x) for x in client_ids_str.split(",") if x.strip()]
            self.object.clients.set(ids)
        return redirect("note-detail", pk=self.object.sqid)

    def get_success_url(self):
        return reverse("note-detail", kwargs={"pk": self.object.sqid})


class ClientQuickCreateForm(forms.Form):
    alias = forms.CharField(
        max_length=255,
        required=True,
        widget=forms.TextInput(attrs={"class": "uk-input"}),
    )
    first_name = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={"class": "uk-input"}),
    )
    last_name = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={"class": "uk-input"}),
    )


@login_required
def client_quick_create(request):
    if request.method == "POST":
        form = ClientQuickCreateForm(request.POST)
        if form.is_valid():
            client = Client.objects.create(
                alias=form.cleaned_data["alias"],
                first_name=form.cleaned_data.get("first_name"),
                last_name=form.cleaned_data.get("last_name"),
                identity_status="alias",
            )
            return HttpResponse(f"""
                <div class="uk-alert-success" uk-alert>
                    <p>Client created!</p>
                </div>
                <script>
                    (function() {{
                        const newId = {client.id};
                        const newName = "{escapejs(client.display_name)}";
                        window._clientNames = window._clientNames || {{}};
                        window._clientNames[newId] = newName;
                        const ids = getClientIds();
                        if (!ids.includes(newId)) {{
                            ids.push(newId);
                            setClientIds(ids);
                        }}
                        UIkit.modal('#quick-create-modal').hide();
                    }})();
                </script>
            """)
    else:
        q = request.GET.get("q", "").strip()
        initial = {}
        if q:
            parts = q.split()
            if len(parts) == 1:
                initial["alias"] = parts[0]
            elif len(parts) >= 2:
                initial["alias"] = q
                initial["first_name"] = parts[0]
                initial["last_name"] = " ".join(parts[1:])

        form = ClientQuickCreateForm(initial=initial)
        from django.template.loader import render_to_string

        context = {"form": form}
        html = render_to_string(
            "easlweb/client_quick_create_form.html", context, request=request
        )
        return HttpResponse(html)

    return HttpResponse("<p class='uk-text-danger'>Invalid form submission.</p>")


# --- HTMX helpers ---


@login_required
def client_search(request):
    q = request.GET.get("client_search", "").strip()
    if len(q) < 2:
        return HttpResponse(
            "<p><em class='uk-text-muted'>Type at least 2 characters…</em></p>"
        )

    clients = Client.objects.filter(
        models.Q(first_name__icontains=q)
        | models.Q(last_name__icontains=q)
        | models.Q(alias__icontains=q)
        | models.Q(chain_id__icontains=q)
    )[:10]

    if not clients:
        return HttpResponse(
            f'<p><em class="uk-text-muted">No clients found. '
            f'<button type="button" class="uk-button uk-button-text uk-margin-small-left" '
            f'hx-get="{reverse("client-quick-create")}?q={escape(q)}" '
            f'hx-target="#quick-create-modal-content" '
            f"onclick=\"UIkit.modal('#quick-create-modal').show()\">Create '{escape(q)}'?</button>"
            f"</em></p>"
        )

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
    attachment = CaseNoteAttachment.objects.select_related("case_note__author").get(
        pk=pk
    )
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


class ReportForm(forms.Form):
    period_start = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date", "class": "uk-input"}),
        label="Period Start",
    )
    period_end = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date", "class": "uk-input"}),
        label="Period End",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        today = timezone.now().date()
        three_months_ago = today.replace(day=1) - timedelta(days=1)
        three_months_ago = three_months_ago.replace(day=1)
        self.fields["period_start"].initial = three_months_ago
        self.fields["period_end"].initial = today


class ContractReportView(LoginRequiredMixin, TemplateView):
    template_name = "easlweb/reports/contract_report.html"

    def get(self, request, *args, **kwargs):
        form = ReportForm(request.GET or None)
        contract = get_object_or_404(Contract, id=self.kwargs["contract_id"])

        if request.GET and form.is_valid():
            buf = generate_contract_report(
                contract,
                form.cleaned_data["period_start"],
                form.cleaned_data["period_end"],
            )
            filename = (
                f"EASL_Monitoring_Report_{contract.name.replace(' ', '_')}_"
                f"{form.cleaned_data['period_start']}.docx"
            )
            response = HttpResponse(
                buf.read(),
                content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
            response["Content-Disposition"] = f'attachment; filename="{filename}"'
            return response

        return self.render_to_response(
            self.get_context_data(form=form, contract=contract)
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if "contract" not in context:
            context["contract"] = get_object_or_404(
                Contract, id=self.kwargs["contract_id"]
            )
        if "form" not in context:
            context["form"] = ReportForm(self.request.GET or None)
        return context


class ProjectHoursReportView(LoginRequiredMixin, TemplateView):
    template_name = "easlweb/reports/project_hours.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        qs = (
            TaskRecord.objects.filter(sessions_taken__isnull=False)
            .select_related("project")
            .values("date", "project__name", "sessions_taken")
        )

        by_project = defaultdict(lambda: defaultdict(float))
        all_quarters = set()

        for row in qs:
            year = row["date"].year
            quarter = (row["date"].month - 1) // 3 + 1
            q_label = f"{year} Q{quarter}"
            all_quarters.add((year, quarter))
            by_project[row["project__name"]][q_label] += (
                TaskRecord.SESSION_MINUTES.get(row["sessions_taken"], 0) / 60.0
            )

        if not all_quarters:
            context["chart_labels_json"] = json.dumps([])
            context["chart_datasets_json"] = json.dumps([])
            context["table_rows"] = []
            context["quarters"] = []
            context["project_names"] = []
            return context

        sorted_quarters = sorted(all_quarters)
        labels = [f"{y} Q{q}" for y, q in sorted_quarters]

        colours = [
            "rgba(54, 162, 235, 1)",
            "rgba(255, 99, 132, 1)",
            "rgba(75, 192, 192, 1)",
            "rgba(255, 159, 64, 1)",
            "rgba(153, 102, 255, 1)",
            "rgba(255, 205, 86, 1)",
            "rgba(201, 203, 207, 1)",
        ]

        datasets = []
        project_names = sorted(by_project.keys())
        for idx, project_name in enumerate(project_names):
            colour = colours[idx % len(colours)]
            values = [
                round(by_project[project_name].get(label, 0), 1) for label in labels
            ]
            datasets.append(
                {
                    "label": project_name,
                    "data": values,
                    "borderColor": colour,
                    "backgroundColor": colour.replace("1)", "0.2)"),
                    "fill": False,
                    "tension": 0.1,
                }
            )

        table_rows = []
        for label in labels:
            values = [round(by_project[pn].get(label, 0), 1) for pn in project_names]
            table_rows.append({"quarter": label, "values": values})

        context["chart_labels_json"] = json.dumps(labels)
        context["chart_datasets_json"] = json.dumps(datasets)
        context["table_rows"] = table_rows
        context["quarters"] = labels
        context["project_names"] = project_names
        context["contracts"] = Contract.objects.all().order_by("name")
        return context


# --- Client Detail ---


class ClientDetailView(LoginRequiredMixin, DetailView):
    """Client profile page with recent activity feed."""

    model = Client
    template_name = "easlweb/client_detail.html"
    context_object_name = "client"
    slug_field = "sqid"
    slug_url_kwarg = "sqid"

    def get_queryset(self):
        return Client.objects.select_related("borough")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["activities"] = ActivityService.get_recent_activities(
            client=self.object, limit=10
        )
        return context


# --- Project Detail ---


class ProjectDetailView(LoginRequiredMixin, DetailView):
    """Project detail page with recent activity feed."""

    model = Project
    template_name = "easlweb/project_detail.html"
    context_object_name = "project"

    def get_queryset(self):
        return Project.objects.select_related("contract", "lead_practitioner")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["activities"] = ActivityService.get_recent_activities(
            project=self.object, limit=10
        )
        return context


# --- SPA catch-all ---

SPA_INDEX = (
    Path(__file__).resolve().parent.parent.parent / "mobile" / "dist" / "index.html"
)


@login_required
def serve_spa(request, path=""):
    """Serve the Vue SPA index.html for all /field/ routes.

    Vue Router handles client-side routing; we just return the same HTML.
    """
    return HttpResponse(SPA_INDEX.read_text(), content_type="text/html")


@login_required
def serve_dashboard(request, path=""):
    """Serve the dashboard Vue SPA wrapped in the site layout."""
    # Extract <script> and <link> tags from the dashboard's index.html
    # so we don't hardcode hashed filenames that change on rebuild.
    DASHBOARD_INDEX = (
        Path(__file__).resolve().parent.parent.parent
        / "dashboard"
        / "dist"
        / "index.html"
    )
    html = DASHBOARD_INDEX.read_text()

    class _AssetExtractor(HTMLParser):
        def __init__(self):
            super().__init__()
            self.scripts = []
            self.styles = []

        def handle_starttag(self, tag, attrs):
            attrs_dict = dict(attrs)
            if tag == "script" and attrs_dict.get("src"):
                self.scripts.append(attrs_dict["src"])
            elif (
                tag == "link"
                and attrs_dict.get("rel") == "stylesheet"
                and attrs_dict.get("href")
            ):
                self.styles.append(attrs_dict["href"])

    extractor = _AssetExtractor()
    extractor.feed(html)

    return render(
        request,
        "easlweb/dashboard_app.html",
        {
            "scripts": extractor.scripts,
            "styles": extractor.styles,
        },
    )
