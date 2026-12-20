"""Tests for the CaseNote document generator using cmarkgfm."""

from io import BytesIO

import pytest
from cmarkgfm import markdown_to_html
from django.contrib.auth import get_user_model
from django.utils import timezone
from docx import Document
from easlweb.models import CaseNote
from easlweb.reports.casenote_report import (
    _add_metadata_table,
    _build_context_line,
    _format_bold,
    _html_to_docx_paragraphs,
    generate_casenote_document,
)

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# Unit tests: _add_metadata_table
# ---------------------------------------------------------------------------


def test_add_metadata_table_empty_pairs():
    """Should not add any table when pairs is empty."""
    doc = Document()
    _add_metadata_table(doc, [])
    assert len(doc.tables) == 0


def test_add_metadata_table_single_pair():
    """Should add a table with one label/value row."""
    doc = Document()
    _add_metadata_table(doc, [("Label", "Value")])
    assert len(doc.tables) == 1
    table = doc.tables[0]
    assert len(table.rows) == 1
    assert table.rows[0].cells[0].text == "Label"
    assert table.rows[0].cells[1].text == "Value"


def test_add_metadata_table_multiple_pairs():
    """Should add a table with label/value pairs in two columns."""
    doc = Document()
    _add_metadata_table(
        doc,
        [
            ("Label1", "Value1"),
            ("Label2", "Value2"),
        ],
    )
    table = doc.tables[0]
    assert len(table.rows) == 1
    assert len(table.columns) == 4
    assert table.rows[0].cells[0].text == "Label1"
    assert table.rows[0].cells[1].text == "Value1"
    assert table.rows[0].cells[2].text == "Label2"
    assert table.rows[0].cells[3].text == "Value2"


def test_add_metadata_table_odd_number_of_pairs():
    """Should handle odd number of pairs (last value is empty)."""
    doc = Document()
    _add_metadata_table(
        doc,
        [
            ("Label1", "Value1"),
            ("Label2", "Value2"),
            ("Label3", "Value3"),
        ],
    )
    table = doc.tables[0]
    assert len(table.rows) == 2  # (L1,V1) + (L2,V2) + (L3,empty)


# ---------------------------------------------------------------------------
# Unit tests: _build_context_line
# ---------------------------------------------------------------------------


def test_build_context_line_no_clients_no_project(case_note):
    case_note.project = None
    case_note.clients.clear()
    case_note.save()
    assert _build_context_line(case_note) == ""


def test_build_context_line_clients_only(case_note):
    case_note.project = None
    case_note.save()
    assert _build_context_line(case_note) == "John Doe (aka JD)"


def test_build_context_line_project_only(case_note):
    case_note.clients.clear()
    case_note.save()
    assert _build_context_line(case_note) == "Street Outreach Service"


def test_build_context_line_clients_and_project(case_note):
    assert "John Doe (aka JD)" in _build_context_line(case_note)
    assert "Street Outreach Service" in _build_context_line(case_note)
    assert " · " in _build_context_line(case_note)


# ---------------------------------------------------------------------------
# Unit tests: _format_bold
# ---------------------------------------------------------------------------


def test_format_bold_existing_runs():
    doc = Document()
    table = doc.add_table(rows=1, cols=1)
    cell = table.cell(0, 0)
    cell.text = "Test"
    _format_bold(cell)
    # Check that runs are bold
    for paragraph in cell.paragraphs:
        for run in paragraph.runs:
            assert run.font.bold is True


def test_format_bold_no_runs():
    doc = Document()
    table = doc.add_table(rows=1, cols=1)
    cell = table.cell(0, 0)
    _format_bold(cell)
    assert len(cell.paragraphs[0].runs) == 1
    assert cell.paragraphs[0].runs[0].font.bold is True


# ---------------------------------------------------------------------------
# Unit tests: HTML → docx rendering (cmarkgfm integration)
# ---------------------------------------------------------------------------


def test_html_to_docx_heading_h1():
    """H1 headings should be rendered as Heading 1 style."""
    doc = Document()
    html = markdown_to_html("# Header 1")
    _html_to_docx_paragraphs(doc, html)

    assert len(doc.paragraphs) >= 1
    style = doc.paragraphs[0].style
    assert style is not None and style.name == "Heading 1"


def test_html_to_docx_heading_h2():
    """H2 headings should be rendered as Heading 2 style."""
    doc = Document()
    html = markdown_to_html("## Header 2")
    _html_to_docx_paragraphs(doc, html)

    assert len(doc.paragraphs) >= 1
    style = doc.paragraphs[0].style
    assert style is not None and style.name == "Heading 2"


def test_html_to_docx_bold_text():
    """Bold text should have font.bold=True."""
    doc = Document()
    html = markdown_to_html("**bold text**")
    _html_to_docx_paragraphs(doc, html)

    # Find the paragraph with the bold text
    para = next(p for p in doc.paragraphs if "bold text" in p.text)
    bold_runs = [r for r in para.runs if r.font.bold]
    assert len(bold_runs) > 0


