from django.contrib.auth.models import AbstractUser
from django.db import models

# --- 1. Lookup Tables ---


class Borough(models.Model):
    name = models.CharField(max_length=100, unique=True)
    ordering_value = models.IntegerField(default=0)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name_plural = "Boroughs"


class Contract(models.Model):
    name = models.CharField(max_length=255)
    expectations = models.TextField(blank=True, null=True)
    is_gla_contract = models.BooleanField(default=False)

    def __str__(self):
        return self.name


# --- 2. Identity Layer ---


class User(AbstractUser):
    class UserType(models.TextChoices):
        INTERNAL_STAFF = "INTERNAL", "EASL Staff"
        EXTERNAL_CLINICIAN = "EXTERNAL", "External Clinician"

    user_type = models.CharField(
        max_length=10, choices=UserType.choices, default=UserType.INTERNAL_STAFF
    )
    profession = models.CharField(max_length=100, blank=True, null=True)
    hours_per_week = models.FloatField(default=0.0)
    email_address = models.EmailField(unique=True)

    # Many-to-Many relationship for project assignment (Non-restrictive)
    assigned_projects = models.ManyToManyField(
        "Project", blank=True, related_name="staff"
    )

    def __str__(self):
        return f"{self.get_full_name()} ({self.get_user_type_display()})"


# --- 3. Organizational Backbone ---


class Project(models.Model):
    name = models.CharField(max_length=255)
    contract = models.ForeignKey(
        Contract, on_delete=models.SET_NULL, null=True, related_name="projects"
    )
    lead_practitioner = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="led_projects"
    )
    chain_borough_required = models.BooleanField(default=False)

    def __str__(self):
        return self.name


class Target(models.Model):
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="targets"
    )
    name = models.CharField(max_length=255)  # e.g., "Monthly Reach"
    target_value = models.DecimalField(max_digits=10, decimal_places=2)
    start_date = models.DateField()
    end_date = models.DateField()

    def __str__(self):
        return f"{self.name} ({self.project.name})"


# --- 4. Person-Centric Layer ---


class Client(models.Model):
    first_name = models.CharField(max_length=100, blank=True, null=True)
    last_name = models.CharField(max_length=100, blank=True, null=True)
    alias = models.CharField(max_length=255, help_text="Street name or nickname")
    identity_status = models.CharField(
        max_length=20,
        choices=[("confirmed", "Confirmed"), ("alias", "Alias"), ("anon", "Anonymous")],
        default="alias",
    )
    dob = models.DateField(blank=True, null=True)
    identifying_features = models.TextField(blank=True, null=True)
    borough = models.ForeignKey(
        Borough, on_delete=models.SET_NULL, null=True, related_name="clients"
    )
    chain_id = models.CharField(max_length=100, blank=True, null=True)

    @property
    def display_name(self):
        if self.last_name:
            base = f"{self.last_name}, {self.first_name or ''}"
            return f"{base} (aka {self.alias})" if self.alias else base
        return f"⭐ {self.alias} [Unconfirmed]"

    def __str__(self):
        return self.display_name


# --- 5. Activity Layer ---


class TaskRecord(models.Model):
    class TaskType(models.TextChoices):
        REFLECTIVE = "REFLECTIVE", "Reflective Practice"
        OT_SUPERVISION = "OT_SUP", "OT Supervision"
        TRAINING_DELIVERY = "TRAIN_DEL", "Training Delivery"
        TRAINING_PREP = "TRAIN_PREP", "Training Preparation"
        POST_INCIDENT = "POST_INC", "Post Incident Support"
        OTHER = "OTHER", "Other"

    class InteractionType(models.TextChoices):
        F2F = "F2F", "Face to Face"
        TELEPHONE = "TEL", "Telephone"
        ONLINE = "ONL", "Online"

    class SessionCount(models.TextChoices):
        ZERO = "0", "0 (0 mins)"
        HALF = "0.5", "0.5 (1hr 45 mins)"
        ONE = "1", "1 (3 hrs 30 mins)"
        ONE_HALF = "1.5", "1.5 (5 hrs 15 mins)"
        TWO = "2", "2 (7 hrs)"

    SESSION_MINUTES = {  # noqa: RUF012
        "0": 0,
        "0.5": 105,
        "1": 210,
        "1.5": 315,
        "2": 420,
    }

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="tasks")
    clients = models.ManyToManyField(
        Client,
        related_name="task_records",
        blank=True,
    )
    staff = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="performed_tasks"
    )
    target = models.ForeignKey(
        Target,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="fulfilled_by_tasks",
    )

    date = models.DateTimeField()
    task_type = models.CharField(max_length=20, choices=TaskType.choices)
    interaction_type = models.CharField(max_length=10, choices=InteractionType.choices)
    details = models.TextField(blank=True)
    sessions_taken = models.CharField(
        max_length=5,
        choices=SessionCount.choices,
        blank=True,
        null=True,
        help_text="Session count from legacy system",
    )
    duration_mins = models.IntegerField(
        default=0, help_text="Actual minutes (auto-populated if session count is used)"
    )
    is_chargeable = models.BooleanField(default=True)
    is_cancelled = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.task_type} - {self.date.strftime('%Y-%m-%d')}"


class CaseNote(models.Model):
    class NoteCategory(models.TextChoices):
        CLINICAL = "CLINICAL", "Clinical / Psychiatric"
        HOUSING = "HOUSING", "Housing"
        GENERAL = "GENERAL", "General Social Care"

    class RiskLevel(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        CRITICAL = "CRITICAL", "Critical"

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="case_notes",
        null=True,
        blank=True,
    )
    clients = models.ManyToManyField(
        Client,
        related_name="case_notes",
        blank=True,
    )
    author = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="written_notes"
    )
    task_record = models.ForeignKey(
        TaskRecord,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="case_notes",
    )

    timestamp = models.DateTimeField(auto_now_add=True)
    category = models.CharField(max_length=20, choices=NoteCategory.choices)
    risk_level = models.CharField(
        max_length=10, choices=RiskLevel.choices, default=RiskLevel.LOW
    )
    content = models.TextField()

    def __str__(self):
        return f"Note by {self.author.last_name} ({self.timestamp})"


class CaseNoteAttachment(models.Model):
    case_note = models.ForeignKey(
        CaseNote, on_delete=models.CASCADE, related_name="attachments"
    )
    file = models.FileField(upload_to="casenote_attachments/%Y/%m/")
    original_filename = models.CharField(max_length=255)
    mime_type = models.CharField(max_length=100, blank=True)
    size_bytes = models.PositiveIntegerField(null=True, blank=True)
    description = models.TextField(blank=True)
    uploaded_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    # Future-proofing for SharePoint / Azure Blob
    storage_backend = models.CharField(max_length=50, default="django_filesystem")
    external_id = models.CharField(
        max_length=255,
        blank=True,
        help_text="SharePoint item ID or blob reference",
    )
    external_url = models.URLField(
        blank=True, help_text="Direct link to external storage"
    )

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return self.original_filename
