"""Generate borough monitoring reports as Word documents."""

from collections import defaultdict
from datetime import date
from io import BytesIO

from docx import Document
from docx.shared import Pt, RGBColor

from easlweb.models import Contract, Target, TaskRecord

# Map task types to the report's three input categories.
TASK_TYPE_TO_CATEGORY = {
    TaskRecord.TaskType.REFLECTIVE: "Reflective Practice input",
    TaskRecord.TaskType.OT_SUPERVISION: "Senior Practitioner input",
    TaskRecord.TaskType.TRAINING_DELIVERY: "Senior Practitioner input",
    TaskRecord.TaskType.TRAINING_PREP: "Senior Practitioner input",
    TaskRecord.TaskType.POST_INCIDENT: "Senior Practitioner input",
    TaskRecord.TaskType.OTHER: "Management oversight",
}

# Map task type value → display name used in the detail table.
TASK_TYPE_DISPLAY = {
    "REFLECTIVE": "Reflective Practice",
    "OT_SUP": "OT Supervision",
    "TRAIN_DEL": "Training Delivery",
    "TRAIN_PREP": "Training Preparation",
    "POST_INC": "Post Incident Support",
    "OTHER": "Other Meetings/ Sessions (please specify)",
}

# Map interaction type → display name.
INTERACTION_DISPLAY = {
    "F2F": "Face to face",
    "TEL": "Telephone",
    "ONL": "Online",
}


def _set_cell_shading(cell, fill_hex):
    """Apply background colour to a table cell."""
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls

    shading_xml = parse_xml(
        f'<w:shd {nsdecls("w")} w:fill="{fill_hex}" w:val="clear"/>'
    )
    cell._tc.get_or_add_tcPr().append(shading_xml)


def _format_bold(cell):
    for paragraph in cell.paragraphs:
        for run in paragraph.runs:
            run.font.bold = True
        if not paragraph.runs:
            run = paragraph.add_run(paragraph.text or "")
            run.font.bold = True


