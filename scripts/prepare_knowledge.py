"""Extract the approved sources into small, page-citable knowledge chunks.

Approved for the first version:
  - 2025 国家基层糖尿病防治管理指南（2025）, all 18 PDF pages
  - 内科学（第10版）, the diabetes chapter range only (PDF pages 755-781)
The raw PDFs stay local and are not committed to Git.

Run:  python scripts/prepare_knowledge.py
"""
from __future__ import annotations

import json
import re
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
from pypdf import PdfReader  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "processed" / "kb_chunks.json"

SOURCES = [
    {
        "key": "guideline_2025",
        "title": "国家基层糖尿病防治管理指南（2025）",
        "full_title": "国家基层糖尿病防治管理指南（2025）",
        "kind": "指南",
        "publisher": "基本公共卫生服务项目基层糖尿病防治管理办公室、中华医学会糖尿病学分会",
        "publication": "中华内科杂志, 2025, 64(12): 1169-1186",
        "year": 2025,
        "file": "2025 国家基层糖尿病防治管理指南（2025）.pdf",
        "pages": None,  # all
        "note": "面向基层医务人员管理 18 岁及以上 2 型糖尿病患者；不是普通人群的个体诊断标准。",
        "url": "https://www.jctnb.org.cn/",
    },
    {
        "key": "internal_medicine_10",
        "title": "内科学（第10版）· 糖尿病相关章节",
        "full_title": "内科学（第10版）",
        "kind": "教材",
        "publisher": "人民卫生出版社",
        "publication": "第10版",
        "year": None,
        "file": "内科学 （第10版）.pdf",
        "pages": list(range(755, 782)),  # inclusive PDF pages 755-781
        "note": "仅裁取糖尿病及相关急症章节，用于基础知识补充，不整本入库。",
        "url": "",
    },
]

HEADER_PATTERNS = [
    re.compile(r"^fmx_\S+\s*"),
    re.compile(r"^中华内科杂志\s*2025\s*年\s*12\s*月第\s*64\s*卷第\s*12\s*期.*?(?:·\s*\d+\s*·)?\s*"),
    re.compile(r"^Chin\s*J\s*Intern\s*Med\s*,?\s*December\s*2025.*?(?:·\s*\d+\s*·)?\s*", re.I),
]


def clean_text(raw: str) -> str:
    raw = raw.replace("\u3000", " ").replace("\xa0", " ")
    # Remove running journal headers if extraction placed them on their own lines.
    lines = []
    for line in raw.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("fmx_"):
            continue
        if s.startswith("中华内科杂志 2025 年 12 月") or s.startswith("Chin J Intern Med"):
            s = re.sub(r"^.*?·\s*\d+\s*·\s*", "", s)
        if s:
            lines.append(s)
    text = " ".join(lines)
    # PDF extraction inserts visual spaces between CJK glyphs; remove them for readable quotes.
    text = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def split_chunks(text: str, max_len: int = 520, overlap: int = 100) -> list[str]:
    """Boundary-aware character windows for Chinese prose."""
    chunks: list[str] = []
    n = len(text)
    start = 0
    while start < n:
        end = min(start + max_len, n)
        if end < n:
            # Prefer to end at a full stop, semicolon or question mark.
            cut = max(text.rfind(p, start + max_len // 3, end) for p in "。！？；")
            if cut > start + 120:
                end = cut + 1
        chunk = text[start:end].strip()
        if len(chunk) >= 60:
            chunks.append(chunk)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks


def main() -> None:
    all_chunks: list[dict] = []
    for source in SOURCES:
        pdf = DATA / source["file"]
        reader = PdfReader(str(pdf), strict=False)
        pages = source["pages"] if source["pages"] else list(range(1, len(reader.pages) + 1))
        for page_no in pages:
            raw = reader.pages[page_no - 1].extract_text() or ""
            text = clean_text(raw)
            for j, chunk in enumerate(split_chunks(text)):
                all_chunks.append(
                    {
                        "source_key": source["key"],
                        "source_title": source["title"],
                        "source_kind": source["kind"],
                        "publisher": source["publisher"],
                        "publication": source["publication"],
                        "year": source["year"],
                        "pdf_page": page_no,
                        "chunk_index": j,
                        "text": chunk,
                        "citation": f"《{source['title']}》PDF 第 {page_no} 页",
                        "review_status": "自动抽取，待医学专业复核",
                    }
                )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(all_chunks, ensure_ascii=False, indent=1), encoding="utf-8")
    source_meta = [{k: v for k, v in s.items() if k != "pages"} for s in SOURCES]
    (OUT.parent / "kb_sources.json").write_text(
        json.dumps(source_meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("chunks:", len(all_chunks))
    from collections import Counter

    print(Counter(c["source_key"] for c in all_chunks))
    for c in all_chunks[:2]:
        print(c["citation"], len(c["text"]), c["text"][:140])


if __name__ == "__main__":
    main()
