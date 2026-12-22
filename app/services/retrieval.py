"""Lightweight Chinese keyword retrieval over reviewed-page chunks.

The first version deliberately avoids a vector database: BM25 over Chinese
character bigrams is transparent, local, and easy to explain in the thesis.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import KGTriple, KnowledgeChunk, KnowledgeDocument

CJK_RUN = re.compile(r"[\u4e00-\u9fff]+|[A-Za-z0-9]+")

# Question words are removed from the query only; document tokens are unchanged.
STOP_PHRASES = sorted(
    [
        "请问", "可不可以", "可以吗", "能不能", "能否", "可以", "有哪些", "有什么",
        "为什么", "怎么样", "怎么", "如何", "是否", "哪些", "什么", "应该", "需要",
        "注意事项", "注意", "事项", "我们", "我的", "你们", "请问一下", "一下",
        "吗", "呢", "的", "了", "我",
    ],
    key=len, reverse=True,
)

SYNONYMS = {
    "锻炼": "运动", "体育运动": "运动", "体育活动": "运动", "体力活动": "运动",
    "体重超标": "超重肥胖", "超重": "超重 肥胖", "胖": "肥胖",
    "糖友": "糖尿病患者", "吃药": "用药 药物", "降糖": "降血糖",
    "甜品": "甜食", "甜饮料": "含糖饮料",
}

# Topic expansions are simple query-side vocabulary hints, not extra medical facts.
# They make BM25 prefer the guideline/教材 passages that actually discuss the ask.
QUERY_EXPANSIONS = {
    "运动": "运动治疗 有氧运动 抗阻 中等强度 禁忌证",
    "锻炼": "运动治疗 有氧运动 抗阻 中等强度",
    "水果": "合理膳食 低热量 高纤维 食物",
    "饮食": "医学营养治疗 合理膳食 总热量 碳水化合物 脂肪 蛋白质",
    "诊断": "诊断标准 空腹血糖 OGTT HbA1c",
    "筛查": "筛查 高危人群 35岁 每年",
    "并发症": "慢性并发症 急性并发症 视网膜 肾病 神经病变 糖尿病足",
    "低血糖": "低血糖 识别 交感神经 心悸 焦虑 出汗 头晕 手抖 饥饿 中枢神经 症状",
    "吸烟": "戒烟 吸烟 被动吸烟",
    "食盐": "食盐 钠 5克",
    "二甲双胍": "二甲双胍 降糖药 不良反应 禁忌证",
    "胰岛素": "胰岛素 适应证 低血糖 注射",
}


def normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text or "").lower()


def _strip_question_words(text: str) -> str:
    out = normalize(text)
    for word in STOP_PHRASES:
        out = out.replace(word, " ")
    return out


def tokenize(text: str, query: bool = False) -> list[str]:
    text = _strip_question_words(text) if query else normalize(text)
    result: list[str] = []
    for m in CJK_RUN.finditer(text):
        run = m.group(0)
        if re.fullmatch(r"[\u4e00-\u9fff]+", run):
            if len(run) == 1:
                result.append(run)
            else:
                result.extend(run[i:i + 2] for i in range(len(run) - 1))
        else:
            result.append(run.lower())
    return result


def expand_query(question: str) -> str:
    extra = [expanded for phrase, expanded in SYNONYMS.items() if phrase in question]
    extra += [expanded for phrase, expanded in QUERY_EXPANSIONS.items() if phrase in question]
    return question + (" " + " ".join(extra) if extra else "")


def chunk_citation(document: KnowledgeDocument, page: int | None) -> str:
    title = document.title or "知识库文档"
    return f"《{title}》PDF 第 {page} 页" if page else f"《{title}》"


@dataclass
class Hit:
    chunk_id: int
    citation: str
    title: str
    page: int
    text: str
    score: float
    coverage: float


class BM25:
    def __init__(self, texts: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.docs = [tokenize(t) for t in texts]
        self.lengths = [len(d) for d in self.docs]
        self.avgdl = sum(self.lengths) / max(len(self.docs), 1)
        self.tfs = [Counter(d) for d in self.docs]
        df: Counter[str] = Counter()
        for tf in self.tfs:
            df.update(tf.keys())
        n = len(self.docs)
        self.idf = {
            term: math.log((n - count + 0.5) / (count + 0.5) + 1.0)
            for term, count in df.items()
        }

    def search(self, question: str, top_k: int = 5) -> list[tuple[int, float]]:
        q_terms = tokenize(expand_query(question), query=True)
        if not q_terms:
            return []
        scores = []
        for i, tf in enumerate(self.tfs):
            score = 0.0
            for term in set(q_terms):
                if term not in tf:
                    continue
                f = tf[term]
                denom = f + self.k1 * (1 - self.b + self.b * self.lengths[i] / max(self.avgdl, 1e-9))
                score += self.idf.get(term, 0.0) * f * (self.k1 + 1) / max(denom, 1e-9)
            if score:
                scores.append((i, score))
        scores.sort(key=lambda x: x[1], reverse=True)
        return scores[:top_k]


def load_chunks(session: Session) -> tuple[list[KnowledgeChunk], dict[int, KnowledgeDocument]]:
    chunks = session.scalars(
        select(KnowledgeChunk).where(KnowledgeChunk.active.is_(True)).order_by(KnowledgeChunk.id)
    ).all()
    docs = {d.id: d for d in session.scalars(select(KnowledgeDocument)).all()}
    return chunks, docs


SOURCE_BOOST = {"guideline_2025": 1.30}


def search(session: Session, question: str, top_k: int = 5) -> list[Hit]:
    chunks, docs = load_chunks(session)
    if not chunks:
        return []
    index = BM25([c.text for c in chunks])
    scored = index.search(question, top_k=max(30, top_k * 4))
    # Coverage is measured on the user's own content words, not on the expanded hints.
    q_terms = set(tokenize(question, query=True))
    results: list[Hit] = []
    for idx, score in scored:
        chunk = chunks[idx]
        doc = docs.get(chunk.document_id)
        if not doc:
            continue
        tokens = set(index.docs[idx])
        coverage = len(q_terms & tokens) / max(len(q_terms), 1)
        results.append(Hit(
            chunk_id=chunk.id,
            citation=chunk_citation(doc, chunk.page),
            title=doc.title,
            page=chunk.page,
            text=chunk.text,
            score=round(float(score) * SOURCE_BOOST.get(doc.source_key, 1.0), 4),
            coverage=round(float(coverage), 4),
        ))
    results.sort(key=lambda h: h.score, reverse=True)
    return results[:top_k]


def graph_related(session: Session, question: str, limit: int = 4) -> list[KGTriple]:
    """Return curated graph facts whose entity terms are mentioned in the question.

    This is intentionally tiny and manual for the initial version. It never
    ingests auto-extracted triples without a page/evidence record.
    """
    triples = session.scalars(select(KGTriple).order_by(KGTriple.id)).all()
    q = normalize(question)
    related = []
    for triple in triples:
        if triple.subject == "糖尿病":
            # The disease name alone is too broad: require a predicate/object cue too.
            cue_terms = set(tokenize(triple.predicate + " " + triple.object, query=True))
            if len(cue_terms & set(tokenize(question, query=True))) >= 1:
                related.append(triple)
        elif triple.subject and triple.subject in q:
            related.append(triple)
        elif triple.object and triple.object in q:
            related.append(triple)
    # Prefer the most specific (longest) matched subject.
    related.sort(key=lambda t: len(t.subject or ""), reverse=True)
    return related[:limit]


def evidence_dict(hit: Hit) -> dict[str, Any]:
    return {
        "chunk_id": hit.chunk_id,
        "citation": hit.citation,
        "title": hit.title,
        "page": hit.page,
        "text": hit.text,
        "score": hit.score,
        "coverage": hit.coverage,
    }