def generate_contract_report(
    contract: Contract, period_start: date, period_end: date
) -> BytesIO:
    """Create a Monitoring Report docx for a single contract."""
    projects = list(contract.projects.all().order_by("name"))  # ty: ignore[missing-attribute]  # reverse relation
    doc = Document()

    # --- Title ---
    title = doc.add_paragraph()
    run = title.add_run(f"Monitoring Report for EASL Input to {contract.name}")
    run.bold = True
    run.font.size = Pt(16)
    run.font.color.rgb = RGBColor(0x20, 0x1F, 0x1E)

    # --- Subtitle ---
    q_num = (period_start.month - 1) // 3 + 1
    subtitle_text = (
        f"Q{q_num} {period_start.strftime('%b')} - {period_end.strftime('%b')} "
        f"{period_start.year}"
    )
    subtitle = doc.add_paragraph()
    run = subtitle.add_run(subtitle_text)
    run.font.size = Pt(14)
    run.font.color.rgb = RGBColor(0x20, 0x1F, 0x1E)

    doc.add_paragraph()

    # --- Narrative ---
    project_names = ", ".join(p.name for p in projects) if projects else "no projects"
    narrative = (
        f"EASL input has been tracked for {contract.name} during Q{q_num}. "
        f"This contract covers the following projects: {project_names}. "
        "Please review the breakdown below."
    )
    doc.add_paragraph(narrative)
    doc.add_paragraph()

    # --- Fetch tasks (across all projects in the contract) ---
    tasks = (
        TaskRecord.objects.filter(
            project__contract=contract,
            date__date__gte=period_start,
            date__date__lte=period_end,
            sessions_taken__isnull=False,
        )
        .exclude(sessions_taken="")
        .exclude(sessions_taken="0")
        .select_related("staff")
        .prefetch_related("clients")
        .order_by("date")
    )

    # --- Table 0: Quarterly Summary ---
    doc.add_paragraph("Details of input:")

    total_sessions = sum(float(t.sessions_taken or 0) for t in tasks)
    doc.add_paragraph(
        f"Below is the Q{q_num} breakdown of {total_sessions:g} half day sessions "
        "plus management oversight:"
    )
    doc.add_paragraph()

    # Build category totals
    category_totals = defaultdict(float)
    for t in tasks:
        cat = TASK_TYPE_TO_CATEGORY.get(t.task_type, "Senior Practitioner input")
        category_totals[cat] += float(t.sessions_taken or 0)

    # Try to pull annual targets from the Target model. Targets are defined
    # per project, so sum them across all projects in the contract.
    annual_targets = {
        "Reflective Practice input": 24,
        "Senior Practitioner input": 20,
        "Management oversight": 4,
    }
    contract_targets = Target.objects.filter(
        project__contract=contract,
        start_date__year__lte=period_start.year,
        end_date__year__gte=period_start.year,
    )
    for target in contract_targets:
        name_lower = target.name.lower()
        if "reflective" in name_lower:
            key = "Reflective Practice input"
        elif "senior" in name_lower or "practitioner" in name_lower:
            key = "Senior Practitioner input"
        elif "management" in name_lower or "oversight" in name_lower:
            key = "Management oversight"
        else:
            continue
        annual_targets[key] = annual_targets.get(key, 0) + float(target.target_value)

    headers = [
        "Input",
        "Annual Target",
        "Target Sessions per qtr",
        f"April – June {period_start.year}",
        f"July – Sept {period_start.year}",
        f"Oct – Dec {period_start.year}",
        f"Jan – March {period_start.year + 1}",
        "Total",
    ]
    quarter_col_map = {1: 6, 2: 3, 3: 4, 4: 5}
    active_col = quarter_col_map.get(q_num, 4)

    table0 = doc.add_table(rows=1, cols=8)
    table0.style = "Table Grid"
    hdr_cells = table0.rows[0].cells
    for i, text in enumerate(headers):
        hdr_cells[i].text = text
        _set_cell_shading(hdr_cells[i], "D9D9D9")
        _format_bold(hdr_cells[i])

    categories = [
        "Reflective Practice input",
        "Senior Practitioner input",
        "Management oversight",
    ]
    grand_total = 0.0
    for cat in categories:
        row_cells = table0.add_row().cells
        row_cells[0].text = cat
        annual = annual_targets.get(cat, 0)
        row_cells[1].text = str(int(annual)) if annual else ""
        row_cells[2].text = str(annual / 4) if annual else ""
        actual = category_totals.get(cat, 0)
        row_cells[active_col].text = str(actual) if actual else ""
        row_cells[7].text = str(actual) if actual else ""
        grand_total += actual

    total_cells = table0.add_row().cells
    total_cells[0].text = "Total"
    total_annual = sum(annual_targets.values())
    total_cells[1].text = str(int(total_annual)) if total_annual else ""
    total_cells[2].text = str(total_annual / 4) if total_annual else ""
    total_cells[active_col].text = str(grand_total) if grand_total else ""
    total_cells[7].text = str(grand_total) if grand_total else ""
    for cell in total_cells:
        _format_bold(cell)

    doc.add_paragraph()

    # --- Table 1: Session Details ---
    detail_headers = [
        "Clinician",
        "Session",
        "Date",
        "Method",
        "Task",
        "Client Initials",
        "Task Details",
    ]
    table1 = doc.add_table(rows=1, cols=7)
    table1.style = "Table Grid"
    hdr_cells = table1.rows[0].cells
    for i, text in enumerate(detail_headers):
        hdr_cells[i].text = text
        _set_cell_shading(hdr_cells[i], "D9D9D9")
        _format_bold(hdr_cells[i])

    detail_total = 0.0
    for t in tasks:
        row_cells = table1.add_row().cells
        row_cells[0].text = t.staff.get_full_name() or t.staff.username
        session_val = float(t.sessions_taken or 0)
        row_cells[1].text = str(session_val) if session_val else ""
        row_cells[2].text = t.date.strftime("%d/%m/%Y")
        row_cells[3].text = INTERACTION_DISPLAY.get(
            t.interaction_type, t.interaction_type
        )
        row_cells[4].text = TASK_TYPE_DISPLAY.get(t.task_type, t.task_type)

        clients = list(t.clients.all())
        if clients:
            parts = []
            for c in clients:
                init = f"{(c.first_name or '')[:1]}{(c.last_name or '')[:1]}".upper()
                if init:
                    parts.append(init)
            initials = ", ".join(parts) if parts else ""
        else:
            initials = ""
        row_cells[5].text = initials

        row_cells[6].text = t.details or ""
        detail_total += session_val

    total_row = table1.add_row().cells
    total_row[0].text = "Total"
    total_row[1].text = str(detail_total) if detail_total else ""
    for cell in total_row:
        _format_bold(cell)

    buf = BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf
