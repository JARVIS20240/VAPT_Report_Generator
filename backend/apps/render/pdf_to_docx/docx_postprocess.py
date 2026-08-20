"""
DOCX Post-Processing: Word-native Header and Footer Injection and Document Cleaning.

Clean up leaked margin box content and inject header/footer natively into DOCX.
"""
from __future__ import annotations

import os
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HEADER_LOGO_PATH = os.path.join(
    os.path.dirname(__file__), "..", "static", "render", "assets", "new_header_Image.png"
)

FOOTER_LOGO_PATH = os.path.join(
    os.path.dirname(__file__), "..", "static", "render", "assets", "new_footer_Image.png"
)

_COPYRIGHT_TEXT = (
    "Cybersecurity Umbrella Corp \u00a9 2026,\n"
    "Copying without permission is prohibited. All rights reserved."
)

# Snippets used to detect footer/margin-box content that pdf2docx leaks into the document body.
_FOOTER_COMPANY_SNIPPET = "Cybersecurity Umbrella Corp"
_FOOTER_COPYRIGHT_SNIPPET = "Copying without permission is prohibited"
_PAGE_OF_RE = re.compile(r"\bPage\s+\d+\s+(?:of|/)\s+\d+\b", re.IGNORECASE)
_NUM_OF_NUM_RE = re.compile(r"^\d+\s+(?:of|/)\s+\d+$", re.IGNORECASE)

_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


# ---------------------------------------------------------------------------
# Low-level XML helpers
# ---------------------------------------------------------------------------

def _set_run_font(run, name: str, size_pt: float, color: RGBColor) -> None:
    """Apply font name, size, and colour to a run."""
    run.font.name = name
    run.font.size = Pt(size_pt)
    run.font.color.rgb = color


def _add_paragraph_border(paragraph, side: str) -> None:
    """Add a thin solid black border on *side* ('top' or 'bottom') to *paragraph*."""
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = pPr.find(qn("w:pBdr"))
    if pBdr is None:
        pBdr = OxmlElement("w:pBdr")
        pPr.append(pBdr)
    border = OxmlElement(f"w:{side}")
    border.set(qn("w:val"), "single")
    border.set(qn("w:sz"), "6")       # 0.75 pt
    border.set(qn("w:space"), "1")
    border.set(qn("w:color"), "000000")
    pBdr.append(border)


def _add_field(paragraph, field_type: str) -> None:
    """Append a PAGE or NUMPAGES field to *paragraph*."""
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    run._r.append(begin)
    run = paragraph.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {field_type} "
    run._r.append(instr)
    run = paragraph.add_run()
    sep = OxmlElement("w:fldChar")
    sep.set(qn("w:fldCharType"), "separate")
    run._r.append(sep)
    run = paragraph.add_run()
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(end)


def _remove_paragraph(paragraph) -> None:
    """Remove a paragraph element from its parent element in the document body."""
    p = paragraph._p
    parent = p.getparent()
    if parent is not None:
        parent.remove(p)


def _remove_table(table) -> None:
    """Remove a table element from its parent in the document body."""
    tbl = table._tbl
    parent = tbl.getparent()
    if parent is not None:
        parent.remove(tbl)


# ---------------------------------------------------------------------------
# Leaked margin box content detectors
# ---------------------------------------------------------------------------

