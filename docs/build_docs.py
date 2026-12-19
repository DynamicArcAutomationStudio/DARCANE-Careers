"""Build the user guide as Word (.docx) and PDF from docs/user-guide.md.

    python docs/build_docs.py [--out dist/docs] [--version 0.1.0]

Needs pandoc and LibreOffice (for the PDF), plus the python-docx library.
The Markdown file is the only source: edit it, never the Word or PDF files.
"""
import argparse
import datetime
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

DOCS = Path(__file__).resolve().parent
NAVY = RGBColor(0x1F, 0x38, 0x64)
BODY_FONT = "Arial"      # on every Windows and Mac; LibreOffice uses the look-alike Liberation Sans for the PDF
CODE_FONT = "Consolas"


def tool(name, hint):
    path = shutil.which(name)
    if not path:
        sys.exit(f"{name} is needed to build the guide. {hint}")
    return path


def reference_docx(pandoc, folder):
    """Pandoc's default Word styles, adjusted to a plain, readable house style."""
    ref = folder / "reference.docx"
    subprocess.run([pandoc, "-o", str(ref), "--print-default-data-file", "reference.docx"], check=True)
    doc = Document(ref)
    styles = doc.styles
    for name in ("Normal", "Body Text", "First Paragraph", "Compact"):
        if name in styles:
            st = styles[name]
            st.font.name = BODY_FONT
            st.font.size = Pt(11)
            st.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
    for name in ("Date", "Author"):
        if name in styles:
            styles[name].font.name = BODY_FONT
    for name, size in (("Title", 26), ("Subtitle", 14), ("Heading 1", 18), ("Heading 2", 14), ("Heading 3", 12)):
        if name in styles:
            st = styles[name]
            st.font.name = BODY_FONT
            st.font.size = Pt(size)
            st.font.bold = name != "Subtitle"
            st.font.color.rgb = NAVY
    for name in ("Source Code", "Verbatim Char"):
        if name in styles:
            styles[name].font.name = CODE_FONT
            styles[name].font.size = Pt(9.5)
    doc.save(ref)
    return ref


def slug(text):
    """Pandoc's automatic heading id, so contents links land on the right heading."""
    text = re.sub(r"[^\w\s-]", "", text.lower()).strip()
    return re.sub(r"\s+", "-", text)


def with_contents(markdown):
    """Insert a clickable contents list (chapters and sections) before the first chapter.
    Built here rather than as a Word field, because a field stays empty until Word refreshes it."""
    lines, toc, in_code = markdown.splitlines(), [], False
    for ln in lines:
        if ln.startswith("```"):
            in_code = not in_code
        if in_code:
            continue
        m = re.match(r"(#{1,2}) (.+)", ln)
        if m:
            indent = "" if len(m.group(1)) == 1 else "    "
            toc.append(f"{indent}- [{m.group(2)}](#{slug(m.group(2))})")
    first = next(i for i, ln in enumerate(lines) if ln.startswith("# "))
    block = ["# Contents {.unnumbered .unlisted}", "", *toc, ""]
    return "\n".join(lines[:first] + block + lines[first:]) + "\n"


def _borders(table):
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:color"), "A6B1C2")
        borders.append(el)
    tbl_pr.append(borders)


def _shade(cell, color):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    tc_pr.append(shd)


def cover(doc):
    """The logo above the title, and the help wizard at the foot of the first page. True if a cover was made."""
    title = next((p for p in doc.paragraphs if p.style.name == "Title"), None)
    first_chapter = next((p for p in doc.paragraphs if p.style.name == "Heading 1"), None)
    if title is None or first_chapter is None:
        return False
    logo = title.insert_paragraph_before()
    logo.alignment = WD_ALIGN_PARAGRAPH.CENTER
    logo.paragraph_format.space_before = Pt(72)
    logo.add_run().add_picture(str(DOCS / "images" / "darcane-logo.png"), width=Inches(3.2))
    help_ = first_chapter.insert_paragraph_before()
    help_.alignment = WD_ALIGN_PARAGRAPH.CENTER
    help_.paragraph_format.space_before = Pt(150)
    help_.add_run().add_picture(str(DOCS / "images" / "help.png"), width=Inches(0.55))
    help_.add_run().add_break()
    help_.add_run("Need help? ").bold = True
    help_.add_run("See Troubleshooting, or open an issue on GitHub: DynamicArcAutomationStudio/DArcane-Careers")
    note = first_chapter.insert_paragraph_before("Free software under GPL-3.0, provided without warranty.")
    note.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return True


def finish_layout(docx_path):
    """A cover page, a new page for each chapter, and light borders and a shaded header row on every table."""
    doc = Document(docx_path)
    first = not cover(doc)  # with a cover, the first chapter starts a new page too
    for p in doc.paragraphs:
        if p.style.name == "Heading 1":
            if first:
                first = False
                continue
            p.paragraph_format.page_break_before = True
    for t in doc.tables:
        _borders(t)
        for cell in t.rows[0].cells:
            _shade(cell, "DCE3EE")
            for para in cell.paragraphs:
                for run in para.runs:
                    run.font.bold = True
    doc.save(docx_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DOCS.parent / "dist" / "docs"))
    ap.add_argument("--version", default="")
    args = ap.parse_args()
    pandoc = tool("pandoc", "Install it from https://pandoc.org/installing.html")
    soffice = shutil.which("soffice") or shutil.which("libreoffice")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    docx = out / "DArcane-Careers-User-Guide.docx"
    stamp = f"Version {args.version} · " if args.version else ""
    date = f"{stamp}{datetime.date.today():%B %Y}"
    with tempfile.TemporaryDirectory() as tmp:
        ref = reference_docx(pandoc, Path(tmp))
        source = Path(tmp) / "guide.md"
        source.write_text(with_contents((DOCS / "user-guide.md").read_text(encoding="utf-8")), encoding="utf-8")
        subprocess.run([pandoc, str(source), "-o", str(docx), "--reference-doc", str(ref),
                        "--resource-path", str(DOCS), "-M", f"date={date}"], check=True)
    finish_layout(docx)
    print(f"Wrote {docx}")

    if not soffice:
        print("LibreOffice not found, so no PDF was made. Install LibreOffice to build the PDF.")
        return 0
    subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", str(out), str(docx)],
                   check=True, capture_output=True)
    print(f"Wrote {out / 'DArcane-Careers-User-Guide.pdf'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
