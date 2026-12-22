"""Generate the meeting write-up Word document for a Memo (issue #68).

The write-up is the document sent to the contracting body, so it combines
the memo (title, attendees and other free-text meeting information) with
every case note linked to it, each appearing in full under its client's
name — mirroring today's practice of one Word file with a header block
per client.

Content is the same minimal Markdown subset used by case notes; it is
rendered by the shared cmarkgfm → HTML → docx renderer from
casenote_report, so what staff type in the rich-text editor is exactly
what appears in the document.

Both dates are printed, as they are different concepts (issue #68):
"Meeting" is the user-set meeting_date, "Written up" the audit date
(CaseNote.timestamp / Memo.created_at).
"""

from io import BytesIO

from cmarkgfm import markdown_to_html
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

from easlweb.models import Memo
from easlweb.reports.casenote_report import (
    _HEADING_COLOR,
    _add_metadata_table,
    _html_to_docx_paragraphs,
)

_MUTED = RGBColor(0x80, 0x80, 0x80)
_EMPTY = RGBColor(0x99, 0x99, 0x99)


def _add_section_heading(doc, text: str):
    heading = doc.add_heading(text, level=2)
    for run in heading.runs:
        run.font.color.rgb = _HEADING_COLOR


def _add_empty_placeholder(doc, text: str):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.font.color.rgb = _EMPTY
    run.font.italic = True


def _format_date(value) -> str:
    return value.strftime("%d %b %Y") if value else ""


def _add_note_section(doc, note) -> None:
    """One linked case note in full, under a heading with the client name."""
    heading = doc.add_heading(
        note.client.display_name if note.client else "Case note",
        level=3,
    )
    for run in heading.runs:
        run.font.color.rgb = _HEADING_COLOR

    meta = doc.add_paragraph()
    meta_run = meta.add_run(
        " · ".join(
            part
            for part in (
                f"Author: {note.author.get_full_name() or note.author.username}",
                f"Meeting: {_format_date(note.meeting_date)}",
                f"Written up: {_format_date(note.timestamp)}",
            )
            if part
        )
    )
    meta_run.font.size = Pt(9)
    meta_run.font.italic = True
    meta_run.font.color.rgb = _MUTED

    if note.content.strip():
        _html_to_docx_paragraphs(doc, _markdown(note.content))
    else:
        _add_empty_placeholder(doc, "(no content)")


def _markdown(content: str):
    return markdown_to_html(content)


def generate_writeup_document(memo: Memo) -> BytesIO:
    """Generate the combined meeting write-up Word document for a Memo.

    Layout: memo title + metadata header (both dates, author, project),
    the memo content, then every linked case note in full under its
    client's name.
    """
    doc = Document()

    # --- Title ---
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = title.add_run(memo.title or "Meeting write-up")
    run.bold = True
    run.font.size = Pt(20)
    run.font.color.rgb = _HEADING_COLOR

    # --- Confidentiality notice (consistent with the case note report) ---
    subtitle = doc.add_paragraph()
    run = subtitle.add_run("Confidential — for authorised use only")
    run.font.size = Pt(10)
    run.font.italic = True
    run.font.color.rgb = _MUTED

    doc.add_paragraph()  # spacer

    # --- Metadata header: both dates, author, project ---
    pairs = [
        (
            "Meeting",
            _format_date(memo.meeting_date) or "(not set)",
        ),
        ("Written up", _format_date(memo.created_at)),
        ("Author", memo.created_by.get_full_name() or memo.created_by.username),
        ("Project", memo.project.name),
    ]
    contract = memo.project.contract
    if contract:
        pairs.append(("Contract", contract.name))
    _add_metadata_table(doc, pairs)
    doc.add_paragraph()  # spacer

    # --- Memo content ---
    _add_section_heading(doc, "Memo")
    if memo.content.strip():
        _html_to_docx_paragraphs(doc, _markdown(memo.content))
    else:
        _add_empty_placeholder(doc, "(no content)")

    # --- Linked case notes, in full ---
    _add_section_heading(doc, "Case notes")
    # Only notes of the memo's own project: the API does not force
    # memo/project consistency, and the export inherits the memo's
    # project-scoped visibility — a cross-project (or unattached) link must
    # not leak another project's content into a document meant for this
    # project's contracting body.
    notes = list(
        memo.case_notes.all()  # ty: ignore[missing-attribute]  # reverse relation
        .filter(project_id=memo.project_id)
        .select_related("client", "author")
        .order_by("timestamp", "id")
    )
    if not notes:
        _add_empty_placeholder(doc, "(no case notes linked to this memo yet)")
    for note in notes:
        _add_note_section(doc, note)

    buf = BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf
