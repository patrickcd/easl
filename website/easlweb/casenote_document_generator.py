"""Generate a CaseNote record as a Word document."""

from datetime import date
from io import BytesIO

from docx import Document
from docx.shared import Pt, RGBColor

from easlweb.models import CaseNote


def _set_cell_shading(cell, fill_hex):
    """Apply background colour to a table cell."""
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls

    shading_xml = parse_xml(
        f'<w:shd {nsdecls("w")} w:fill="{fill_hex}" w:val="clear"/>'
    )
    cell._tc.get_or_add_tcPr().append(shading_xml)


def _format_bold(cell):
    """Make all text in a cell bold."""
    for paragraph in cell.paragraphs:
        for run in paragraph.runs:
            run.font.bold = True
        if not paragraph.runs:
            run = paragraph.add_run(paragraph.text or "")
            run.font.bold = True


def _add_heading(doc, text, level=1):
    """Add a styled heading."""
    heading = doc.add_heading(text, level=level)
    for run in heading.runs:
        run.font.color.rgb = RGBColor(0x20, 0x1F, 0x1E)
    return heading


def _add_metadata_table(doc, pairs):
    """Add a compact 4-column table alternating label/value pairs.

    Each row holds two label–value pairs: | Label | Value | Label | Value |
    """
    if not pairs:
        return

    table = doc.add_table(rows=0, cols=4)
    table.style = "Table Grid"

    it = iter(pairs)
    for label, value in it:
        row = table.add_row().cells
        row[0].text = label
        _format_bold(row[0])
        row[1].text = value if value else ""
        next_label, next_value = next(it, (None, None))
        if next_label:
            row[2].text = next_label
            _format_bold(row[2])
            row[3].text = next_value if next_value else ""


def _add_client_table(doc, clients):
    """Add a compact 3-column client summary table."""
    table = doc.add_table(rows=0, cols=3)
    table.style = "Table Grid"
    hdr = table.add_row().cells
    for i, text in enumerate(["First Name", "Last Name", "Alias"]):
        hdr[i].text = text
        _set_cell_shading(hdr[i], "D9D9D9")
        _format_bold(hdr[i])

    for client in clients:
        row = table.add_row().cells
        row[0].text = client.first_name or ""
        row[1].text = client.last_name or ""
        row[2].text = client.alias or ""


def generate_casenote_document(case_note: CaseNote) -> BytesIO:
    """Generate a Word document for a CaseNote record."""
    doc = Document()

    # --- Title ---
    title = doc.add_paragraph()
    run = title.add_run("EASL Case Note")
    run.bold = True
    run.font.size = Pt(18)
    run.font.color.rgb = RGBColor(0x20, 0x1F, 0x1E)

    subtitle = doc.add_paragraph()
    run = subtitle.add_run("Confidential — for authorised use only")
    run.font.size = Pt(10)
    run.font.italic = True
    run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)

    doc.add_paragraph()

    # --- Collect all metadata pairs ---
    metadata = [
        ("Note ID", str(case_note.pk)),
        ("Timestamp", case_note.timestamp.strftime("%d/%m/%Y %H:%M")),
        ("Category", case_note.get_category_display()),
    ]

    clients = case_note.clients.all()
    if clients:
        metadata.extend([
            ("Clients", str(len(clients))),
        ])

    if case_note.project:
        project = case_note.project
        contract = case_note.project.contract
        lead = case_note.project.lead_practitioner
        metadata.extend([
            ("Project", project.name),
            ("Contract", contract.name if contract else ""),
            ("Lead Practitioner", lead.get_full_name() or lead.username if lead else ""),
        ])

    author = case_note.author
    metadata.extend([
        ("Author", author.get_full_name() or author.username),
        ("User Type", author.get_user_type_display()),
        ("Email", author.email_address),
        ("Profession", author.profession or ""),
    ])

    if case_note.task_record:
        tr = case_note.task_record
        metadata.extend([
            ("Task Date", tr.date.strftime("%d/%m/%Y %H:%M")),
            ("Task Type", tr.get_task_type_display()),
            ("Interaction", tr.get_interaction_type_display()),
            ("Details", tr.details or ""),
            ("Sessions", tr.sessions_taken or ""),
        ])

    _add_heading(doc, "Summary", level=2)
    _add_metadata_table(doc, metadata)

    # --- Client(s) ---
    if clients:
        _add_heading(doc, "Client(s)", level=2)
        _add_client_table(doc, clients)

    # --- Content ---
    _add_heading(doc, "Note Content", level=2)
    content_p = doc.add_paragraph(case_note.content)
    content_p.style.font.size = Pt(11)

    # --- Attachments ---
    attachments = case_note.attachments.all()
    _add_heading(doc, "Attachments", level=2)
    if attachments:
        table = doc.add_table(rows=1, cols=4)
        table.style = "Table Grid"
        hdr_cells = table.rows[0].cells
        for i, text in enumerate(["Filename", "Description", "Size", "Uploaded"]):
            hdr_cells[i].text = text
            _set_cell_shading(hdr_cells[i], "D9D9D9")
            _format_bold(hdr_cells[i])

        for att in attachments:
            row_cells = table.add_row().cells
            row_cells[0].text = att.original_filename
            row_cells[1].text = att.description or "(none)"
            row_cells[2].text = f"{att.size_bytes:,} bytes" if att.size_bytes else "(unknown)"
            row_cells[3].text = att.uploaded_at.strftime("%d/%m/%Y %H:%M")
    else:
        p = doc.add_paragraph()
        run = p.add_run("(no attachments)")
        run.font.color.rgb = RGBColor(0x99, 0x99, 0x99)
        run.font.italic = True

    buf = BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf
