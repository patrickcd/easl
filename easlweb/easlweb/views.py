from django import forms
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import models
from django.http import HttpResponse
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.html import escape
from django.views.generic import CreateView, TemplateView

from easlweb.models import Client, Target, TaskRecord


class HomeView(LoginRequiredMixin, TemplateView):
    template_name = "easlweb/home.html"


class TaskRecordForm(forms.ModelForm):
    class Meta:
        model = TaskRecord
        fields = [  # noqa: RUF012
            "project",
            "client",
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
        widgets = {  # noqa: RUF012
            "details": forms.Textarea(attrs={"rows": 4}),
            "date": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["client"].widget = forms.HiddenInput()
        self.fields["client"].required = False
        self.fields["target"].required = False
        self.fields["details"].required = False
        self.fields["duration_mins"].required = False

        # Populate target choices if project is already known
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
            client_id = form.data.get("client")
            if client_id:
                try:
                    context["selected_client"] = Client.objects.get(pk=client_id)
                except Client.DoesNotExist, ValueError:
                    pass
        return context

    def form_valid(self, form):
        form.instance.staff = self.request.user
        # Auto-populate duration from session count if given
        sessions = form.cleaned_data.get("sessions_taken")
        if sessions and not form.cleaned_data.get("duration_mins"):
            form.instance.duration_mins = TaskRecord.SESSION_MINUTES.get(sessions, 0)
        return super().form_valid(form)


@login_required
def target_options(request):
    project_id = request.GET.get("project")
    if not project_id:
        return HttpResponse(
            '<select name="target" id="id_target" disabled>'
            '<option value="">Select Project First</option>'
            "</select>"
        )
    options = '<option value="">---------</option>'
    for t in Target.objects.filter(project_id=project_id).order_by("name"):
        options += f'<option value="{t.pk}">{escape(t.name)}</option>'
    return HttpResponse(f'<select name="target" id="id_target">{options}</select>')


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
            f'<li><button type="button" class="outline contrast" data-id="{c.pk}" '
            f'data-name="{name}" onclick="selectClient(this)">{name}</button></li>'
        )
    html += "</ul>"
    return HttpResponse(html)
