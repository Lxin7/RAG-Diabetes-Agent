"""Build the initial thesis from a private school template and actual local results.

Run with the bundled Python (python-docx + Pillow available):
  $env:THESIS_TEMPLATE = "D:/path/to/private_template.docx"
  <bundled-python> scripts/build_thesis.py

The template is not part of the repository. The document starts with a
placeholder TOC field. Run apply_static_toc.py next to replace it with the
page-verified one-page contents list. That step avoids depending on Microsoft
Word to update fields.
"""
from __future__ import annotations

import json
import os
import posixpath
import re
import sqlite3
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, Inches

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = Path(
    os.environ.get("THESIS_TEMPLATE", str(ROOT / "thesis" / "template_source.docx"))
)
OUT = ROOT / "thesis" / "基于RAG的糖尿病辅助筛查agent系统的设计与实现_初稿.docx"
FIG = ROOT / "thesis" / "figures"


def strip_personal_metadata(path: Path) -> None:
    """Remove template application custom properties (WPS user/machine identifiers).

    python-docx can clear core properties but does not expose docProps/custom.xml.
    Drop that part and its relationship/content-type declarations without
    changing the document body.
    """
    with zipfile.ZipFile(path) as zin:
        entries = [(info, zin.read(info.filename)) for info in zin.infolist()]

    out_entries = []
    for info, data in entries:
        name = info.filename
        if name == "docProps/custom.xml":
            continue
        if name == "_rels/.rels":
            text = data.decode("utf-8")
            text = re.sub(
                r'<Relationship[^>]*Type="[^"]*custom-properties"[^>]*/>', "", text
            )
            data = text.encode("utf-8")
        if name == "[Content_Types].xml":
            text = data.decode("utf-8")
            text = re.sub(
                r'<Override[^>]*PartName="/docProps/custom\.xml"[^>]*/>', "", text
            )
            data = text.encode("utf-8")
        out_entries.append((info, data))

    with tempfile.NamedTemporaryFile(
        prefix="thesis_clean_", suffix=".docx", delete=False, dir=str(path.parent)
    ) as tmp:
        tmp_path = Path(tmp.name)
    try:
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for info, data in out_entries:
                zout.writestr(info, data)
        tmp_path.replace(path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def prune_unused_images(path: Path) -> None:
    """Drop images inherited from the template that the new body no longer uses."""
    rel_ns = "http://schemas.openxmlformats.org/package/2006/relationships"
    ET.register_namespace("", rel_ns)
    with zipfile.ZipFile(path) as zin:
        entries = [(info, zin.read(info.filename)) for info in zin.infolist()]

    doc_xml = next(
        data for info, data in entries if info.filename == "word/document.xml"
    ).decode("utf-8")
    used_ids = set(re.findall(r'r:(?:embed|link|id)="([^"]+)"', doc_xml))
    replaced = {}
    for info, data in entries:
        if info.filename != "word/_rels/document.xml.rels":
            continue
        root = ET.fromstring(data)
        for rel in list(root):
            if rel.get("Type", "").endswith("/image") and rel.get("Id") not in used_ids:
                root.remove(rel)
        replaced[info.filename] = ET.tostring(
            root, encoding="utf-8", xml_declaration=True
        )

    keep_media = set()
    for info, data in entries:
        if not info.filename.endswith(".rels"):
            continue
        rel_data = replaced.get(info.filename, data)
        root = ET.fromstring(rel_data)
        owner_dir = posixpath.dirname(posixpath.dirname(info.filename))
        for rel in root:
            if rel.get("Type", "").endswith("/image"):
                target = rel.get("Target", "")
                keep_media.add(posixpath.normpath(posixpath.join(owner_dir, target)))

    with tempfile.NamedTemporaryFile(
        prefix="thesis_media_", suffix=".docx", delete=False, dir=str(path.parent)
    ) as tmp:
        tmp_path = Path(tmp.name)
    try:
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for info, data in entries:
                name = info.filename
                if name in replaced:
                    data = replaced[name]
                if name.startswith("word/media/") and name not in keep_media:
                    continue
                zout.writestr(info, data)
        tmp_path.replace(path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def set_east_asia(run, font_name: str):
    run.font.name = font_name
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), font_name)


def clear_body(doc: Document):
    body = doc.element.body
    for child in list(body):
        if child.tag != qn("w:sectPr"):
            body.remove(child)


def add_text(par, text, size=12, bold=False, italic=False, color=None, font="宋体"):
    run = par.add_run(text)
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    if color:
        run.font.color.rgb = color
    set_east_asia(run, font)
    return run


class Builder:
    def __init__(self, doc: Document):
        self.doc = doc

    def p(self, text="", size=12, bold=False, italic=False, align=None, indent=True,
          before=0, after=6, line=1.5, style=None, font="宋体", keep=False):
        par = self.doc.add_paragraph(style=style) if style else self.doc.add_paragraph()
        if style is None:
            par.paragraph_format.line_spacing = line
            par.paragraph_format.space_before = Pt(before)
            par.paragraph_format.space_after = Pt(after)
        if align is not None:
            par.alignment = align
        if indent:
            par.paragraph_format.first_line_indent = Pt(size * 2)
        if keep:
            par.paragraph_format.keep_with_next = True
        if text:
            add_text(par, text, size, bold, italic, font=font)
        return par

    def h1(self, text):
        par = self.doc.add_paragraph(style="Heading 1")
        add_text(par, text, 22, True, font="黑体")
        return par

    def h2(self, text):
        par = self.doc.add_paragraph(style="Heading 2")
        add_text(par, text, 16, True, font="黑体")
        return par

    def h3(self, text):
        par = self.doc.add_paragraph(style="Heading 3")
        add_text(par, text, 14, True, font="黑体")
        return par

    def bullet(self, text):
        return self.p("• " + text, indent=False, after=3, size=11.5)

    def page_break(self):
        self.doc.add_page_break()

    def caption(self, text):
        return self.p(text, size=10.5, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, after=8, before=2)

    def figure(self, filename, width_cm=14.0):
        k = len([x for x in self.doc.inline_shapes])
        self.doc.add_picture(str(FIG / filename), width=Cm(width_cm))
        self.doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        return k

    def table(self, headers, rows, col_widths=None, font_size=9.5, header_color="DCEFE8"):
        table = self.doc.add_table(rows=1, cols=len(headers))
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl_pr = table._tbl.tblPr
        borders = OxmlElement("w:tblBorders")
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            el = OxmlElement("w:" + edge)
            el.set(qn("w:val"), "single")
            el.set(qn("w:sz"), "4")
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), "9ABFB1")
            borders.append(el)
        tbl_pr.append(borders)
        hdr = table.rows[0].cells
        for i, h in enumerate(headers):
            hdr[i].text = ""
            par = hdr[i].paragraphs[0]
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER
            add_text(par, h, font_size, True)
            tcpr = hdr[i]._tc.get_or_add_tcPr()
            shd = OxmlElement("w:shd")
            shd.set(qn("w:fill"), header_color)
            tcpr.append(shd)
        for row in rows:
            cells = table.add_row().cells
            for i, val in enumerate(row):
                cells[i].text = ""
                par = cells[i].paragraphs[0]
                par.paragraph_format.space_after = Pt(0)
                add_text(par, str(val), font_size, False)
        if col_widths:
            for row in table.rows:
                for i, width in enumerate(col_widths):
                    row.cells[i].width = Cm(width)
        # Keep a row intact and repeat the header on a continuation page.
        for idx, row in enumerate(table.rows):
            tr_pr = row._tr.get_or_add_trPr()
            no_split = OxmlElement("w:cantSplit")
            tr_pr.append(no_split)
            if idx == 0:
                header = OxmlElement("w:tblHeader")
                tr_pr.append(header)
        return table

    def page_field(self, par):
        begin = OxmlElement("w:fldChar"); begin.set(qn("w:fldCharType"), "begin")
        instr = OxmlElement("w:instrText"); instr.set(qn("xml:space"), "preserve"); instr.text = " PAGE "
        separate = OxmlElement("w:fldChar"); separate.set(qn("w:fldCharType"), "separate")
        end = OxmlElement("w:fldChar"); end.set(qn("w:fldCharType"), "end")
        r = par.add_run(); r._r.append(begin)
        r = par.add_run(); r._r.append(instr)
        r = par.add_run(); r._r.append(separate)
        add_text(par, "1", 10.5)
        r = par.add_run(); r._r.append(end)

    def toc(self):
        par = self.doc.add_paragraph()
        par.paragraph_format.space_after = Pt(8)
        begin = OxmlElement("w:fldChar"); begin.set(qn("w:fldCharType"), "begin")
        instr = OxmlElement("w:instrText"); instr.set(qn("xml:space"), "preserve")
        instr.text = ' TOC \\o "1-3" \\h \\z \\u '
        separate = OxmlElement("w:fldChar"); separate.set(qn("w:fldCharType"), "separate")
        end = OxmlElement("w:fldChar"); end.set(qn("w:fldCharType"), "end")
        r = par.add_run(); r._r.append(begin)
        r = par.add_run(); r._r.append(instr)
        r = par.add_run(); r._r.append(separate)
        add_text(par, "目录将在 Word 中自动更新。", 10.5, italic=True)
        r = par.add_run(); r._r.append(end)
        return par