def _is_leaked_margin_box_paragraph(text: str) -> bool:
    """
    Detect footer/header margin-box text that pdf2docx placed in the body.
    Uses strict markers so confidentiality/disclaimer prose is not removed.
    """
    normalized = " ".join(text.split()).strip()
    if not normalized:
        return False

    has_company = _FOOTER_COMPANY_SNIPPET in normalized
    has_copyright_line = _FOOTER_COPYRIGHT_SNIPPET in normalized
    has_page_of = bool(_PAGE_OF_RE.search(normalized))
    has_num_of_num = bool(_NUM_OF_NUM_RE.match(normalized))

    # Full copyright block (company + disclaimer text)
    if has_company and has_copyright_line:
        return True

    # Mixed: page-of pattern with company or copyright text
    if has_page_of and (has_company or has_copyright_line):
        return True

    # Pure "Page X of Y" line
    if _PAGE_OF_RE.fullmatch(normalized):
        return True

    # Bare "X of Y" line (pdf2docx sometimes splits the number from "Page")
    if has_num_of_num:
        return True

    # pdf2docx sometimes merges footer text with local file paths from hyperlinks.
    if has_page_of and ".docx" in normalized.lower():
        return True

    # Copyright line with © symbol and year — keep length check to avoid false positives
    if has_copyright_line and "\u00a9" in normalized and "2026" in normalized:
        return len(normalized) <= 220

    # Company name alone on a short line (pdf2docx split it across paragraphs)
    if has_company and not has_copyright_line and len(normalized) <= 60:
        return True

    return False


def _is_leaked_footer_table(table) -> bool:
    """
    Return True when *table* is a footer/margin-box table that pdf2docx placed
    in the document body.  These tables contain only the copyright/page-number
    text and have no legitimate report content.
    """
    full_text = " ".join(
        " ".join(cell.text.split())
        for row in table.rows
        for cell in row.cells
    ).strip()

    if not full_text:
        return False

    has_company = _FOOTER_COMPANY_SNIPPET in full_text
    has_copyright = _FOOTER_COPYRIGHT_SNIPPET in full_text
    has_page_of = bool(_PAGE_OF_RE.search(full_text))

    if has_company and has_copyright:
        return True
    if has_page_of and (has_company or has_copyright):
        return True
    if has_copyright and "\u00a9" in full_text and "2026" in full_text and len(full_text) <= 300:
        return True

    return False


def _strip_leaked_margin_box_body_content(doc: Document) -> None:
    """Remove margin-box header/footer paragraphs AND tables from the document body."""
    for table in list(doc.tables):
        if _is_leaked_footer_table(table):
            _remove_table(table)

    for paragraph in list(doc.paragraphs):
        if _is_leaked_margin_box_paragraph(paragraph.text):
            _remove_paragraph(paragraph)


# ---------------------------------------------------------------------------
# TOC section-break fix
# ---------------------------------------------------------------------------

def _fix_toc_section_breaks(doc: Document) -> None:
    """
    pdf2docx generates one Word section per PDF page.  When the TOC heading
    and its entries fall on different PDF pages the section-break paragraph
    that separates them forces a blank page in the DOCX.

    Removes those section-break paragraphs and applies keepNext to the
    heading + all TOC entries so Word keeps them together.
    """
    body = doc.element.body
    children = list(body)

    toc_idx = None
    for i, child in enumerate(children):
        if child.tag != f"{_NS}p":
            continue
        text = "".join((t.text or "") for t in child.findall(f".//{_NS}t")).strip()
        if text == "Table of Contents":
            toc_idx = i
            break

    if toc_idx is None:
        return

    def _is_section_break(elem) -> bool:
        if elem.tag != f"{_NS}p":
            return False
        pPr = elem.find(f"{_NS}pPr")
        return pPr is not None and pPr.find(f"{_NS}sectPr") is not None

    def _remove_inline_page_breaks(p_elem) -> None:
        for br in list(p_elem.findall(f".//{_NS}br")):
            if br.get(qn("w:type"), "") == "page":
                run_el = br.getparent()
                if run_el is not None:
                    rp = run_el.getparent()
                    if rp is not None:
                        rp.remove(run_el)

    def _set_keep_next(p_elem) -> None:
        pPr = p_elem.find(f"{_NS}pPr")
        if pPr is None:
            pPr = OxmlElement("w:pPr")
            p_elem.insert(0, pPr)
        if pPr.find(qn("w:keepNext")) is None:
            kn = OxmlElement("w:keepNext")
            pPr.append(kn)

    def _is_toc_entry(p_elem) -> bool:
        style_el = p_elem.find(f".//{_NS}pStyle")
        if style_el is not None:
            sv = style_el.get(qn("w:val"), "").lower()
            if "toc" in sv:
                return True
        text = "".join((t.text or "") for t in p_elem.findall(f".//{_NS}t"))
        return "\t" in text and bool(re.search(r"\d+\s*$", text.strip())) and len(text.strip()) < 120

    heading_elem = children[toc_idx]
    _remove_inline_page_breaks(heading_elem)
    _set_keep_next(heading_elem)

    i = toc_idx + 1
    children = list(body)
    while i < len(children):
        child = children[i]
        if _is_section_break(child):
            body.remove(child)
            children = list(body)
            continue  # do NOT increment i
        if child.tag == f"{_NS}p":
            text = "".join((t.text or "") for t in child.findall(f".//{_NS}t")).strip()
            _remove_inline_page_breaks(child)
            if not text:
                i += 1
                continue
            if _is_toc_entry(child):
                _set_keep_next(child)
                i += 1
                continue
        break


