"""Pydantic schemas for the EASL API."""

from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from ninja import Schema


# --- Lookup / Reference schemas ---


class ProjectRef(Schema):
    id: int
    name: str


class ClientRef(Schema):
    id: int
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
    profession: Optional[str] = None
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
    contract_name: Optional[str] = None
    lead_practitioner: Optional[UserRef] = None
    chain_borough_required: bool
    targets: list[TargetOut] = []


# --- Client schemas ---


class ClientOut(Schema):
    id: int
    display_name: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    alias: Optional[str] = None
    identity_status: str
    dob: Optional[date] = None
    borough_name: Optional[str] = None
    chain_id: Optional[str] = None


# --- Task Record schemas ---


class TaskRecordOut(Schema):
    id: int
    project: ProjectRef
    clients: list[ClientRef] = []
    staff: UserRef
    target: Optional[TargetRef] = None
    date: datetime
    task_type: str
    interaction_type: str
    details: str
    sessions_taken: Optional[str] = None
    duration_mins: int
    is_chargeable: bool
    is_cancelled: bool


class TaskRecordIn(Schema):
    project_id: int
    client_ids: list[int] = []
    target_id: Optional[int] = None
    date: datetime
    task_type: str
    interaction_type: str
    details: str = ""
    sessions_taken: Optional[str] = None
    duration_mins: int = 0
    is_chargeable: bool = True
    is_cancelled: bool = False


# --- Case Note schemas ---


class CaseNoteOut(Schema):
    id: int
    project: Optional[ProjectRef] = None
    clients: list[ClientRef] = []
    author: UserRef
    task_record: Optional[TaskRecordOut] = None
    timestamp: datetime
    category: str
    risk_level: str
    content: str


class CaseNoteIn(Schema):
    project_id: Optional[int] = None
    client_ids: list[int] = []
    task_record_id: Optional[int] = None
    category: str
    risk_level: str
    content: str
