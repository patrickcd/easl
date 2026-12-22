"""Pydantic schemas for the EASL API."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from ninja import Schema
from pydantic import Field

# --- Lookup / Reference schemas ---


class ProjectRef(Schema):
    id: int
    name: str


class ClientRef(Schema):
    id: int
    sqid: str
    display_name: str


class TargetRef(Schema):
    id: int
    name: str


class UserRef(Schema):
    id: int
    username: str
    full_name: str


# --- User schemas ---


class UserOut(Schema):
    id: int
    username: str
    email_address: str
    first_name: str
    last_name: str
    full_name: str
    # The single authorisation role: MANAGEMENT (admin + dashboard),
    # STAFF (SPA field work), EXTERNAL (read-only, assigned projects).
    user_type: str
    profession: str | None = None
    hours_per_week: float
    assigned_projects: list[ProjectRef] = []


# --- Project schemas ---


class TargetOut(Schema):
    id: int
    name: str
    target_value: Decimal
    start_date: date
    end_date: date


class TargetProgressRow(Schema):
    """One Target vs actual delivery, for the SPA target-progress tables.

    `target_value` is prorated to the requested period; `delivered` is the
    plain count of the project's TaskRecords in the period (sessions_taken
    is deprecated). `pct` is None when the prorated target is zero.
    """

    project_id: int
    project_name: str
    target_id: int
    target_name: str
    # Raw target window, for the UI's tooltip/annotation.
    start_date: date
    end_date: date
    target_value: float
    delivered: int
    pct: float | None = None


class TargetProgressOut(Schema):
    period_start: date
    period_end: date
    rows: list[TargetProgressRow] = []


# --- Project client navigation (issue #35) ---


class NotePreviewOut(Schema):
    """Compact case-note entry for the project / client navigation lists."""

    sqid: str
    timestamp: datetime
    author: str
    summary: str


class ProjectClientOut(Schema):
    """A client with their recent case notes inside one project."""

    id: int
    sqid: str
    display_name: str
    identity_status: str
    recent_notes: list[NotePreviewOut] = []


class ProjectOut(Schema):
    id: int
    name: str
    contract_name: str | None = None
    contract_id: int | None = None
    lead_practitioner: UserRef | None = None
    chain_borough_required: bool
    targets: list[TargetOut] = []


# --- Contract schemas ---


class ContractOut(Schema):
    id: int
    name: str
    expectations: str | None = None
    is_gla_contract: bool
    project_count: int
    # Referenced by the SPA contract page's project list.
    projects: list[ProjectRef] = []


# --- Client schemas ---


class ClientIn(Schema):
    first_name: str | None = None
    last_name: str | None = None
    alias: str
    identity_status: str = "alias"
    dob: date | None = None
    borough_id: int | None = None
    chain_id: str | None = None


class ClientOut(Schema):
    id: int
    sqid: str
    display_name: str
    first_name: str | None = None
    last_name: str | None = None
    alias: str | None = None
    identity_status: str
    dob: date | None = None
    borough_name: str | None = None
    chain_id: str | None = None
    identifying_features: str | None = None


# --- Task Record schemas ---


class TaskRecordOut(Schema):
    id: int
    sqid: str
    project: ProjectRef
    clients: list[ClientRef] = []
    staff: UserRef
    date: datetime
    task_type: str
    interaction_type: str
    details: str
    sessions_taken: str | None = None


class TaskRecordIn(Schema):
    project_id: int
    client_ids: list[int] = []
    date: datetime
    task_type: str
    interaction_type: str
    details: str = ""
    sessions_taken: str | None = None


# --- Project Memo schemas (issue #69) ---


class MemoRef(Schema):
    id: int
    sqid: str
    title: str


class CaseNoteRef(Schema):
    """Lightweight backref entry: the case notes taken inside a memo."""

    id: int
    sqid: str
    timestamp: datetime


class MemoOut(Schema):
    id: int
    sqid: str
    project: ProjectRef
    title: str
    content: str
    created_by: UserRef
    created_at: datetime
    updated_by: UserRef | None = None
    updated_at: datetime | None = None
    case_notes: list[CaseNoteRef] = []


class MemoIn(Schema):
    project_id: int
    title: str = Field(max_length=150)
    content: str


class MemoUpdate(Schema):
    """PATCH payload: project_id is optional — omitted means keep."""

    project_id: int | None = None
    title: str = Field(max_length=150)
    content: str


# --- Case Note schemas ---


class ContentUpdate(Schema):
    content: str


class AttachmentOut(Schema):
    id: int
    original_filename: str
    description: str = ""
    size_bytes: int | None = None
    uploaded_at: datetime


class CaseNoteOut(Schema):
    id: int
    sqid: str
    project: ProjectRef | None = None
    client: ClientRef | None = None
    author: UserRef
    task_record: TaskRecordOut | None = None
    memo: MemoRef | None = None
    timestamp: datetime
    content: str
    attachments: list[AttachmentOut] = []
    last_updated_by: UserRef | None = None
    last_updated_at: datetime | None = None


class CaseNoteIn(Schema):
    project_id: int | None = None
    client_id: int | None = None
    task_record_id: int | None = None
    memo_id: int | None = None
    content: str


# --- CaseNote change history (django-auditlog) ---


class CaseNoteDiffLine(Schema):
    """One row of the line-aware diff carried by long text field changes."""

    type: Literal["add", "remove", "context", "ellipsis"]
    text: str = ""


class CaseNoteHistoryChange(Schema):
    """A single field change within a history entry.

    For m2m link changes old/new carry a phrase instead
    (e.g. new="Added Jane Doe"). Long text fields additionally carry
    ``diff`` — only the changed lines plus a little context, so a one-line
    edit inside a long note is actually visible.
    """

    field: str
    old: str | None = None
    new: str | None = None
    diff: list[CaseNoteDiffLine] | None = None


class CaseNoteHistoryEntry(Schema):
    id: int
    timestamp: datetime
    action: str  # created | updated | deleted | accessed
    actor: UserRef | None = None
    remote_addr: str | None = None
    changes: list[CaseNoteHistoryChange] = []


# --- TaskRecord change history (django-auditlog) ---
# Same auditlog rendering as case notes, under task-specific schema names
# so the generated client exposes them separately.


class TaskRecordDiffLine(CaseNoteDiffLine):
    """One row of the line-aware diff carried by long text field changes."""


class TaskRecordHistoryChange(CaseNoteHistoryChange):
    """A single field change within a task record history entry."""

    # Override so the generated OpenAPI references TaskRecordDiffLine
    # rather than the case-note schema.
    diff: list[TaskRecordDiffLine] | None = None


class TaskRecordHistoryEntry(CaseNoteHistoryEntry):
    """One change history entry for a task record, newest first."""

    changes: list[TaskRecordHistoryChange] = []
