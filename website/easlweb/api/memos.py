"""Project Memo endpoints (issue #69).

A Memo records a meeting or other encounter on a project; case notes
taken during the encounter link back via CaseNote.memo. Visibility
follows the project rules: management and staff see all memos, external
clinicians only those of their assigned projects — and are read-only.
"""

from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from ninja import Router
from ninja.errors import HttpError

from easlweb.models import Memo, Project, User
from easlweb.reports.writeup_report import generate_writeup_document

from .schemas import MemoIn, MemoOut, MemoUpdate

router = Router()

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _memo_to_dict(memo: Memo) -> dict:
    return {
        "id": memo.id,
        "sqid": memo.sqid,
        "project": {"id": memo.project.id, "name": memo.project.name},
        "title": memo.title,
        "content": memo.content,
        "created_by": {
            "id": memo.created_by_id,
            "username": memo.created_by.username,
            "full_name": (memo.created_by.get_full_name() or memo.created_by.username),
        },
        "meeting_date": memo.meeting_date,
        "created_at": memo.created_at,
        "updated_by": (
            {
                "id": memo.updated_by_id,
                "username": memo.updated_by.username,
                "full_name": (
                    memo.updated_by.get_full_name() or memo.updated_by.username
                ),
            }
            if memo.updated_by is not None
            else None
        ),
        "updated_at": memo.updated_at,
        "case_notes": [
            {
                "id": note.id,
                "sqid": note.sqid,
                "timestamp": note.timestamp,
            }
            for note in memo.case_notes.all()  # ty: ignore[missing-attribute]  # reverse relation
        ],
    }


def _visible_memos(user):
    """Memos the user may see: management and staff see all; external
    clinicians only those of projects they are assigned to."""
    qs = Memo.objects.select_related(
        "project", "created_by", "updated_by"
    ).prefetch_related("case_notes")
    if user.user_type == User.UserType.EXTERNAL:
        qs = qs.filter(project__staff=user)
    return qs.distinct()


def _writable_memo(request, memo_id: str) -> Memo:
    """Memo the caller may edit: management and staff may edit any memo;
    external clinicians are read-only."""
    qs = (
        _visible_memos(request.auth)
        if request.auth.has_staff_access
        else Memo.objects.none()
    )
    return get_object_or_404(qs, sqid=memo_id)


@router.get("", response=list[MemoOut])
def list_memos(request, project_id: int | None = None):
    """All visible memos, newest first; optionally scoped to one project."""
    qs = _visible_memos(request.auth)
    if project_id is not None:
        qs = qs.filter(project_id=project_id)
    return [_memo_to_dict(m) for m in qs.all()]


@router.get("/{memo_id}/", response=MemoOut)
def get_memo(request, memo_id: str):
    memo = get_object_or_404(_visible_memos(request.auth), sqid=memo_id)
    return _memo_to_dict(memo)


@router.post("", response=MemoOut)
def create_memo(request, payload: MemoIn):
    if not request.auth.has_staff_access:
        raise HttpError(403, "External clinicians have read-only access.")
    project = get_object_or_404(Project, pk=payload.project_id)
    memo = Memo(
        project=project,
        title=payload.title,
        content=payload.content,
        meeting_date=payload.meeting_date,
        created_by=request.auth,
    )
    memo.save()
    memo.refresh_from_db()
    return _memo_to_dict(memo)


@router.patch("/{memo_id}/", response=MemoOut)
def update_memo(request, memo_id: str, payload: MemoUpdate):
    memo = _writable_memo(request, memo_id)
    memo.title = payload.title
    memo.content = payload.content
    # meeting_date is only applied when provided (issue #68): it is set at
    # creation and corrected by supplying a new date — a partial PATCH must
    # never wipe it.
    if payload.meeting_date is not None:
        memo.meeting_date = payload.meeting_date
    if payload.project_id is not None and payload.project_id != memo.project_id:
        memo.project = get_object_or_404(Project, pk=payload.project_id)
    memo.save(updated_by=request.auth)
    memo.refresh_from_db()
    return _memo_to_dict(memo)


@router.get("/{memo_id}/export/")
def export_memo(request, memo_id: str):
    """Download the meeting write-up as a Word document (docx attachment).

    Read access matches the memo detail endpoint: management and staff see
    all memos, external clinicians those of their assigned projects. The
    combined document carries the memo plus every linked case note in full
    (issue #68).
    """
    memo = get_object_or_404(_visible_memos(request.auth), sqid=memo_id)
    buf = generate_writeup_document(memo)
    date = memo.meeting_date or memo.created_at.date()
    filename = f"WriteUp_{slugify(memo.project.name)}_{date.isoformat()}.docx"
    return FileResponse(
        buf, as_attachment=True, filename=filename, content_type=DOCX_MIME
    )


@router.delete("/{memo_id}/", response=MemoOut)
def delete_memo(request, memo_id: str):
    # Same gate as PATCH: external clinicians are read-only, and they get
    # a 404 (not 403) so writable state is never disclosed.
    memo = _writable_memo(request, memo_id)
    data = _memo_to_dict(memo)
    memo.delete()  # CaseNote.memo is SET_NULL: linked notes survive, unlinked.
    return data