def test_html_to_docx_italic_text():
    """Italic text should have font.italic=True."""
    doc = Document()
    html = markdown_to_html("*italic text*")
    _html_to_docx_paragraphs(doc, html)

    para = next(p for p in doc.paragraphs if "italic text" in p.text)
    italic_runs = [r for r in para.runs if r.font.italic]
    assert len(italic_runs) > 0


def test_html_to_docx_unordered_list():
    """Unordered lists should have bullet points."""
    doc = Document()
    html = markdown_to_html("- Item 1\n- Item 2")
    _html_to_docx_paragraphs(doc, html)

    # Should have multiple paragraphs (list items)
    assert len(doc.paragraphs) >= 2


def test_html_to_docx_ordered_list():
    """Ordered lists should be rendered with numbering."""
    doc = Document()
    html = markdown_to_html("1. First\n2. Second")
    _html_to_docx_paragraphs(doc, html)

    assert len(doc.paragraphs) >= 2
    # Check for numbering in the text
    list_paras = [
        p
        for p in doc.paragraphs
        if p.text and ("1." in p.text or "First" in p.text or "Second" in p.text)
    ]
    assert len(list_paras) >= 2


def test_html_to_docx_degraded_headings_preserved():
    """h4-h6 must degrade to bold paragraphs, never drop text."""
    doc = Document()
    html = markdown_to_html("#### Header Four")
    _html_to_docx_paragraphs(doc, html)

    paras = [p for p in doc.paragraphs if "Header Four" in p.text]
    assert len(paras) == 1
    assert any(run.font.bold for run in paras[0].runs)


def test_html_to_docx_code_block_preserved():
    """Fenced code blocks must keep their content, in monospace."""
    doc = Document()
    html = markdown_to_html("```\ncode line\n```")
    _html_to_docx_paragraphs(doc, html)

    paras = [p for p in doc.paragraphs if "code line" in p.text]
    assert len(paras) == 1
    assert any(run.font.name == "Courier New" for run in paras[0].runs)


def test_html_to_docx_inline_code_monospace():
    doc = Document()
    html = markdown_to_html("Run `npm start` now")
    _html_to_docx_paragraphs(doc, html)

    para = next(p for p in doc.paragraphs if "npm start" in p.text)
    mono = [r for r in para.runs if r.font.name == "Courier New"]
    assert mono and mono[0].text == "npm start"


def test_html_to_docx_nested_ol_numbering():
    """Nested ordered lists must number per level with no empty items."""
    doc = Document()
    md = "1. one\n2. two\n   1. inner-a\n   2. inner-b\n3. three"
    html = markdown_to_html(md)
    _html_to_docx_paragraphs(doc, html)

    texts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    assert texts == ["1. one", "2. two", "1. inner-a", "2. inner-b", "3. three"]


def test_html_to_docx_loose_list_no_empty_items():
    """Loose lists (blank line between items) must not emit empty bullets."""
    doc = Document()
    html = markdown_to_html("- item one\n\n- item two")
    _html_to_docx_paragraphs(doc, html)

    texts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    assert texts == ["• item one", "• item two"]


def test_html_to_docx_list_item_mixed_formatting():
    """Formatting inside a list item must be kept per-run."""
    doc = Document()
    html = markdown_to_html("- start **bold** end")
    _html_to_docx_paragraphs(doc, html)

    para = doc.paragraphs[0]
    bold_runs = [r for r in para.runs if r.font.bold and r.text.strip()]
    assert bold_runs and bold_runs[0].text == "bold"
    assert any("start" in r.text and not r.font.bold for r in para.runs)


def test_html_to_docx_image_alt_text_preserved():
    """Images must degrade to an alt-text placeholder, not vanish."""
    doc = Document()
    html = markdown_to_html("![chart](https://example.com/c.png)")
    _html_to_docx_paragraphs(doc, html)

    assert any("[image: chart]" in p.text for p in doc.paragraphs)


def test_html_to_docx_complex_markdown():
    """Complex markdown with mixed elements should render correctly."""
    md = """# Assessment Notes

## Patient Overview

The patient presented with **anxiety** and *depressive symptoms*.

- Session 1: Initial intake
- Session 2: CBT techniques introduced
- Session 3: Follow-up

1. First step
2. Second step
3. Final step
"""
    doc = Document()
    html = markdown_to_html(md)
    _html_to_docx_paragraphs(doc, html)

    # Should have multiple paragraphs
    assert len(doc.paragraphs) >= 9
    # Check for heading styles
    heading_paras = [
        p
        for p in doc.paragraphs
        if p.style is not None and p.style.name.startswith("Heading")
    ]
    assert len(heading_paras) >= 2
    # Check for bold text
    bold_paras = [p for p in doc.paragraphs if "anxiety" in p.text]
    assert len(bold_paras) >= 1
    # Check for italic text
    italic_paras = [p for p in doc.paragraphs if "depressive symptoms" in p.text]
    assert len(italic_paras) >= 1


# ---------------------------------------------------------------------------
# Integration tests: generate_casenote_document
# ---------------------------------------------------------------------------


