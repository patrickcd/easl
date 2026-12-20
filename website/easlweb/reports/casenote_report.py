"""Generate a CaseNote record as a high-fidelity Word document.

Content is minimal Markdown written by non-technical users.  It is parsed
by cmarkgfm (a C-based CommonMark parser) into HTML, then rendered to docx
with a deliberately small, well-defined mapping:

  # Header 1  -> Heading 1
  ## Header 2 -> Heading 2
  ### Header 3 -> Heading 3
  **bold**    -> Bold run
  *italic*    -> Italic run
  - items     -> Bulleted list (nesting is flattened into indentation)
  1. items    -> Numbered list (numbering restarts at each <ol> level)

Anything outside this subset must degrade gracefully — never silently
drop text:

  #### - ###### headings -> bold paragraphs
  code (```/`code`)      -> monospace runs
  ![img](url)            -> "[image: alt]" placeholder
  links, <br>, <hr>      -> flattened to their text content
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

    P = "p"
    STRONG = "strong"
    EM = "em"
    B = "b"
    I = "i"
    UL = "ul"
    OL = "ol"
    LI = "li"
    PRE = "pre"
    CODE = "code"
    IMG = "img"
    BR = "br"


# HTML heading tags mapped to Word heading levels
_HEADING_LEVELS = {
    "h1": 1,
    "h2": 2,
    "h3": 3,
}

# Deeper headings have no place in the minimal Markdown subset; they are
# rendered as bold paragraphs so their text is never lost.
_DEGRADED_HEADINGS = ("h4", "h5", "h6")

# Heading text colour (EASL brand dark)
_HEADING_COLOR = RGBColor(0x20, 0x1F, 0x1E)


class _HtmlToDocx(HTMLParser):
    """Convert a fragment of HTML into docx paragraphs/runs.

    Supported subset: h1-h3, p, ul/ol/li, strong/b, em/i.  Everything
    else degrades gracefully instead of dropping text:

    - h4-h6 render as bold paragraphs
    - <pre>/<code> render in a monospace font
    - <img> alt text is preserved as an "[image: alt]" placeholder
    - <br> becomes a line break; <hr> and links flatten to their text

    List nesting is flattened via indentation.  Each <ol> level keeps its
    own numbering counter, and empty list items are skipped (loose lists
    wrap item text in <p>, which must not emit stray paragraphs).
    """

    def __init__(self, doc):
        super().__init__()
        self.doc = doc
        self._in_strong = False
        self._in_em = False
        self._in_code = False  # inline <code> or a <pre> block
        self._force_bold = False  # for degraded h4-h6 headings
        # Each entry is ["ul"|"ol", counter]; the counter is only used for
        # <ol> levels so numbering restarts correctly after nesting.
        self._list_stack: list[list] = []
        # Segments of the current list item: (text, bold, italic, mono).
        self._li_segments: list[tuple[str, bool, bool, bool]] | None = None
        self._current_para = None
        self._current_heading = None

    # -- public entry point -------------------------------------------------

    def feed_html(self, html_fragment: str):
        """Parse *html_fragment* and append rendered elements to *self.doc*."""
        self.feed(html_fragment)
        self.close()

    def close(self):
        # Flush any pending list item
        self._flush_li()
        super().close()

    # -- tag dispatch --------------------------------------------------------

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()

        if tag in _HEADING_LEVELS:
            self._flush_li()  # close any open list item
            level = _HEADING_LEVELS[tag]
            self._current_heading = self.doc.add_heading(level=level)

        elif tag in _DEGRADED_HEADINGS:
            self._flush_li()
            self._current_para = self.doc.add_paragraph()
            self._force_bold = True

        elif tag == _Tag.P:
            # Loose lists wrap item text in <p>; keep collecting into the
            # current list item instead of emitting a stray paragraph.
            if self._li_segments is None:
                self._flush_li()
                self._current_para = self.doc.add_paragraph()

        elif tag in (_Tag.UL, _Tag.OL):
            self._flush_li()
            self._list_stack.append([tag, 0])

        elif tag == _Tag.LI:
            self._flush_li()
            self._li_segments = []

        elif tag in (_Tag.STRONG, _Tag.B):
            self._in_strong = True

        elif tag in (_Tag.EM, _Tag.I):
            self._in_em = True

        elif tag == _Tag.PRE:
            self._flush_li()
            self._current_para = self.doc.add_paragraph()
            self._in_code = True

        elif tag == _Tag.CODE:
            self._in_code = True

    def handle_endtag(self, tag):
        tag = tag.lower()

        if tag in _HEADING_LEVELS:
            self._current_heading = None

        elif tag in _DEGRADED_HEADINGS:
            self._current_para = None
            self._force_bold = False

        elif tag == _Tag.P:
            if self._li_segments is None:
                self._current_para = None

        elif tag in (_Tag.UL, _Tag.OL):
            if self._list_stack and self._list_stack[-1][0] == tag:
                self._list_stack.pop()

        elif tag == _Tag.LI:
            self._flush_li()

        elif tag in (_Tag.STRONG, _Tag.B):
            self._in_strong = False

        elif tag in (_Tag.EM, _Tag.I):
            self._in_em = False

        elif tag == _Tag.PRE:
            self._current_para = None
            self._in_code = False

        elif tag == _Tag.CODE:
            self._in_code = False

    def handle_startendtag(self, tag, attrs):
        tag = tag.lower()

        if tag == _Tag.IMG:
            alt = next((v for k, v in attrs if k.lower() == "alt" and v), None)
            self._emit_segment(f"[image: {alt}]" if alt else "[image]", italic=True)

        elif tag == _Tag.BR:
            self._emit_segment("\n")

        # <hr> carries no content; nothing to preserve.

    def handle_data(self, data):
        if data:
            self._emit_segment(data)

    # -- helpers ------------------------------------------------------------

    def _emit_segment(self, text, italic=None):
        """Record *text* with the current inline formatting state.

        Inside a list item the segment is buffered so that each piece of
        text keeps its own formatting; otherwise a run is appended to the
        open paragraph or heading.
        """
        bold = self._in_strong or self._force_bold
        italic = self._in_em if italic is None else italic

        if self._li_segments is not None:
            self._li_segments.append((text, bold, italic, self._in_code))
            return

        target = self._current_heading or self._current_para
        if target is None:
            return

        # Always create a new run so nested inline formatting (bold, italic)
        # produces separate formatted runs instead of overwriting each other.
        run = target.add_run(text)
        if target is self._current_heading:
            run.font.color.rgb = _HEADING_COLOR
        self._apply_run_format(run, bold, italic)

    def _apply_run_format(self, run, bold, italic):
        """Apply inline formatting to a single run."""
        if bold:
            run.font.bold = True
        if italic:
            run.font.italic = True
        if self._in_code:
            run.font.name = "Courier New"
            run.font.size = Pt(10)

    def _flush_li(self):
        """Finalise the current list item segments into a paragraph."""
        segments = self._li_segments
        self._li_segments = None
        if not segments:
            return

        # Skip empty items (loose lists emit whitespace-only <li> data).
        if not "".join(text for text, *_ in segments).strip():
            return

        # Trim whitespace-only edges so items don't start or end with a
        # line break (loose lists pad item text with newlines).
        segments[0] = (segments[0][0].lstrip(), *segments[0][1:])
        segments[-1] = (segments[-1][0].rstrip(), *segments[-1][1:])

        p = self.doc.add_paragraph()
        p.paragraph_format.left_indent = Pt(len(self._list_stack) * 36)
        p.paragraph_format.space_after = Pt(2)

        # Bullet / numbering marker
        if self._list_stack:
            kind, counter = self._list_stack[-1]
            if kind == _Tag.UL:
                marker = "• "
            else:
                counter += 1
                self._list_stack[-1][1] = counter
                marker = f"{counter}. "
            run = p.add_run(marker)
            run.font.size = Pt(11)

        # Item text, one run per formatting segment
        for text, bold, italic, mono in segments:
            if not text:
                continue
            run = p.add_run(text)
            if bold:
                run.font.bold = True
            if italic:
                run.font.italic = True
            if mono:
                run.font.name = "Courier New"
                run.font.size = Pt(10)


def _html_to_docx_paragraphs(doc, html_content: str):
    """Render an HTML fragment (as produced by cmarkgfm) into *doc*."""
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

    attachments = case_note.attachments.all()  # ty: ignore[missing-attribute]  # reverse relation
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
