"""Generate a CaseNote record as a high-fidelity Word document.

Supports Markdown content with style mapping to official Word Styles:
  # Header 1  -> Heading 1
  ## Header 2 -> Heading 2
  ### Header 3 -> Heading 3
  **bold**    -> Bold run
  *italic*    -> Italic run
  - items     -> Bulleted list
  1. items    -> Numbered list

Markdown is parsed by cmarkgfm (a C-based CommonMark parser) into HTML,
then rendered to docx with proper Word paragraph styles.
"""

from html.parser import HTMLParser
from io import BytesIO

from cmarkgfm import markdown_to_html
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

from easlweb.models import CaseNote

# ---------------------------------------------------------------------------
# HTML → docx renderer
# ---------------------------------------------------------------------------


class _Tag:
    """Namespace for recognised HTML tag names."""

    H1 = "h1"
    H2 = "h2"
    H3 = "h3"
    P = "p"
    STRONG = "strong"
    EM = "em"
    B = "b"
    I = "i"
    UL = "ul"
    OL = "ol"
    LI = "li"
    HR = "hr"


# Map of heading levels to Word heading objects
_HEADING_LEVELS = {
    "h1": 1,
    "h2": 2,
    "h3": 3,
}

# Heading text colour (EASL brand dark)
_HEADING_COLOR = RGBColor(0x20, 0x1F, 0x1E)


class _HtmlToDocx(HTMLParser):
    """Convert a fragment of HTML into docx paragraphs/runs.

    Handles: h1-h3, p, strong, em, b, i, ul, ol, li, hr.  Everything else
    is treated as text.

    List nesting is tracked via a stack; each <ul>/<ol> pushes its tag and
    indent level onto the stack, and the corresponding </ul></ol> pops it.
    """

    def __init__(self, doc):
        super().__init__()
        self.doc = doc
        self._in_strong = False
        self._in_em = False
        self._list_stack: list[tuple[str, int]] = []  # (ul|ol, indent_level)
        self._current_li_text: list[str] | None = None
        self._current_para = None
        self._current_heading = None
        self._li_counter = 0

    # -- public entry point -------------------------------------------------

    def feed_html(self, html_fragment: str):
        """Parse *html_fragment* and append rendered elements to *self.doc*."""
        self.feed(html_fragment)
        self.close()

    def close(self):
        # Flush any pending list item
        self._flush_li()
        super().close()

    # -- structural elements ------------------------------------------------

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()

        if tag in _HEADING_LEVELS:
            self._flush_li()  # close any open list item
            level = _HEADING_LEVELS[tag]
            heading = self.doc.add_heading(level=level)
            if heading.runs:
                heading.runs[0].font.color.rgb = _HEADING_COLOR
            self._current_heading = heading  # store for text handler

        elif tag == _Tag.P:
            self._flush_li()
            self._current_para = self.doc.add_paragraph()

        elif tag == _Tag.UL:
            self._flush_li()
            self._list_stack.append((tag, len(self._list_stack)))

        elif tag == _Tag.OL:
            self._flush_li()
            self._list_stack.append((tag, len(self._list_stack)))
            self._li_counter = 0

        elif tag == _Tag.LI:
            self._flush_li()
            self._current_li_text = []

        elif tag in (_Tag.STRONG, _Tag.B):
            self._in_strong = True

        elif tag in (_Tag.EM, _Tag.I):
            self._in_em = True

    def handle_endtag(self, tag):
        tag = tag.lower()

        if tag in _HEADING_LEVELS:
            self._current_heading = None

        elif tag == _Tag.P:
            self._current_para = None

        elif tag in (_Tag.UL, _Tag.OL):
            if self._list_stack and self._list_stack[-1][0] == tag:
                self._list_stack.pop()
            self._flush_li()

        elif tag == _Tag.LI:
            self._flush_li()

        elif tag in (_Tag.STRONG, _Tag.B):
            self._in_strong = False

        elif tag in (_Tag.EM, _Tag.I):
            self._in_em = False

    def handle_data(self, data):
        if not data:
            return

        # Collect text inside list items
        if self._current_li_text is not None:
            self._current_li_text.append(data)
            return

        # Build runs with appropriate formatting
        target = self._current_heading or self._current_para
        if target is None:
            return

        # Always create a new run so nested inline formatting (bold, italic)
        # produces separate formatted runs instead of overwriting each other.
        run = target.add_run(data)
        self._apply_run_format(run)

    def handle_entityref(self, name):
        import html

        self.handle_data(html.unescape(f"&{name};"))

    def handle_charref(self, name):
        import html

        self.handle_data(html.unescape(f"&#x{name};"))

    # -- helpers ------------------------------------------------------------

    def _apply_run_format(self, run):
        """Apply accumulated inline formatting to a single run."""
        if self._in_strong:
            run.font.bold = True
        if self._in_em:
            run.font.italic = True

    def _flush_li(self):
        """Finalise the current list item text into a paragraph."""
        if not self._current_li_text:
            return
        text = "".join(self._current_li_text)
        self._current_li_text.clear()
        if not text:
            return

        p = self.doc.add_paragraph()

        # Determine indent
        indent = len(self._list_stack) * 36
        p.paragraph_format.left_indent = Pt(indent)
        p.paragraph_format.space_after = Pt(2)

        # Determine bullet / numbering
        if self._list_stack:
            tag, _ = self._list_stack[-1]
            if tag == _Tag.UL:
                run = p.add_run("• ")
                run.font.size = Pt(11)
            else:  # OL
                self._li_counter += 1
                run = p.add_run(f"{self._li_counter}. ")
                run.font.size = Pt(11)

        # Add the item text with formatting
        if p.runs:
            run = p.runs[-1]  # prepend bullet/number
            run2 = p.add_run(text)
            self._apply_run_format(run2)
        else:
            run = p.add_run(text)
            self._apply_run_format(run)