def test_generate_document_basic(case_note):
    """Should generate a valid docx document."""
    buf = generate_casenote_document(case_note)
    assert isinstance(buf, BytesIO)
    assert buf.tell() == 0

    # Verify it's a valid docx by loading it
    doc = Document(buf)
    assert len(doc.paragraphs) >= 1


def test_generate_document_contains_title(case_note):
    """Document should contain the EASL Case Note title."""
    buf = generate_casenote_document(case_note)
    doc = Document(buf)

    title_paras = [p for p in doc.paragraphs if "EASL Case Note" in p.text]
    assert len(title_paras) >= 1


def test_generate_document_contains_metadata(case_note):
    """Document should contain metadata header with Created, Author, Context."""
    buf = generate_casenote_document(case_note)
    doc = Document(buf)

    # Check for metadata table
    assert len(doc.tables) >= 1

    # Check for metadata content (in tables and paragraphs)
    table_text = "".join(
        cell.text for table in doc.tables for row in table.rows for cell in row.cells
    )
    paragraph_text = "\n".join([p.text for p in doc.paragraphs])
    full_text = table_text + paragraph_text
    assert "Created" in full_text or "Author" in full_text


def test_generate_document_contains_content(case_note):
    """Document should contain the markdown-rendered content."""
    buf = generate_casenote_document(case_note)
    doc = Document(buf)

    # Check that content paragraphs are present
    content_paras = [p for p in doc.paragraphs if p.text and "Assessment" in p.text]
    assert len(content_paras) >= 1


def test_generate_document_contains_client_info(case_note):
    """Document should contain client information."""
    buf = generate_casenote_document(case_note)
    doc = Document(buf)

    # Check for client table
    assert len(doc.tables) >= 2  # metadata table + client table


def test_generate_document_with_attachments(case_note_attachment):
    """Document should contain attachment information when present."""
    buf = generate_casenote_document(case_note_attachment.case_note)
    doc = Document(buf)

    # Should have attachment table
    attachment_tables = [t for t in doc.tables if "Filename" in t.rows[0].cells[0].text]
    assert len(attachment_tables) >= 1


def test_generate_document_with_task_record(task_record, user, project):
    """Document should include task record information."""
    cn = CaseNote.objects.create(
        project=project,
        author=user,
        task_record=task_record,
        category=CaseNote.NoteCategory.GENERAL,
        content="Test content",
    )
    buf = generate_casenote_document(cn)
    doc = Document(buf)

    # Check for task-related metadata (in both paragraphs and tables)
    full_text = "\n".join([p.text for p in doc.paragraphs])
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                full_text += "\n" + cell.text
    assert "Task" in full_text or "Reflective" in full_text


def test_generate_document_with_updated_metadata(case_note, user):
    """Document should reflect last_updated_at and last_updated_by."""
    case_note.last_updated_at = timezone.now()
    case_note.last_updated_by = user
    case_note.save()

    buf = generate_casenote_document(case_note)
    doc = Document(buf)

    table_text = "".join(
        cell.text for table in doc.tables for row in table.rows for cell in row.cells
    )
    paragraph_text = "\n".join([p.text for p in doc.paragraphs])
    full_text = table_text + paragraph_text
    assert "Last Updated" in full_text
    assert "Alice" in full_text  # last_updated_by first name


def test_generate_document_empty_content():
    """Document should handle empty content gracefully."""
    user = get_user_model().objects.create(
        username="emptyuser",
        first_name="Empty",
        last_name="User",
        email_address="empty@example.com",
    )
    cn = CaseNote.objects.create(
        author=user,
        category=CaseNote.NoteCategory.GENERAL,
        content="",
    )

    buf = generate_casenote_document(cn)
    doc = Document(buf)

    # Should have "(no content)" placeholder
    no_content_paras = [p for p in doc.paragraphs if "no content" in p.text.lower()]
    assert len(no_content_paras) >= 1


# ---------------------------------------------------------------------------
# Edge case tests
# ---------------------------------------------------------------------------


def test_generate_document_special_characters_in_content(case_note):
    """Content with special characters should not break the generator."""
    case_note.content = "Test with <html> & \"quotes\" and 'apostrophes'"
    buf = generate_casenote_document(case_note)
    doc = Document(buf)

    full_text = "\n".join([p.text for p in doc.paragraphs])
    assert "Test with" in full_text


def test_generate_document_unicode_in_content(case_note):
    """Content with Unicode characters should render correctly."""
    case_note.content = "# Résumé\n\nPatient name: José García"
    buf = generate_casenote_document(case_note)
    doc = Document(buf)

    full_text = "\n".join([p.text for p in doc.paragraphs])
    assert "Résumé" in full_text or "José" in full_text


def test_generate_document_long_content(case_note):
    """Long content should not cause memory issues."""
    case_note.content = "\n".join(
        [f"Line {i} with **bold** and *italic* text." for i in range(100)]
    )
    buf = generate_casenote_document(case_note)
    doc = Document(buf)

    # Should have content (title, metadata tables, and the long paragraph)
    assert len(doc.paragraphs) >= 3
    # Verify the content was rendered
    full_text = "\n".join([p.text for p in doc.paragraphs])
    assert "Line 0" in full_text and "Line 99" in full_text
