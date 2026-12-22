from auditlog.models import LogEntry
from auditlog.registry import auditlog
from auditlog.signals import pre_log
from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.db import models
from django.utils import timezone
from django_sqids import SqidsField, shuffle_alphabet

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


class UserManager(DjangoUserManager):
    """Manager keeping the role consistent with Django's auth flags.

    createsuperuser / create_superuser produce a MANAGEMENT user, so the
    flags derived in User.save() grant full admin access.
    """

    # Signature matches Django's UserManager.create_superuser (parameter
    # named `email`) so it stays a valid override; the value flows to the
    # inherited AbstractUser.email field, as before.
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("user_type", User.UserType.MANAGEMENT)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    # The one authorisation knob: MANAGEMENT sees everything everywhere,
    # STAFF work in the SPA (no Django admin, no dashboard), EXTERNAL is a
    # read-only future role.  is_staff / is_superuser are derived from this
    # in save() — set the role, never the flags.
    class UserType(models.TextChoices):
        MANAGEMENT = "MANAGEMENT", "Management / Admin"
        STAFF = "STAFF", "EASL Staff"
        EXTERNAL = "EXTERNAL", "External Clinician"

    EMAIL_FIELD = "email_address"
    objects = UserManager()

    user_type = models.CharField(
        max_length=10, choices=UserType.choices, default=UserType.STAFF
    )
    profession = models.CharField(max_length=100, blank=True, null=True)
    hours_per_week = models.FloatField(default=0.0)
    email_address = models.EmailField(unique=True)

    # Many-to-Many relationship for project assignment (Non-restrictive)
    assigned_projects = models.ManyToManyField(
        "Project", blank=True, related_name="staff"
    )

    def save(self, *args, **kwargs):
        # Derive Django's flags from the role so admin access and
        # permission checks follow automatically from the single knob.
        if self.user_type == self.UserType.MANAGEMENT:
            self.is_staff = True
            self.is_superuser = True
        else:
            self.is_staff = False
            self.is_superuser = False
        super().save(*args, **kwargs)

    @property
    def is_management(self) -> bool:
        """MANAGEMENT: Django admin, dashboard, and every API power."""
        return self.user_type == self.UserType.MANAGEMENT

    @property
    def has_staff_access(self) -> bool:
        """MANAGEMENT or STAFF: read all data, create records, edit notes."""
        return self.user_type != self.UserType.EXTERNAL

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
    sqid = SqidsField(
        real_field_name="id",
        alphabet=shuffle_alphabet(seed="easl-client-salt"),
    )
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
            base = f"{self.first_name or ''} {self.last_name}"
            return f"{base} (aka {self.alias})" if self.alias else base
        return f"Alias: {self.alias}"

    def __str__(self):
        return self.display_name


# --- 5. Activity Layer ---


class TaskRecord(models.Model):
    sqid = SqidsField(
        real_field_name="id",
        alphabet=shuffle_alphabet(seed="easl-task-salt"),
    )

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

    def __str__(self):
        return f"{self.task_type} - {self.date.strftime('%Y-%m-%d')}"


class CaseNote(models.Model):
    sqid = SqidsField(
        real_field_name="id",
        alphabet=shuffle_alphabet(seed="easl-note-salt"),
    )

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="case_notes",
        null=True,
        blank=True,
    )
    # A note belongs to exactly one client (issue #62). Nullable so notes
    # can exist unattached (e.g. quick-created before a client is picked).
    client = models.ForeignKey(
        Client,
        on_delete=models.SET_NULL,
        related_name="case_notes",
        null=True,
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
    # Notes taken inside a project memo (issue #69). Nullable: most notes
    # are not attached to a memo, and notes survive a memo's deletion.
    memo = models.ForeignKey(
        "Memo",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="case_notes",
    )

    timestamp = models.DateTimeField(auto_now_add=True)
    # The day the encounter happened (issue #68) — a meeting may be written
    # up days later. Distinct from timestamp, which stays auto_now_add so
    # note ordering, activity feed and session trends keep their meaning.
    meeting_date = models.DateField(null=True, blank=True)
    content = models.TextField()

    # Collaborative editing fields
    contributors = models.ManyToManyField(
        User,
        related_name="contributed_notes",
        blank=True,
        help_text="Staff members involved in this note.",
    )
    last_updated_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Most recent modification time.",
    )
    last_updated_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_notes",
        help_text="Person responsible for the most recent change.",
    )

    def __str__(self):
        return f"Note by {self.author.last_name} ({self.timestamp})"

    def save(self, *args, updated_by=None, **kwargs):
        if updated_by is not None:
            self.last_updated_by = updated_by
            self.last_updated_at = timezone.now()
        super().save(*args, **kwargs)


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
        ordering = ("-uploaded_at",)

    def __str__(self):
        return self.original_filename