def _html_to_docx_paragraphs(doc, html_content: str):
    """Parse an HTML string and render each top-level block element as a
    docx paragraph/heading.

    cmarkgfm always wraps the output in a <p>...</p>, so we split on
    <p> boundaries to get individual paragraphs.  Headings, lists etc.
    are already at the top level when written correctly.
    """
    # cmarkgfm wraps everything in <p> tags for plain paragraphs, but
    # headings, lists, and blockquotes are their own top-level elements.
    # Strategy: feed the whole HTML to the parser; it dispatches correctly.
    parser = _HtmlToDocx(doc)
    parser.feed_html(html_content)


# ---------------------------------------------------------------------------
# Shared helpers (unchanged)
# ---------------------------------------------------------------------------


def _set_cell_shading(cell, fill_hex):
    """Apply background colour to a table cell."""
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls

    shading_xml = parse_xml(
        f'<w:shd {nsdecls("w")} w:fill="{fill_hex}" w:val="clear"/>'
    )
    cell._tc.get_or_add_tcPr().append(shading_xml)


def _format_bold(cell):
    """Make all text in a cell bold and set font size."""
    for paragraph in cell.paragraphs:
        for run in paragraph.runs:
            run.font.bold = True
            run.font.size = Pt(10)
        if not paragraph.runs:
            run = paragraph.add_run(paragraph.text or "")
            run.font.bold = True
            run.font.size = Pt(10)


def _add_metadata_table(doc, pairs):
    """Add a compact 4-column table alternating label/value pairs."""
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


