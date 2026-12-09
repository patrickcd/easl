"""Pydantic schemas for the EASL API."""

from datetime import date, datetime
from decimal import Decimal

from ninja import Schema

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
    clients: list[ClientRef] = []
    author: UserRef
    task_record: TaskRecordOut | None = None
    timestamp: datetime
    category: str
    content: str
    attachments: list[AttachmentOut] = []


class CaseNoteIn(Schema):
    project_id: int | None = None
    client_ids: list[int] = []
    task_record_id: int | None = None
    category: str
    content: str