# ---------------------------------------------------------------------------
# Header / footer builders
# ---------------------------------------------------------------------------

def _remove_table_borders(table) -> None:
    """Remove all visible borders from a python-docx table."""
    tblPr = table._element.xpath("w:tblPr")
    if tblPr:
        tblBorders = OxmlElement("w:tblBorders")
        for border_name in ["top", "left", "bottom", "right", "insideH", "insideV"]:
            border = OxmlElement(f"w:{border_name}")
            border.set(qn("w:val"), "none")
            tblBorders.append(border)
        tblPr[0].append(tblBorders)


def _build_header(section, header_logo_path: str) -> None:
    """Header banner image left-aligned spanning the full printable page width."""
    page_width = section.page_width or Cm(21.0)
    left_margin = section.left_margin or Cm(2.0)
    right_margin = section.right_margin or Cm(2.0)
    printable_width = page_width - left_margin - right_margin

    header = section.header
    if header.paragraphs:
        hdr_para = header.paragraphs[0]
        hdr_para.clear()
    else:
        hdr_para = header.add_paragraph()
    hdr_para.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = hdr_para.add_run()
    run.add_picture(header_logo_path, width=printable_width)


def _build_footer(section, footer_logo_path: str) -> None:
    """
    Footer:
      1-row, 2-column borderless table placing the footer banner image on the left
      and 'Page X / Y' on the right side-by-side.
    """
    footer = section.footer
    for p in footer.paragraphs:
        p.clear()
    for t in list(footer.tables):
        t._element.getparent().remove(t._element)

    page_width = section.page_width or Cm(21.0)
    left_margin = section.left_margin or Cm(2.0)
    right_margin = section.right_margin or Cm(2.0)
    printable_width = page_width - left_margin - right_margin

    tbl = footer.add_table(rows=1, cols=2, width=printable_width)
    tbl.autofit = False
    _remove_table_borders(tbl)

    # Left cell: footer banner image (~78% width)
    img_cell = tbl.cell(0, 0)
    img_cell.width = int(printable_width * 0.78)
    p_img = img_cell.paragraphs[0]
    p_img.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r_img = p_img.add_run()
    r_img.add_picture(footer_logo_path, height=Cm(0.85))

    # Right cell: page numbers (~22% width)
    pg_cell = tbl.cell(0, 1)
    pg_cell.width = int(printable_width * 0.22)
    p_pg = pg_cell.paragraphs[0]
    p_pg.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    pg_run = p_pg.add_run("Page ")
    _set_run_font(pg_run, "Calibri", 9.0, RGBColor(100, 100, 100))
    _add_field(p_pg, "PAGE")
    sep_run = p_pg.add_run(" / ")
    _set_run_font(sep_run, "Calibri", 9.0, RGBColor(100, 100, 100))
    _add_field(p_pg, "NUMPAGES")
    for r in p_pg.runs:
        _set_run_font(r, "Calibri", 9.0, RGBColor(100, 100, 100))