def _build_context_line(case_note: CaseNote) -> str:
    """Build the context line: Client Name · Project Name"""
    parts = []
    clients = case_note.clients.all()
    if clients:
        names = [c.display_name for c in clients]
        parts.append(", ".join(names))
    if case_note.project:
        parts.append(case_note.project.name)
    return " · ".join(parts) if parts else ""


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def generate_casenote_document(case_note: CaseNote) -> BytesIO:
    """Generate a high-fidelity Word document for a CaseNote record.

    Features:
      - Enriched metadata header (Created, Last Updated, Author, Context)
      - cmarkgfm-powered Markdown→HTML→Word style mapping for content
      - Professional formatting with official Word styles
    """
    doc = Document()

    # --- Title ---
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = title.add_run("EASL Case Note")
    run.bold = True
    run.font.size = Pt(20)
    run.font.color.rgb = RGBColor(0x20, 0x1F, 0x1E)

    # --- Confidentiality notice ---
    subtitle = doc.add_paragraph()
    run = subtitle.add_run("Confidential — for authorised use only")
    run.font.size = Pt(10)
    run.font.italic = True
    run.font.color.rgb = RGBColor(0x80, 0x80, 0x80)

    doc.add_paragraph()  # spacer

    # --- Enriched metadata header block ---
    context_line = _build_context_line(case_note)
    header_pairs = [
        ("Created", case_note.timestamp.strftime("%d %b %Y, %H:%M")),
        (
            "Last Updated",
            case_note.last_updated_at.strftime("%d %b %Y, %H:%M")
            if case_note.last_updated_at
            else "N/A",
        ),
        ("Author", case_note.author.get_full_name() or case_note.author.username),
        ("Context", context_line),
    ]
    _add_metadata_table(doc, header_pairs)
    doc.add_paragraph()  # spacer

    # --- Collect extended metadata ---
    metadata = [
        ("Note ID", case_note.sqid),
        ("Category", case_note.get_category_display()),
    ]

    clients = case_note.clients.all()
    if clients:
        metadata.extend(
            [
                ("Clients", str(len(clients))),
            ]
        )

    if case_note.project:
        project = case_note.project
        contract = case_note.project.contract
        lead = case_note.project.lead_practitioner
        metadata.extend(
            [
                ("Project", project.name),
                ("Contract", contract.name if contract else ""),
                (
                    "Lead Practitioner",
                    lead.get_full_name() or lead.username if lead else "",
                ),
            ]
        )

    author = case_note.author
    metadata.extend(
        [
            ("User Type", author.get_user_type_display()),
            ("Email", author.email_address),
            ("Profession", author.profession or ""),
        ]
    )

    if case_note.task_record:
        tr = case_note.task_record
        metadata.extend(
            [
                ("Task Date", tr.date.strftime("%d/%m/%Y %H:%M")),
                ("Task Type", tr.get_task_type_display()),
                ("Interaction", tr.get_interaction_type_display()),
                ("Details", tr.details or ""),
                ("Sessions", tr.sessions_taken or ""),
            ]
        )

    # --- Summary table ---
    _add_metadata_table(doc, metadata)

    # --- Client(s) ---
    if clients:
        heading = doc.add_heading("Client(s)", level=2)
        for run in heading.runs:
            run.font.color.rgb = RGBColor(0x20, 0x1F, 0x1E)
        _add_client_table(doc, clients)

    # --- Content (Markdown-rendered via cmarkgfm) ---
    heading = doc.add_heading("Note Content", level=2)
    for run in heading.runs:
        run.font.color.rgb = RGBColor(0x20, 0x1F, 0x1E)

    if case_note.content:
        # Convert Markdown → HTML → docx with proper style mapping
        html_content = markdown_to_html(case_note.content)
        _html_to_docx_paragraphs(doc, html_content)
    else:
        p = doc.add_paragraph()
        run = p.add_run("(no content)")
        run.font.color.rgb = RGBColor(0x99, 0x99, 0x99)
        run.font.italic = True

    # --- Attachments ---
    heading = doc.add_heading("Attachments", level=2)
    for run in heading.runs:
        run.font.color.rgb = RGBColor(0x20, 0x1F, 0x1E)

    attachments = case_note.attachments.all()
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
            row_cells[2].text = (
                f"{att.size_bytes:,} bytes" if att.size_bytes else "(unknown)"
            )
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
