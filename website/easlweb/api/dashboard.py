"""Dashboard data API for the EASL internal monitoring dashboard."""

from collections import defaultdict
from datetime import date, timedelta
from enum import IntEnum

from ninja import Query, Router, Schema
from ninja.errors import HttpError

from easlweb.models import Borough, Contract, Project, Target, TaskRecord, User

from .auth import EasyAuth


class ManagementAuth(EasyAuth):
    """EasyAuth restricted to MANAGEMENT users.

    The monitoring dashboard is a management view (issue: field staff see
    the SPA but not /spa/dashboard/); the menu item is hidden client-side,
    and this enforces it server-side.
    """

    def authenticate(self, request, key):
        user = super().authenticate(request, key)
        if user is None:
            # Let the API layer turn this into the usual 401.
            return None
        if not user.is_management:
            raise HttpError(403, "Dashboard is restricted to management users.")
        return user


router = Router(auth=ManagementAuth())


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class Quarter(IntEnum):
    Q1 = 1
    Q2 = 2
    Q3 = 3
    Q4 = 4


def _date_range(year: int, quarter: int | None, month: int | None):
    """Return (start_date, end_date) for the selected filters."""
    if month:
        start = date(year, month, 1)
        if month == 12:
            end = date(year + 1, 1, 1) - timedelta(days=1)
        else:
            end = date(year, month + 1, 1) - timedelta(days=1)
        return start, end

    if quarter:
        quarter_months = {
            1: (1, 3),
            2: (4, 6),
            3: (7, 9),
            4: (10, 12),
        }
        m_start, m_end = quarter_months.get(quarter, (1, 12))
        start = date(year, m_start, 1)
        end = (
            date(year, m_end + 1, 1) - timedelta(days=1)
            if m_end < 12
            else date(year, 12, 31)
        )
        return start, end

    return date(year, 1, 1), date(year, 12, 31)


def _session_value(sessions_taken: str | None) -> float:
    """Convert a session string to a numeric value."""
    try:
        return float(sessions_taken or "0")
    except ValueError, TypeError:
        return 0.0


def _target_values_by_project(project_ids: set[int], start: date, end: date):
    """Return each project's targets prorated to the selected period."""
    targets = Target.objects.filter(
        project_id__in=project_ids,
        start_date__lte=end,
        end_date__gte=start,
    ).values_list("project_id", "target_value", "start_date", "end_date")

    totals = defaultdict(float)
    for project_id, value, target_start, target_end in targets:
        overlap_start = max(start, target_start)
        overlap_end = min(end, target_end)
        overlap_days = (overlap_end - overlap_start).days + 1
        target_days = (target_end - target_start).days + 1
        totals[project_id] += round(float(value or 0) * overlap_days / target_days, 2)
    return totals


def _base_task_queryset(
    year: int,
    quarter: int | None = None,
    month: int | None = None,
    contract_id: int | None = None,
    project_id: int | None = None,
    borough_id: int | None = None,
    clinician_id: int | None = None,
):
    """Return a queryset of TaskRecords for the given filters."""
    start, end = _date_range(year, quarter, month)
    qs = TaskRecord.objects.filter(
        date__date__gte=start,
        date__date__lte=end,
    ).distinct()

    if contract_id:
        qs = qs.filter(project__contract_id=contract_id)
    if project_id:
        qs = qs.filter(project_id=project_id)
    if clinician_id:
        qs = qs.filter(staff_id=clinician_id)
    if borough_id:
        qs = qs.filter(clients__borough_id=borough_id)

    return qs


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class DashboardFilters(Schema):
    year: int
    quarter: int | None = None
    month: int | None = None
    contract_id: int | None = None
    project_id: int | None = None
    borough_id: int | None = None
    clinician_id: int | None = None
    target_id: int | None = None


class KPIData(Schema):
    total_sessions_delivered: float
    target_sessions_to_date: float
    target_per_quarter: float
    total_contracts: int
    total_projects: int


class NamedValue(Schema):
    name: str
    value: float
    target: float | None = None


class SessionsByContractOut(Schema):
    items: list[NamedValue]


class SessionsByClinicianOut(Schema):
    items: list[NamedValue]


class SessionsByTaskTypeOut(Schema):
    items: list[NamedValue]


class SessionsByProjectOut(Schema):
    items: list[NamedValue]


class ContractMatrixProjectRow(Schema):
    name: str
    target_per_quarter: float
    target_to_date: float
    sessions_delivered: float


class ContractMatrixRow(Schema):
    contract_name: str
    target_per_quarter: float
    target_to_date: float
    sessions_delivered: float
    projects: list[ContractMatrixProjectRow]


class ContractsMatrixOut(Schema):
    rows: list[ContractMatrixRow]


class IdName(Schema):
    id: int
    name: str


