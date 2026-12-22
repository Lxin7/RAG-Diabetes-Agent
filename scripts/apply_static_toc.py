"""Replace the Word TOC field with a compact static contents page.

Page numbers were measured from the final rendered layout (a one-page TOC).
Keeping one TOC page preserves the measured pagination. This is final-document
post-processing only; the app and thesis content are not changed.
"""
from __future__ import annotations

import json
from pathlib import Path

from docx import Document
from docx.enum.text import WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

ROOT = Path(__file__).resolve().parents[1]
DOC = next(p for p in (ROOT / "thesis").glob("*.docx") if "template_source" not in p.name)
PAGES = ROOT / "thesis" / "_heading_pages.json"


def zh_font(run, name="宋体"):
    run.font.name = name
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    rf.set(qn("w:eastAsia"), name)


doc = Document(str(DOC))
placeholder = next(p for p in doc.paragraphs if "目录将在 Word 中自动更新" in p.text)
entries = json.loads(PAGES.read_text(encoding="utf-8"))
sec = doc.sections[0]
text_width = sec.page_width - sec.left_margin - sec.right_margin
cursor = placeholder._p

for style_name, title, page in entries:
    par = doc.add_paragraph()
    pf = par.paragraph_format
    pf.first_line_indent = Pt(0)
    pf.left_indent = Cm(0) if style_name == "Heading 1" else Cm(0.55)
    pf.space_before = Pt(3 if style_name == "Heading 1" else 0)
    pf.space_after = Pt(0)
    pf.line_spacing = 1.1
    pf.tab_stops.add_tab_stop(text_width - Cm(0.15), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
    run = par.add_run(title)
    zh_font(run, "宋体")
    run.font.size = Pt(11 if style_name == "Heading 1" else 10.2)
    run.bold = style_name == "Heading 1"
    run = par.add_run("\t" + str(page))
    zh_font(run, "宋体")
    run.font.size = Pt(10.2)
    cursor.addnext(par._p)
    cursor = par._p

placeholder._p.getparent().remove(placeholder._p)

# The old TOC-field layout relied on a break paragraph after the short TOC.
# With the full contents page that break would itself move to page 7 and
# leave a blank page. Start chapter 1 with page_break_before instead.
chapter1 = next(p for p in doc.paragraphs if p.style.name == "Heading 1" and p.text.startswith("第1章"))
prev = chapter1._p.getprevious()
while prev is not None and not "".join(prev.itertext()).strip():
    parent = prev.getparent()
    parent.remove(prev)
    prev = chapter1._p.getprevious()
chapter1.paragraph_format.page_break_before = True

doc.save(str(DOC))
print("static TOC written:", len(entries), "entries; page count basis:", PAGES.name)