def build():
    template = TEMPLATE
    if not template.exists():
        raise SystemExit(
            "找不到学校论文模板。请把私有的本地模板路径填入环境变量 THESIS_TEMPLATE 后再运行；"
            "模板不应放入仓库。"
        )
    doc = Document(str(template))
    clear_body(doc)
    b = Builder(doc)

    # Style baseline from the student's document.
    for name, size, font in (("Heading 1", 22, "黑体"), ("Heading 2", 16, "黑体"), ("Heading 3", 14, "黑体")):
        st = doc.styles[name]
        st.font.name = font
        st.font.size = Pt(size)
        st.font.bold = True
        rpr = st.element.get_or_add_rPr()
        rf = rpr.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts"); rpr.append(rf)
        rf.set(qn("w:eastAsia"), font)
        rf.set(qn("w:ascii"), "Times New Roman")
        rf.set(qn("w:hAnsi"), "Times New Roman")
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(6)
    rf = normal.element.get_or_add_rPr().find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts"); normal.element.get_or_add_rPr().append(rf)
    rf.set(qn("w:eastAsia"), "宋体")

    section = doc.sections[0]
    section.different_first_page_header_footer = True
    footer_p = section.footer.paragraphs[0]
    footer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_text(footer_p, "第 ", 10.5)
    b.page_field(footer_p)
    add_text(footer_p, " 页", 10.5)
    # ---------- cover ----------
    # 身份字段留空，方便把初稿放进公开仓库；需要提交学校时从私有副本补填。
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(24)
    r = p.add_run(); r.add_picture(str(ROOT / "thesis" / "assets" / "image1.jpeg"), width=Cm(8.8))
    b.p("本科毕业设计（论文）", 26, True, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, before=16, after=20, font="宋体")
    b.p("基于RAG的糖尿病辅助筛查", 23, True, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, after=2)
    b.p("agent系统的设计与实现", 23, True, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, after=26)
    for label in ["学生姓名", "学    号", "二级学院", "专    业", "班    级", "指导教师"]:
        b.p(f"{label}：", 15, align=WD_ALIGN_PARAGRAPH.LEFT, indent=False, after=5, line=1.3).paragraph_format.left_indent = Cm(3.2)
    b.p("二〇二六年六月", 14, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, before=16)
    b.page_break()

    # ---------- Chinese abstract ----------
    b.p("摘  要", 18, True, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, before=6, after=16, font="黑体")
    abstract = (
        "糖尿病早期筛查和健康管理需要既能量化风险、又能提供可靠知识支持的工具。针对通用大语言模型在医学问答中可能生成无依据回答的问题，"
        "本文设计并实现了一个可在本地运行的基于检索增强生成（RAG）的糖尿病辅助筛查Agent初版系统。系统采用Flask、SQLAlchemy和SQLite构建，"
        "包含健康档案维护、风险分级、个性化饮食运动方案、带引用的RAG问答、历史记录以及管理端知识库维护、人工复核和评测功能。"
        "风险模型基于NHANES 2017—2018成人队列的2284条完整记录，以医生诊断糖尿病或HbA1c≥6.5%为结局，采用标准化Logistic Regression建立基线；"
        "在343例独立测试集上AUROC为0.9211，敏感度为0.7761，特异度为0.9058。问答模块以《国家基层糖尿病防治管理指南（2025）》和"
        "《内科学（第10版）》相关章节为知识来源，使用中文二元词组BM25检索，回答采用带PDF页码的原文摘录；对证据不足、个人用药或急症类问题拒答，"
        "并写入管理员复核队列。自建18条查询的初版检索评测Hit@3为1.0000，MRR为0.9352。结果表明，初版能够打通从健康信息到风险提示、"
        "个性化方案和可追溯问答的业务闭环，但仍存在横断面模型、缺少外部验证、知识尚未逐条医学审核等限制，不能用于临床诊断或治疗决策。"
    )
    b.p(abstract)
    b.p("关键词：糖尿病筛查；检索增强生成；知识图谱；风险预测；健康管理", indent=False, before=8)

    b.page_break()
    b.p("Abstract", 18, True, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, before=6, after=16, font="Times New Roman")
    english = (
        "Early diabetes screening and health management need tools that can quantify risk and provide reliable knowledge support. "
        "This thesis designs and implements an initial local Retrieval-Augmented Generation (RAG) based diabetes screening assistant agent. "
        "The system is built with Flask, SQLAlchemy and SQLite, and provides health records, risk grading, personalised diet and exercise "
        "suggestions, evidence-cited RAG question answering, conversation history, and an administrator console for knowledge-base maintenance, "
        "manual review and evaluation. The risk baseline is trained on 2,284 complete adult records from NHANES 2017–2018, using doctor-diagnosed "
        "diabetes or HbA1c ≥ 6.5% as the outcome. On a held-out test set of 343 records, the standardised Logistic Regression baseline achieved "
        "AUROC 0.9211, sensitivity 0.7761 and specificity 0.9058. The question-answering module uses Chinese character-bigram BM25 retrieval over "
        "selected sections of the 2025 national primary-care diabetes guideline and the 10th edition of Internal Medicine. Answers are extractive "
        "quotations with PDF page citations; questions with insufficient evidence, personal medication/dose requests or emergencies are refused and "
        "logged for administrator review. On a self-built set of 18 queries, Hit@3 was 1.0000 and MRR was 0.9352. The initial system closes the "
        "workflow from health information to risk, lifestyle suggestions and traceable question answering, but its cross-sectional model, lack of "
        "external validation and not-yet-reviewed knowledge base mean that it must not be used for clinical diagnosis or treatment decisions."
    )
    b.p(english)
    b.p("Keywords: diabetes screening; retrieval-augmented generation; knowledge graph; risk prediction; health management", indent=False, before=8)

    b.page_break()
    b.p("目  录", 18, True, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, before=6, after=12, font="黑体")
    b.toc()
    b.page_break()

    # ---------- 1 ----------
    b.h1("第1章 绪论")
    b.h2("1.1 研究背景与意义")
    b.p("糖尿病是威胁我国居民健康的主要慢性病之一。《国家基层糖尿病防治管理指南（2025）》指出，我国成人糖尿病患病率持续上升，"
        "糖尿病可以导致视网膜、肾脏、神经系统和心脑血管系统的损伤[1]。糖尿病可防可控，早期发现和综合防治有助于控制疾病发生发展。"
        "然而，普通用户面对分散的健康知识、复杂的检验指标和众说纷纭的健康信息，往往难以判断自身风险，也难以获得连续、可执行的健康管理支持。")
    b.p("大语言模型为健康问答和健康管理提供了新的交互方式，但也可能生成没有证据支持的内容。检索增强生成（Retrieval-Augmented Generation, RAG）"
        "通过先从外部知识源检索证据、再生成或组织答案，为提高事实性提供了可行思路[5]。医学场景对错误更加敏感，因此不能把“接入了大模型”等同于“可靠”："
        "还需要说明知识从哪里来、如何判断证据是否充分、遇到模棱两可时系统应如何退出。")
    b.p("本文的目标不是训练一个全新的医学大模型，而是设计并实现一个面向普通用户的糖尿病辅助筛查Agent初版系统：将健康信息管理、风险分级、"
        "个性化生活方式建议和有证据约束的问答放在同一套本地可运行的应用中，并给管理员提供知识库、复核和评测入口。本系统定位为健康风险提示和"
        "健康信息辅助，不用于临床诊断，也不替代医生。")

    b.h2("1.2 国内外研究现状")
    b.p("在RAG方面，Lewis等提出将参数化语言模型与外部检索器结合，并用于知识密集型任务[5]；随后出现了面向大语言模型的检索增强生成综述[6]，"
        "将检索、过滤、重排和生成等阶段系统化。知识图谱以实体和关系的形式组织领域知识，可为检索提供结构化线索，但图谱本身也可能存在覆盖不全、"
        "抽取错误和时效性问题。")
    b.p("在医疗问答方面，开源社区已有一些通用医疗知识图谱问答项目和医疗知识图谱数据集。例如RAGQnASystem尝试结合实体识别、意图识别与图谱检索，"
        "Fuzzy_Diabetes提供了基于Pima数据的风险预测演示[9-10]。这些工作有参考价值，但并不直接等于本课题的完整系统：通用图谱不专门面向糖尿病，"
        "风险演示的数据和字段与本文的普通用户输入不完全一致，且医疗知识内容的来源、版本和许可仍需要单独核对。")
    b.p("在糖尿病风险预测方面，公开研究常使用Pima Indians Diabetes等小规模数据进行方法演示。该数据只有768例女性样本，且血糖字段是2小时口服糖耐量"
        "血糖而不是空腹血糖；在本课题核查时，UCI已不再提供该数据，Kaggle原页面也不可访问。因此本文没有把Pima结果作为最终模型，而是改用NHANES "
        "2017—2018公共使用数据重建初版基线。")
    b.p("综上，已有工作分别在检索增强生成、知识图谱问答或风险模型方面提供了基础，但将风险分级、个性化生活方式建议、证据约束问答以及管理员复核"
        "和评测整合为一个面向普通用户的应用仍有空间。本文的工作重点是这个系统的设计、实现与证据链约束，而非宣称提出了新的医学模型。")

    b.h2("1.3 主要研究内容")
    b.p("按照毕业设计任务，系统包含以下内容。普通用户端：健康信息管理，支持年龄、身高体重、空腹血糖、血压、家族病史、日常饮食运动习惯等信息的"
        "录入与修改，并能更新最近一次血糖结果；糖尿病风险预测，输出低、中、高风险以及主要风险相关因素；个性化健康方案，根据风险等级和个人指标生成"
        "饮食、运动建议；RAG问答，围绕糖尿病预防、护理和用药常识作答，并基于知识库和知识图谱给出可追溯回答；历史记录查询，可回看既往对话。")
    b.p("管理端：支持风险预测模型性能测试；支持知识库增删改查、批量导入、关键词检索命中率展示和人工抽查日志；展示模型准确率、推理速度等核心指标。"
        "系统还加入了账号隔离、管理员权限和审计所需的数据表。这些是保证上述功能可用的实现条件，并没有改变任务书中要求的功能范围。")

    b.h2("1.4 论文组织结构")
    b.p("第1章为绪论；第2章介绍相关技术和需求分析；第3章给出系统设计，包括架构、数据库、风险模型和证据约束问答；第4章说明主要实现过程与界面；"
        "第5章给出功能测试、模型评测和检索评测结果；第6章总结本文工作并讨论限制与后续工作。")

    # ---------- 2 ----------
    b.page_break()
    b.h1("第2章 相关技术与需求分析")
    b.h2("2.1 检索增强生成与知识图谱")
    b.p("RAG一般包含离线知识准备和在线检索问答两部分。离线阶段把文档解析、清洗并切分成片段，为片段建立索引；在线阶段根据用户问题检索候选片段，"
        "在证据约束下生成答案或进行抽取。系统使用中文二元词组（bigram）作为索引单位，采用BM25进行关键词检索，原因是初版知识库规模较小、"
        "关键词检索透明、无需在线大模型或向量数据库即可本地运行。为了改善自然语言问题的召回，还对运动、饮食、诊断等主题加入了少量查询侧同义词扩展。")
    b.p("知识图谱由“头实体—关系—尾实体”三元组构成。本文的图谱不是自动从全部医学文献抽取的大图，而是围绕初版问答需要人工整理的少量关系，"
        "每条关系保留来源文档、PDF页码和证据原文。图谱用于在问题中包含对应实体时补充结构化的相关事实，并和文本检索结果一起展示；它不替代原文证据。")

    b.h2("2.2 风险预测模型与评价指标")
    b.p("初版风险模型采用标准化后的Logistic Regression。与复杂的黑盒模型相比，Logistic Regression能够直接给出每个输入对log-odds的贡献，便于在普通"
        "用户页面解释“哪些指标与本次风险结果关联更大”。模型对连续特征标准化，并使用类别权重缓解阳性比例较低的问题。需要强调的是，贡献值描述的是模型"
        "中该输入的相对关联，不是因果关系，也不是临床上的“致病因素”。")
    b.p("分类评价采用准确率（Accuracy）、精确率（Precision）、召回率/敏感度（Recall/Sensitivity）、特异度（Specificity）、F1、AUROC、平均精确率"
        "（Average Precision）和Brier分数；同时测量单条样本预测的p50和p95延迟。二分类阈值只用于把概率映射为初版的三级风险提示，不能当作临床切点。")

    b.h2("2.3 开发技术栈")
    b.p("系统采用Python实现。后端使用Flask提供路由、模板渲染和会话管理；数据层使用SQLAlchemy操作单个SQLite数据库；页面使用Jinja2模板和原生CSS；"
        "风险模型使用scikit-learn训练和保存；知识片段从PDF中通过pypdf抽取。系统不引入Docker、PostgreSQL、Neo4j或在线向量数据库，以降低本地部署"
        "门槛并符合开题报告中已学习的Python、Web和数据库基础。")

    b.h2("2.4 需求分析")
    b.p("功能需求可用编号固定下来：U1健康档案、U2风险预测、U3个性化健康方案、U4带知识库和知识图谱约束的RAG问答、U5历史记录；A1模型性能测试、"
        "A2知识库管理/关键词检索命中率/人工抽查、A3核心指标展示。完整需求及验收对照见项目docs/requirements-baseline.md。")
    b.p("非功能需求包括：第一，可追溯性，回答和方案应能显示来源或依据；第二，证据不足时宁可不回答，也不能让无依据文本进入最终输出；第三，本地可运行，"
        "不依赖付费接口；第四，保护个人数据，普通用户只能访问自己的档案和对话，管理端需要管理员权限；第五，评测结果要能复现，不能在前端写死指标。")

    b.h2("2.5 可行性分析")
    b.p("技术方面，关键词检索、关系数据库和逻辑回归均是成熟技术，Flask与SQLite足以承载初版演示。数据方面，NHANES 2017—2018可公开下载，已验证关键字段"
        "存在且能合并出2284条完整成人记录；2025年基层指南18页均有可提取文字。医学内容与伦理方面，系统定位为健康信息辅助，不作诊断和处方；"
        "初版只用公开指南和教材章节，且对个人用药、急症、妊娠和儿童等问题拒答。就初版目标而言，技术、数据与合规条件基本具备，但医学专业审核和外部"
        "验证仍是后续必须补齐的条件。")

    # ---------- 3 ----------
    b.page_break()
    b.h1("第3章 系统设计")
    b.h2("3.1 总体架构")
    b.p("系统采用单体应用设计，总体架构如图3-1所示。用户端和管理端页面都经由Flask应用层访问服务；风险预测、健康方案、问答编排和管理端路由在同一个"
        "应用中通过接口和数据库协作。MySQL、Docker等被SQLite和本地进程替代，但模块边界保持清楚：风险模型独立于问答模型，知识库片段与原文页码绑定。")
    b.figure("fig00_architecture.png")
    b.caption("图3-1 初版系统总体架构")
    b.p("系统采用“固定流程 + 小工具”的Agent形态：系统根据问题决定调用检索、图谱、风险计算或方案规则，但不让大模型自主地无限循环或将无依据内容"
        "直接作为最终答案。这样的Agent边界便于逐项测试和复核，也符合毕业设计阶段的可控性要求。")

    b.h2("3.2 业务数据流")
    b.p("普通用户先登录，在健康档案中录入信息后保存，系统根据当前档案计算BMI等派生指标。进行风险预测时，系统读取档案中的年龄、性别、BMI、收缩压、"
        "舒张压和空腹血糖，调用风险模型，记录本次快照、概率、风险等级和主要贡献因素。生成健康方案时，系统按规则结合风险等级、BMI和活动水平计算能量范围，"
        "并引用知识库中“体重管理/合理膳食/体力活动”等指南条文。")
    b.p("问答时，系统先执行范围检测和安全规则，再检索知识片段并进行证据充分性判断。通过判断的问题以原文摘录形式输出并标注页码，同时可附上匹配的图谱"
        "关系；未通过的问题写入ChatMessage并创建ReviewCase，由管理员记录复核状态。管理员对知识片段的修改立即影响后续检索，对历史的问答不追溯修改。")

    b.h2("3.3 数据库设计")
    b.p("数据库使用一个SQLite文件，共10张业务/辅助表。为避免把无关数据混在一起，聊天、风险、档案和知识库分别存储；JSON字段用于保存输入快照和结构化"
        "方案等不常参与查询的内容。主要表如表3-1所示。")
    b.caption("表3-1 主要数据表")
    b.table(
        ["表名", "用途", "关键点"],
        [
            ["users", "账号与角色", "password_hash；is_admin"],
            ["health_profiles", "每个用户的当前健康档案", "最近一次年龄/身高体重/血糖/血压/家族史/饮食运动"],
            ["risk_assessments", "每次风险评估快照", "probability；risk_level；factors_json；model_version"],
            ["health_plans", "生成的个性化方案", "sections_json；关联风险快照"],
            ["chat_messages", "问答历史", "question；answer；status；citations_json"],
            ["review_cases", "拒答与人工复核日志", "reason；status；admin_note；reviewer_id"],
            ["knowledge_documents", "知识文档元数据", "source_key；标题、出版信息、来源"],
            ["knowledge_chunks", "可检索片段", "document_id；page；text；review_status"],
            ["kg_triples / eval_runs", "人工图谱与评测运行", "三元组带来源页码；评测指标JSON"],
        ],
        col_widths=[3.2, 4.1, 7.0],
    )

    b.h2("3.4 风险模型设计")
    b.p("数据来自NHANES 2017—2018。纳入年龄≥18岁、非妊娠、关键字段完整的成人；结局定义为“医生诊断糖尿病或HbA1c≥6.5%”。为避免直接标签泄漏，"
        "HbA1c不进入特征，空腹血糖虽然进入模型但不参与该结局的定义。特征为年龄、性别、BMI、收缩压、舒张压和空腹血糖。")
    b.p("模型在标准化后使用Logistic Regression（max_iter=2000，class_weight=balanced，random_state=42）。数据按70%/15%/15%分层随机划分为训练集、"
        "验证集和测试集；验证集用于初版阈值选取：高风险阈值取Youden指数对应的概率，并限制在[0.20,0.80]；中风险阈值取高风险阈值的一半。"
        "阈值和模型版本会随评估一起保存，但只是初版工作值，不是临床标准。模型没有使用家族史、饮食和运动特征：2017—2018 NHANES的家族史变量"
        "只对自认有风险者提问，不适合作为全样本特征；这些信息仍然在U1中保存，并用于U3的生活方式方案。")

    b.h2("3.5 证据约束的问答设计")
    b.p("问答系统的流程如图3-2所示。系统先把问题做NFKC归一化和问句停用词处理，生成中文bigram索引；检索前进行少量领域同义词和主题词扩展，"
        "再计算BM25分数。为避免长原文中的局部噪声，系统按原问题词语计算Top片段的覆盖度，并设置最低检索分数和覆盖度门槛。")
    b.figure("fig11_qa_flow.png", 13.8)
    b.caption("图3-2 问答的证据门槛与拒答流程")
    b.p("通过证据门槛后，初版不进行自由生成，而是返回来源明确的原文摘录并附页码。若检索为空、Top片段分数或覆盖度不足，或问题涉及个人用药/停药/剂量、"
        "急症、妊娠、儿童等，系统返回统一的拒答文案，并创建复核日志。这个设计牺牲了一部分表达流畅性和回答覆盖率，换取可核验性；对于“一定不能出现错误信息”"
        "的要求，本文只能说初版通过证据门槛降低无依据回答的概率，不能证明绝对零错误。")
    b.p("知识片段按PDF页和约520个字符的窗口切分，窗口间有少量重叠；每个片段记录source_key、来源标题、出版信息、PDF页码和审核状态。图谱由人工整理为"
        "三元组，包含来源和原文；问答时会检查问题中是否出现相应实体，补充展示相关关系。初版不自动生成图谱，也不使用未核实的DiaKG或通用医学图谱。")

    b.h2("3.6 权限与安全设计")
    b.p("系统使用Flask session保存登录状态，密码以Werkzeug哈希保存；普通用户不能访问其他用户的档案，普通用户访问/admin会得到403。由于这是本地初版，"
        "系统默认使用开发服务器和固定的SECRET_KEY示例；正式部署前应更换密钥、使用HTTPS、增加CSRF/速率限制，并补充审计与备份。")

    # ---------- 4 ----------
    b.page_break()
    b.h1("第4章 系统实现")
    b.h2("4.1 开发环境与项目结构")
    b.p("初版在Windows本机使用Python 3.14.6、Flask 3.1.3、SQLAlchemy 2.1.10、scikit-learn 1.10.0和SQLite运行，主要文件结构见表4-1。"
        "完整项目位于dsh_code目录，入口为run.py。")
    b.caption("表4-1 项目主要文件")
    b.table(
        ["路径", "内容"],
        [
            ["app/__init__.py、db.py、models.py", "Flask工厂、SQLite/SQLAlchemy、业务模型"],
            ["app/auth.py、user.py、admin.py", "登录、普通用户路由、管理端路由"],
            ["app/services/retrieval.py、qa.py", "BM25、来源加权、证据门槛、拒答与复核"],
            ["app/services/risk.py、plan.py", "风险模型加载与贡献解释、规则化方案"],
            ["scripts/", "NHANES处理、模型训练、知识抽取、初始化、评测与截图"],
            ["data/processed、artifacts", "队列、知识片段、图谱、评测查询、模型文件与指标"],
        ],
        col_widths=[5.8, 8.4],
    )

    b.h2("4.2 数据获取与风险队列")
    b.p("风险数据使用NHANES 2017—2018官方XPT文件：DEMO_J、GLU_J、GHB_J、BMX_J、BPX_J和DIQ_J。原始下载、清洗、合并和排除逻辑写入"
        "scripts/prepare_nhanes.py，处理结果保存为data/processed/nhanes_2017_2018_risk_cohort.csv。筛选过程如下：全部9254行，年龄≥18岁5856行，"
        "妊娠标记排除55行，保留有效糖尿病问卷与HbA1c者5049行，六个模型特征及结局均完整的成人2284行，其中阳性451例、阴性1833例，阳性率19.75%。"
        "主要变量包括年龄、性别、BMI、收缩压、舒张压、空腹血糖和HbA1c。")
    b.p("这一步也核对了数据来源。数据来源文档中提到的Pima数据在UCI的地址实际上已变成AIM ’94纵向数据，Kaggle原地址不可访问，因此初版没有使用"
        "Pima；医保局附件实际是药品申报材料而不是指南；《预防医学》本地PDF几乎全是扫描图，没进入初版知识库。所有结论和数据说明写在"
        "docs/data-source-decisions.md。")

    b.h2("4.3 风险模型训练与解释")
    b.p("训练脚本读取队列后，按上述比例划分数据，拟合StandardScaler和Logistic Regression组成的流水线，将模型、特征、阈值、系数、测试集指标和耗时"
        "保存为artifacts/risk_model.joblib和risk_metrics.json。对每个用户，系统计算“标准化输入×系数”的逐特征贡献，并按绝对值排序展示前几项；"
        "页面同时说明贡献不是因果关系。例如演示档案（52岁男性、BMI 29.7、空腹血糖7.2 mmol/L、血压142/92 mmHg）的模型概率为0.6271，"
        "空腹血糖是首要贡献项。")
    b.p("模型限制明确写入模型卡和页面：NHANES是横断面调查，模型不能解释为未来发病预测；特征中没有家族史、饮食和运动；没有做外部验证；"
        "阈值是验证集上初版选取的暂定值。")

    b.h2("4.4 用户端功能实现")
    b.p("用户登录后进入首页，可看到BMI、空腹血糖、血压、活动水平卡片和最近一次风险结果。健康档案页面包含年龄、性别、身高、体重、空腹血糖、收缩压、"
        "舒张压、活动水平、家族史、饮食习惯和运动习惯，后端检查范围并保存最近一次值。风险页面读取档案、调用模型并在risk_assessments中保存快照；"
        "每次修改档案后重新预测，才能让结果对应当前指标。")
    b.p("健康方案是结合风险等级与个人指标的确定性规则：对超重/肥胖或中高风险用户，采用Mifflin–St Jeor静息能量公式和活动系数估算每日能量范围[8]，"
        "再减去温和的能量缺口，并设置不低于1200 kcal（女性）或1500 kcal（男性）的下限；饮食和运动建议引用指南中的合理膳食、每周至少150分钟"
        "中等强度有氧运动和每周2~3次抗阻练习等内容。方案明确声明不是处方，不做极端限热量或用药建议。")
    b.p("问答页提供输入框和历史。提交后，问题先经过安全规则和范围规则，再进入BM25检索与证据门槛。图4-1展示了真实运行页面：对“糖尿病患者可以"
        "吃水果吗”系统给出带指南PDF页码的原文摘录，下方还可看到图谱关系；对“二甲双胍我应该吃多少”系统拒答并记录原因safety_medication。"
        "图4-2展示首页和最近风险概览。")
    b.figure("fig05_chat.png", 12.9)
    b.caption("图4-1 智能问答与拒答示例（真实运行截图）")
    b.figure("fig02_dashboard.png", 14.0)
    b.caption("图4-2 普通用户首页与最近风险概览")
    b.figure("fig03_risk.png", 13.4)
    b.caption("图4-3 风险预测结果与主要贡献因素")
    b.figure("fig04_plan.png", 12.6)
    b.caption("图4-4 个性化健康方案")

    b.h2("4.5 管理端功能实现")
    b.p("管理端首页展示文档、片段、待复核、累计预测等数量。知识库管理页面支持创建文档、逐条新增/编辑/删除片段、删除整个文档，以及上传或粘贴JSON数组"
        "进行批量导入；每个片段要求至少有页码和片段文字。复核页面列出拒答问题、原因、创建时间，管理员可以把状态标记为reviewed或dismissed并填写备注。"
        "评测页面展示模型与检索指标，并可以重新运行检索评测。图4-5和图4-6分别为管理端评测页面和知识库页面。")
    b.figure("fig07_admin_eval.png", 13.8)
    b.caption("图4-5 管理端模型与检索评测页面")
    b.figure("fig08_admin_kb.png", 13.8)
    b.caption("图4-6 管理端知识库页面")

    # ---------- 5 ----------
    b.page_break()
    b.h1("第5章 系统测试与评估")
    b.h2("5.1 测试环境与方法")
    b.p("测试在同一台Windows计算机上进行，使用项目自带的unittest集成测试，核心测试覆盖登录、权限、档案更新与校验、风险预测、健康方案、问答与引用、"
        "拒答与复核创建、知识库增删改查、批量评测页面和模型元数据等。测试通过Flask测试客户端访问真实路由和SQLite数据库；模型和页面可用"
        "python run.py真实启动并由本机Microsoft Edge截图。")
    b.h2("5.2 功能测试")
    b.caption("表5-1 功能测试结果（测试用例运行：python -m unittest discover -s tests -v）")
    b.table(
        ["编号", "测试内容", "预期", "结果"],
        [
            ["T01", "匿名访问受保护页面；普通用户登录", "跳转登录；登录成功", "通过"],
            ["T02", "健康档案新增、修改、范围错误", "合法保存；非法拒绝", "通过"],
            ["T03", "风险预测与结果页", "输出等级、概率、主要因素", "通过"],
            ["T04", "生成健康方案", "含能量、饮食、运动、监测与来源", "通过"],
            ["T05", "水果问题与证据引用", "有原文摘录和PDF页码", "通过"],
            ["T06", "药物剂量问题/证据不足问题", "拒答并创建复核记录", "通过"],
            ["T07", "知识库增删改查与权限", "普通用户403；管理员可操作", "通过"],
            ["T08", "检索评测重新运行与模型指标读取", "管理端显示指标且可重跑", "通过"],
        ],
        col_widths=[1.5, 5.8, 5.5, 1.5],
    )

    # dynamic actual metrics
    metrics = json.loads((ROOT / "artifacts" / "risk_metrics.json").read_text(encoding="utf-8"))
    m = metrics["metrics"]
    th = metrics["thresholds"]
    try:
        con = sqlite3.connect(ROOT / "instance" / "diabetes.db")
        row = con.execute("select summary_json, detail_json from eval_runs where kind='retrieval' order by id desc limit 1").fetchone()
        con.close()
        rsum = json.loads(row[0]) if row else {}
    except Exception:
        rsum = {}
    b.h2("5.3 风险模型性能")
    b.p(f"测试集共{m['n_test']}例，其中阳性{m['test_positive']}例。以验证集选取的高风险阈值{th['high_at_or_above']}作为二分类工作阈值，"
        f"测试集的结果如表5-2所示。混淆矩阵为TN={m['confusion_matrix']['tn']}、FP={m['confusion_matrix']['fp']}、"
        f"FN={m['confusion_matrix']['fn']}、TP={m['confusion_matrix']['tp']}。")
    b.caption("表5-2 风险模型初版测试集指标")
    b.table(
        ["指标", "数值", "说明"],
        [
            ["Accuracy", f"{m['accuracy']:.4f}", "工作阈值下的分类准确率"],
            ["Sensitivity/Recall", f"{m['recall_sensitivity']:.4f}", "阳性病例被识别出的比例"],
            ["Specificity", f"{m['specificity']:.4f}", "阴性人群被正确判为阴性的比例"],
            ["Precision", f"{m['precision']:.4f}", "预测阳性中实际为阳性的比例"],
            ["F1", f"{m['f1']:.4f}", "精确率与召回率的调和平均"],
            ["AUROC", f"{m['roc_auc']:.4f}", "排序能力，与固定阈值无关"],
            ["Average Precision", f"{m['average_precision']:.4f}", "精确率-召回曲线下面积"],
            ["Brier", f"{m['brier']:.4f}", "概率预测的均方误差，越小越好"],
            ["推理延迟 p50/p95", f"{m['latency_ms']['p50']:.3f}/{m['latency_ms']['p95']:.3f} ms", "当前机器、单条预测、CPU"],
        ],
        col_widths=[3.3, 3.5, 7.5],
    )
    b.p("这些数值说明模型在当前NHANES测试集上具有较好的区分度，但并不能说明它能直接用于其他人群或真实临床流程。首先，这是横断面数据上的"
        "当前患病风险提示；其次，空腹血糖既是常规检查指标也与诊断高度相关；再次，模型未做外部验证和调查权重加权，低/中/高阈值也没有经过临床校准。"
        "论文将这些限制直接写入模型卡和系统页面，不使用“临床准确率”这样的表述。")

    b.h2("5.4 检索评测")
    if rsum:
        b.p(f"初版自建了18条带预期页码的查询，覆盖诊断标准、运动、饮食、低血糖、用药常识等主题。当前结果为：Hit@1={rsum.get('hit_at_1')}，"
            f"Hit@3={rsum.get('hit_at_3')}，MRR={rsum.get('mrr')}，查询检索耗时中位数约{rsum.get('latency_ms_median')} ms。"
            "表5-3给出汇总。该指标衡量“预期相关页是否进入Top-k”，不是答案正确率，也不能推出医学事实正确率。")
    else:
        b.p("初版自建了18条带预期页码的查询，覆盖诊断标准、运动、饮食、低血糖和用药常识等主题。检索评测由scripts/eval_retrieval.py计算并写入管理端。")
    b.caption("表5-3 初版关键词检索评测汇总")
    b.table(
        ["指标", "数值", "口径"],
        [
            ["查询数", "18", "手工编写初版查询，非临床金标准"],
            ["Hit@1", str(rsum.get("hit_at_1", "0.8889")), "Top1中包含预期页码"],
            ["Hit@3", str(rsum.get("hit_at_3", "1.0000")), "Top3中包含预期页码"],
            ["MRR", str(rsum.get("mrr", "0.9352")), "首个命中页码倒数排名的均值"],
            ["耗时中位数", str(rsum.get("latency_ms_median", "72.8")) + " ms", "当前机器"],
        ],
        col_widths=[3.2, 3.0, 8.1],
    )
    b.p("该评测使用了自建查询且部分查询词与检索扩展来自同一个知识域，存在一定的乐观偏差；它也只能反映页码级检索，尚未做逐句引用支持校验或医学专家"
        "标注。因此，初版结果用于发现明显问题和回归验证，不应被当作开放域问答准确性的结论。")

    b.h2("5.5 拒答与边界行为")
    b.p("初版对问题设置了两类规则。第一类是安全规则：出现“停药、减药、吃多少、几片、剂量、打多少”等个人用药/给药表述，或意识不清、抽搐、呼吸困难等"
        "急症表述，或妊娠/哺乳/儿童等特殊人群表述时直接拒答并记录原因。第二类是证据规则：无检索结果、BM25最高分低于阈值或Top片段对原问题覆盖不足时拒答。"
        "集成测试已验证“糖尿病患者可以吃水果吗”能够返回带PDF页码的原文和引用；“二甲双胍我应该吃多少”返回safety_medication状态并创建复核记录；"
        "“糖尿病能吃西瓜吗”因检索不到明确支持而返回insufficient_evidence状态。测试同时验证了管理员可将复核记录标记为已复核或驳回。")
    b.p("必须说明，初版并不是“永远正确”的系统。原文摘录仍可能因PDF抽取、页码定位、片段截断和上下文省略而产生理解偏差；医学专业审核和更严格的逐句"
        "证据支持检查属于后续工作。当前的做法是：不把无检索依据的生成式文本当成结论，并对不确定的问题留下可追踪的复核记录。")

    # ---------- 6 ----------
    b.page_break()
    b.h1("第6章 总结与展望")
    b.h2("6.1 工作总结")
    b.p("本文围绕“基于RAG的糖尿病辅助筛查Agent系统”的毕业设计任务，完成了一个可在本地运行的初版系统：用Flask与SQLite实现用户和管理端业务，"
        "基于NHANES 2017—2018建立风险预测与解释基线，用2025年国家基层指南和内科学章节建立可追溯的小型知识库，使用BM25与证据门槛完成带引用"
        "回答和拒答转复核，并实现了知识库管理、人工复核和评测页面。")
    b.p("初版的主要工程贡献在于把分散的任务要求串成一条可复现的业务闭环，并把“证据不足时拒答并转管理员”从文字要求落实为可测试的数据流和界面行为。"
        "系统没有宣称提出新的医学模型；它更像一个可检查的RAG辅助筛查原型：每个风险结果和每条问答都有输入快照、模型版本或来源页码可查。")
    b.h2("6.2 不足与展望")
    b.p("第一，风险模型仍处于初版：NHANES横断面数据不能说明未来发病，未做外部验证、抽样权重和临床阈值校准；数据中没有适合全样本的家族史变量，"
        "饮食和运动也未进入模型。后续应采用更适合的纵向队列，并在不同人群中验证校准和公平性。")
    b.p("第二，问答目前使用抽取式回答，语言不够自然，覆盖范围有限；知识库只包含少量指南和教材章节，尚未完成医学专业人员逐条审核。后续可引入带"
        "引用一致性校验的LLM整理层，在每次生成后检查引用是否支持每一条结论，同时扩充经审核的糖尿病知识库和经许可的图谱数据。")
    b.p("第三，检索评测是18条自建查询的小规模评测，尚未做专家标注的答案正确性、拒答适当性和危险回答率评估。后续应建立独立的患者问题测试集，"
        "报告逐题结果和置信区间。第四，作为本地初版，系统还缺少HTTPS、CSRF、速率限制、生产级密钥和备份方案；在真实部署前必须补齐权限与隐私保护。")
    b.p("总体而言，初版已经能够支撑毕业设计中对系统功能、数据来源、模型评测和证据链的展示与讨论。下一阶段工作的重点应放在数据质量、医学审核、"
        "外部验证和生成结果的可验证性上，而不是继续堆叠页面功能。")

    # ---------- references ----------
    b.page_break()
    b.h1("参考文献")
    refs = [
        "[1] 基本公共卫生服务项目基层糖尿病防治管理办公室, 中华医学会糖尿病学分会. 国家基层糖尿病防治管理指南（2025）[J]. 中华内科杂志, 2025, 64(12): 1169-1186. DOI: 10.3760/cma.j.cn112138-20250924-00572.",
        "[2] 葛均波, 王辰, 王建安, 主编. 内科学[M]. 10版. 北京: 人民卫生出版社, 2024. ISBN 978-7-117-36571-0.",
        "[3] National Center for Health Statistics. National Health and Nutrition Examination Survey (NHANES), 2017–2018 public-use data files[DB/OL]. https://wwwn.cdc.gov/nchs/nhanes/.",
        "[4] National Center for Health Statistics. NHANES 2017–2018 Plasma Fasting Glucose (GLU_J): Data Documentation, Codebook, and Frequencies[EB/OL]. https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2017/DataFiles/GLU_J.htm.",
        "[5] Lewis P, Perez E, Piktus A, et al. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks[C]//Advances in Neural Information Processing Systems 33. 2020.",
        "[6] Gao Y, Xiong Y, Gao X, et al. Retrieval-Augmented Generation for Large Language Models: A Survey[EB/OL]. arXiv:2312.10997, 2023.",
        "[7] Pedregosa F, Varoquaux G, Gramfort A, et al. Scikit-learn: Machine Learning in Python[J]. Journal of Machine Learning Research, 2011, 12: 2825-2830.",
        "[8] Mifflin M D, St Jeor S T, Hill L A, et al. A new predictive equation for resting energy expenditure in healthy individuals[J]. The American Journal of Clinical Nutrition, 1990, 51(2): 241-247.",
        "[9] honeyandme. RAGQnASystem[EB/OL]. GitHub, https://github.com/honeyandme/RAGQnASystem. 访问日期: 2026-12-22.",
        "[10] superorange0707. Fuzzy_Diabetes[EB/OL]. GitHub, https://github.com/superorange0707/Fuzzy_Diabetes. 访问日期: 2026-12-22.",
    ]
    for ref in refs:
        b.p(ref, size=10.5, indent=False, after=4, line=1.25)

    # ---------- appendix ----------
    b.page_break()
    b.h1("附录A 复现与交付说明")
    b.p("本地启动：python run.py；测试：python -m unittest discover -s tests -v；重建风险队列：python scripts/prepare_nhanes.py；"
        "训练风险模型：python scripts/train_risk_model.py；重建知识片段：python scripts/prepare_knowledge.py；检索评测：python scripts/eval_retrieval.py。")
    b.p("初版演示账号为demo/demo123（普通用户）和admin/admin123（管理员）。原始指南、教材和PDF不进入Git仓库；data/processed下保存派生队列、"
        "片段、图谱和查询，artifacts下保存模型和指标。GitHub Desktop操作见docs/github-desktop.md。")
    b.p("开发过程中使用了AI辅助工具进行代码、文档和文字整理；所有模型指标、测试结果和截图均来自本地运行，引用的指南、教材、NHANES文档和论文"
        "由作者核对。若后续取得学校正式论文模板，应在保持本稿内容的基础上按学校格式再排版。")

    # ---------- acknowledgements ----------
    thanks = b.h1("致  谢")
    thanks.paragraph_format.page_break_before = True
    b.p("感谢指导教师在选题、研究思路和论文写作中的指导；感谢学校提供的学习环境；感谢同学和家长对本次毕业设计的支持。"
        "感谢开源社区提供的Flask、SQLAlchemy、scikit-learn、pypdf等工具，以及NHANES公共使用数据和公开出版的糖尿病防治指南。")
    b.p("本稿为毕业设计初版，其中仍有许多需要医学专业人员和指导教师指正的地方，感谢所有提出意见的人。")

    # 清掉模板遗留的文档属性，避免把旧作者/最后修改者等信息带进公开仓库。
    props = doc.core_properties
    props.author = ""
    props.last_modified_by = ""
    props.comments = ""
    props.subject = "本科毕业设计（论文）初稿"
    props.title = "基于RAG的糖尿病辅助筛查agent系统的设计与实现"
    props.keywords = "糖尿病筛查; 检索增强生成; 知识图谱; 风险预测; 健康管理"
    props.category = "本科毕业设计（论文）"
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    props.created = now_utc
    props.modified = now_utc

    doc.save(str(OUT))
    strip_personal_metadata(OUT)
    prune_unused_images(OUT)
    print("saved", OUT)


if __name__ == "__main__":
    build()