class Memo(models.Model):
    """A record of a meeting or other encounter on a project (issue #69).

    Case notes taken during the encounter link back via CaseNote.memo.
    """

    sqid = SqidsField(
        real_field_name="id",
        alphabet=shuffle_alphabet(seed="easl-memo-salt"),
    )
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="memos")
    title = models.CharField(max_length=150)
    content = models.TextField()
    # The day the encounter happened (issue #68); created_at stays the
    # write-up date. Printed alongside it in the Word report.
    meeting_date = models.DateField(null=True, blank=True)

    # Attribution mirrors CaseNote's collaborative-editing fields: set
    # updated_* by passing save(updated_by=user), never by hand.
    created_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="created_memos"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_memos",
        help_text="Person responsible for the most recent change.",
    )
    updated_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Most recent modification time.",
    )

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return self.title

    def save(self, *args, updated_by=None, **kwargs):
        if updated_by is not None:
            self.updated_by = updated_by
            self.updated_at = timezone.now()
        super().save(*args, **kwargs)


# Track only the user-meaningful CaseNote fields: internal bookkeeping
# (id, sqid, timestamp, last_updated_*) would otherwise show up in every
# change record, duplicating what LogEntry.actor/timestamp already say.
# The client link is a plain FK now (issue #62), so it is tracked as a
# normal field; only contributors remain an m2m-tracked relation.
auditlog.register(
    CaseNote,
    include_fields=[
        "author",
        "content",
        "project",
        "task_record",
        "client",
        "memo",
        "meeting_date",
    ],
    m2m_fields=["contributors"],
)
auditlog.register(
    Memo,
    # created_at/updated_* are bookkeeping; auditlog's own actor/timestamp
    # already say who did what when. created_by is user-meaningful.
    include_fields=["title", "content", "project", "created_by", "meeting_date"],
)
auditlog.register(CaseNoteAttachment)
# Explicit m2m_fields: without them, link changes on tasks are invisible to
# the audit trail (m2m tracking is opt-in per field).
auditlog.register(TaskRecord, m2m_fields=["clients"])

# Track only the user-meaningful Client fields; id/sqid are bookkeeping.
# This is what makes duplicate merging (easlweb.merging) auditable: the
# surviving record's consolidated field values and the deleted duplicates
# both produce entries, attributed via the auditlog middleware.
auditlog.register(
    Client,
    include_fields=[
        "first_name",
        "last_name",
        "alias",
        "identity_status",
        "dob",
        "identifying_features",
        "borough",
        "chain_id",
    ],
)


def _note_update_is_substantive(instance) -> bool:
    """True when a CaseNote UPDATE is worth a log entry.

    A change is substantive when any user-defined field changed, or when
    the content changed beyond leading/trailing whitespace.  Bookkeeping
    changes (last_updated_*) are unsubstantive by definition — and are
    not tracked anyway (see the registration above).
    """
    # Connected to pre_save, so the database still holds the old row.
    old = CaseNote.objects.filter(pk=instance.pk).first()
    if old is None:
        return True
    return (
        old.author_id != instance.author_id
        or old.project_id != instance.project_id
        or old.client_id != instance.client_id
        or old.task_record_id != instance.task_record_id
        or old.memo_id != instance.memo_id
        or old.content.strip() != instance.content.strip()
    )


def _suppress_unsubstantive_note_updates(sender, instance, action, **kwargs):
    """pre_log receiver: returning False cancels the LogEntry (auditlog
    skips entries whose pre_log receivers return False)."""
    if action == LogEntry.Action.UPDATE and not _note_update_is_substantive(instance):
        return False


pre_log.connect(
    _suppress_unsubstantive_note_updates,
    sender=CaseNote,
    dispatch_uid="easlweb.suppress_unsubstantive_note_updates",
)