class DashboardFilterOptionsOut(Schema):
    boroughs: list[IdName]
    clinicians: list[IdName]


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/kpis/", response=KPIData)
def dashboard_kpis(request, filters: Query[DashboardFilters]):
    qs = _base_task_queryset(
        year=filters.year,
        quarter=filters.quarter,
        month=filters.month,
        contract_id=filters.contract_id,
        project_id=filters.project_id,
        borough_id=filters.borough_id,
        clinician_id=filters.clinician_id,
    )

    # Total sessions delivered
    sessions = [t.sessions_taken for t in qs]
    total_sessions = sum(_session_value(s) for s in sessions)

    # Distinct contracts & projects with tasks in period
    contract_ids = set(qs.values_list("project__contract_id", flat=True).distinct())
    contract_ids.discard(None)
    project_ids = set(qs.values_list("project_id", flat=True).distinct())

    # Targets: sum target values for targets on filtered projects that overlap period
    start, end = _date_range(filters.year, filters.quarter, filters.month)
    target_qs = (
        Project.objects.filter(id__in=project_ids)
        .values_list(
            "targets__target_value", "targets__start_date", "targets__end_date"
        )
        .filter(
            targets__start_date__lte=end,
            targets__end_date__gte=start,
        )
    )

    target_total = 0.0
    for value, t_start, t_end in target_qs:
        if value:
            target_total += float(value)

    # Simplified: target per quarter = total target / 4 (assuming annual targets)
    target_per_quarter = target_total / 4.0 if target_total else 0.0

    return KPIData(
        total_sessions_delivered=round(total_sessions, 2),
        target_sessions_to_date=round(target_total, 2),
        target_per_quarter=round(target_per_quarter, 2),
        total_contracts=len(contract_ids),
        total_projects=len(project_ids),
    )


@router.get("/sessions-by-contract/", response=SessionsByContractOut)
def sessions_by_contract(request, filters: Query[DashboardFilters]):
    qs = _base_task_queryset(
        year=filters.year,
        quarter=filters.quarter,
        month=filters.month,
        contract_id=filters.contract_id,
        project_id=filters.project_id,
        borough_id=filters.borough_id,
        clinician_id=filters.clinician_id,
    )

    contract_totals = defaultdict(int)
    contract_ids_by_name = defaultdict(set)
    for t in qs.select_related("project__contract"):
        name = t.project.contract.name if t.project.contract else "No Contract"
        contract_totals[name] += 1
        if t.project.contract_id:
            contract_ids_by_name[name].add(t.project.contract_id)

    start, end = _date_range(filters.year, filters.quarter, filters.month)
    target_project_ids = (
        set(
            Project.objects.filter(
                contract_id__in=set().union(*contract_ids_by_name.values())
            ).values_list("id", flat=True)
        )
        if contract_ids_by_name
        else set()
    )
    if filters.project_id:
        target_project_ids.intersection_update({filters.project_id})
    project_targets = _target_values_by_project(target_project_ids, start, end)
    target_by_contract = defaultdict(float)
    if project_targets:
        projects = Project.objects.filter(id__in=project_targets).select_related(
            "contract"
        )
        for project in projects:
            # Project.contract is nullable (SET_NULL); a target whose project
            # has no contract can only contribute to per-project rows.
            if project.contract is not None:
                target_by_contract[project.contract.name] += project_targets[project.id]

    items = sorted(
        [
            NamedValue(
                name=k,
                value=float(v),
                target=round(target_by_contract[k], 2) or None,
            )
            for k, v in contract_totals.items()
        ],
        key=lambda x: x.value,
        reverse=True,
    )
    return SessionsByContractOut(items=items)


@router.get("/sessions-by-clinician/", response=SessionsByClinicianOut)
def sessions_by_clinician(request, filters: Query[DashboardFilters]):
    qs = _base_task_queryset(
        year=filters.year,
        quarter=filters.quarter,
        month=filters.month,
        contract_id=filters.contract_id,
        project_id=filters.project_id,
        borough_id=filters.borough_id,
        clinician_id=filters.clinician_id,
    )

    clinician_totals = defaultdict(int)
    for t in qs.select_related("staff"):
        name = t.staff.get_full_name() or t.staff.username
        clinician_totals[name] += 1

    items = sorted(
        [NamedValue(name=k, value=float(v)) for k, v in clinician_totals.items()],
        key=lambda x: x.value,
        reverse=True,
    )
    return SessionsByClinicianOut(items=items)


@router.get("/sessions-by-task-type/", response=SessionsByTaskTypeOut)
def sessions_by_task_type(request, filters: Query[DashboardFilters]):
    qs = _base_task_queryset(
        year=filters.year,
        quarter=filters.quarter,
        month=filters.month,
        contract_id=filters.contract_id,
        project_id=filters.project_id,
        borough_id=filters.borough_id,
        clinician_id=filters.clinician_id,
    )

    type_totals = defaultdict(int)
    for t in qs:
        label = dict(TaskRecord.TaskType.choices).get(t.task_type, t.task_type)
        type_totals[label] += 1

    items = sorted(
        [NamedValue(name=k, value=float(v)) for k, v in type_totals.items()],
        key=lambda x: x.value,
        reverse=True,
    )
    return SessionsByTaskTypeOut(items=items)