def _clean_cover_page_tables(doc: Document) -> None:
    """
    Clean up any tables created by pdf2docx on the cover page (Section 0).
    Removes opaque white background cell shading (w:shd) and borders from all tables
    in Section 0 so they don't produce white block artifacts over the cover background.
    """
    for el in doc.element.body:
        # Stop once we reach the section break ending Section 0
        if el.tag.endswith("p"):
            pPr = el.find(qn("w:pPr"))
            if pPr is not None and pPr.find(qn("w:sectPr")) is not None:
                break
        if el.tag.endswith("tbl"):
            # Remove table-level borders
            tblPr = el.find(qn("w:tblPr"))
            if tblPr is not None:
                tblBorders = tblPr.find(qn("w:tblBorders"))
                if tblBorders is not None:
                    tblPr.remove(tblBorders)
            # Remove cell-level shading and borders
            for tc in el.iter(qn("w:tc")):
                tcPr = tc.get_or_add_tcPr()
                for shd in tcPr.findall(qn("w:shd")):
                    tcPr.remove(shd)
                for tcBorders in tcPr.findall(qn("w:tcBorders")):
                    tcPr.remove(tcBorders)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def inject_word_headers_footers(
    docx_path: str,
    header_logo_path: str = HEADER_LOGO_PATH,
    footer_logo_path: str = FOOTER_LOGO_PATH,
) -> str:
    """
    Inject headers and footers across all sections of a converted DOCX file.
    """
    if not os.path.isfile(header_logo_path):
        raise FileNotFoundError(
            f"Header image not found at '{header_logo_path}'. "
            "Expected: backend/apps/render/static/render/assets/new_header_Image.png"
        )
    if not os.path.isfile(footer_logo_path):
        raise FileNotFoundError(
            f"Footer image not found at '{footer_logo_path}'. "
            "Expected: backend/apps/render/static/render/assets/new_footer_Image.png"
        )

    doc = Document(docx_path)

    _clean_cover_page_tables(doc)
    _strip_leaked_margin_box_body_content(doc)
    _fix_toc_section_breaks(doc)

    total = len(doc.sections)
    if total == 0:
        return docx_path

    # SECTION 0: Cover page - Explicitly blank (no header, no footer)
    cover_section = doc.sections[0]
    cover_section.header.is_linked_to_previous = False
    cover_section.footer.is_linked_to_previous = False
    for p in cover_section.header.paragraphs:
        p.clear()
    for p in cover_section.footer.paragraphs:
        p.clear()
    for t in list(cover_section.header.tables):
        t._element.getparent().remove(t._element)
    for t in list(cover_section.footer.tables):
        t._element.getparent().remove(t._element)

    if total == 1:
        # Fallback for single-section document
        cover_section.different_first_page_header_footer = True
        _build_header(cover_section, header_logo_path)
        _build_footer(cover_section, footer_logo_path)
    elif total == 2:
        # 2 sections: Section 0 is cover, Section 1 is body/back
        sec1 = doc.sections[1]
        sec1.header.is_linked_to_previous = False
        sec1.footer.is_linked_to_previous = False
        _build_header(sec1, header_logo_path)
        _build_footer(sec1, footer_logo_path)
    else:
        # total >= 3:
        # Section 0: Cover (blank)
        # Section 1: First body page (inject headers/footers, unlinked from cover)
        body_section = doc.sections[1]
        body_section.header.is_linked_to_previous = False
        body_section.footer.is_linked_to_previous = False
        _build_header(body_section, header_logo_path)
        _build_footer(body_section, footer_logo_path)

        # Sections 2 to total - 2: Body pages (linked to Section 1)
        for idx in range(2, total - 1):
            sec = doc.sections[idx]
            sec.header.is_linked_to_previous = True
            sec.footer.is_linked_to_previous = True

        # Section total - 1: Back cover (blank, unlinked from previous)
        back_section = doc.sections[-1]
        back_section.header.is_linked_to_previous = False
        back_section.footer.is_linked_to_previous = False
        for p in back_section.header.paragraphs:
            p.clear()
        for p in back_section.footer.paragraphs:
            p.clear()
        for t in list(back_section.header.tables):
            t._element.getparent().remove(t._element)
        for t in list(back_section.footer.tables):
            t._element.getparent().remove(t._element)

    doc.save(docx_path)
    return docx_path