@router.get("/sessions-by-project/", response=SessionsByProjectOut)
def sessions_by_project(request, filters: Query[DashboardFilters]):
    qs = _base_task_queryset(
        year=filters.year,
        quarter=filters.quarter,
        month=filters.month,
        contract_id=filters.contract_id,
        borough_id=filters.borough_id,
        clinician_id=filters.clinician_id,
    )

    project_totals = defaultdict(int)
    project_ids_by_name = defaultdict(set)
    for t in qs.select_related("project"):
        project_totals[t.project.name] += 1
        project_ids_by_name[t.project.name].add(t.project_id)

    start, end = _date_range(filters.year, filters.quarter, filters.month)
    project_targets = _target_values_by_project(
        set().union(*project_ids_by_name.values()) if project_ids_by_name else set(),
        start,
        end,
    )

    items = sorted(
        [
            NamedValue(
                name=k,
                value=float(v),
                target=round(
                    sum(project_targets[project_id] for project_id in project_ids), 2
                )
                or None,
            )
            for k, v in project_totals.items()
            for project_ids in [project_ids_by_name[k]]
        ],
        key=lambda x: x.value,
        reverse=True,
    )
    return SessionsByProjectOut(items=items)


@router.get("/contracts-matrix/", response=ContractsMatrixOut)
def contracts_matrix(request, filters: Query[DashboardFilters]):
    """Return expandable contract rows with per-project drill-down."""
    start, end = _date_range(filters.year, filters.quarter, filters.month)

    # Determine which contracts have tasks in the period
    task_qs = _base_task_queryset(
        year=filters.year,
        quarter=filters.quarter,
        month=filters.month,
        project_id=filters.project_id,
        borough_id=filters.borough_id,
        clinician_id=filters.clinician_id,
    )

    contract_ids = set(
        task_qs.values_list("project__contract_id", flat=True).distinct()
    )
    contract_ids.discard(None)

    # Gather all relevant contracts + their projects
    contracts = Contract.objects.filter(id__in=contract_ids).prefetch_related(
        "projects", "projects__targets"
    )

    rows = []
    for contract in contracts:
        # Targets at contract level: sum of project targets
        contract_target_total = 0.0
        for project in contract.projects.all():  # ty: ignore[missing-attribute]  # reverse relation
            for target in project.targets.filter(
                start_date__lte=end, end_date__gte=start
            ):
                contract_target_total += float(target.target_value or 0)

        target_per_quarter = (
            contract_target_total / 4.0 if contract_target_total else 0.0
        )
        target_to_date = contract_target_total  # simplified

        # Sessions for this contract
        contract_tasks = task_qs.filter(project__contract=contract)
        contract_sessions = sum(
            _session_value(t.sessions_taken) for t in contract_tasks
        )

        # Per-project rows
        project_rows = []
        for project in contract.projects.all():  # ty: ignore[missing-attribute]  # reverse relation
            project_tasks = contract_tasks.filter(project=project)
            proj_sessions = sum(_session_value(t.sessions_taken) for t in project_tasks)
            proj_target = sum(
                float(t.target_value or 0)
                for t in project.targets.filter(
                    start_date__lte=end, end_date__gte=start
                )
            )
            project_rows.append(
                ContractMatrixProjectRow(
                    name=project.name,
                    target_per_quarter=round(proj_target / 4.0, 2)
                    if proj_target
                    else 0.0,
                    target_to_date=round(proj_target, 2),
                    sessions_delivered=round(proj_sessions, 2),
                )
            )

        rows.append(
            ContractMatrixRow(
                contract_name=contract.name,
                target_per_quarter=round(target_per_quarter, 2),
                target_to_date=round(target_to_date, 2),
                sessions_delivered=round(contract_sessions, 2),
                projects=project_rows,
            )
        )

    # Sort by sessions delivered descending
    rows.sort(key=lambda r: r.sessions_delivered, reverse=True)
    return ContractsMatrixOut(rows=rows)


@router.get("/filter-options/", response=DashboardFilterOptionsOut)
def filter_options(request):
    """Dropdown options for the dashboard filters.

    Clinicians are limited to users who actually have task records — those
    are the only values the clinician filter can meaningfully select on.
    """
    clinician_ids = set(
        TaskRecord.objects.values_list("staff_id", flat=True).distinct()
    )
    clinicians = User.objects.filter(id__in=clinician_ids).order_by(
        "first_name", "last_name", "username"
    )
    return DashboardFilterOptionsOut(
        boroughs=[
            IdName(id=b.id, name=b.name)
            for b in Borough.objects.order_by("ordering_value", "name")
        ],
        clinicians=[
            IdName(id=u.id, name=u.get_full_name() or u.username) for u in clinicians
        ],
    )
