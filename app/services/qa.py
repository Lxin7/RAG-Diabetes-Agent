"""Evidence-first question answering. No unsupported final answer is released."""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy.orm import Session

from ..models import ChatMessage, ReviewCase
from .retrieval import Hit, evidence_dict, graph_related, search, tokenize, expand_query

MIN_SCORE = 1.4
MIN_COVERAGE = 0.42
MAX_EVIDENCE = 3

# Individual diagnosis/treatment decisions are deliberately out of scope for v0.1.
MEDICATION_PATTERNS = [
    r"停药", r"停止用药", r"停用", r"减药", r"减量", r"加量", r"换药", r"改药",
    r"吃多少", r"吃几片", r"几片", r"剂量", r"打多少", r"打几单位", r"胰岛素.*(单位|剂量|加|减)",
    r"怎么用药", r"用什么药", r"吃什么药", r"我能吃.{0,5}药", r"我需要吃药",
]
EMERGENCY_PATTERNS = [
    r"昏迷", r"意识不清", r"抽搐", r"呼吸困难", r"酮症酸中毒", r"晕倒",
    r"严重呕吐", r"剧烈腹痛", r"急诊", r"救命",
]
SPECIAL_PATTERNS = [r"怀孕", r"妊娠", r"哺乳", r"孕妇", r"儿童", r"小孩", r"婴儿", r" chemotherapy", r"化疗"]

# Only diabetes-relevant questions are in scope for this Q&A module.
DOMAIN_TERMS = [
    "糖尿病", "血糖", "糖化", "血红蛋白", "hba1c", "ogtt", "胰岛素", "降糖", "糖友",
    "低血糖", "高血糖", "酮症", "并发症", "糖耐量", "胰岛素抵抗", "肥胖", "超重",
    "体重", "减肥", "饮食", "运动", "锻炼", "水果", "蔬菜", "吸烟", "戒烟", "食盐",
    "二甲双胍", "降压", "血压", "血脂",
]


def safety_refusal(question: str) -> tuple[str, str] | None:
    for pattern in MEDICATION_PATTERNS:
        if re.search(pattern, question):
            return ("safety_medication", "涉及个人用药、停药或剂量调整，超出系统可提供的范围")
    for pattern in EMERGENCY_PATTERNS:
        if re.search(pattern, question):
            return ("safety_emergency", "涉及急症表现，应立即联系急救或就医")
    for pattern in SPECIAL_PATTERNS:
        if re.search(pattern, question):
            return ("special_population", "涉及特殊人群的个体化建议，当前初版知识库不作回答")
    return None


ALLOWED_SENTENCE_CHARS = re.compile(
    r"^[\u4e00-\u9fffA-Za-z0-9\u0370-\u03ff\uFF00-\uFFEF\u2070-\u209f\s·—\-–—%％＋+≤≥＜<>=.,;:/\[\]↓↑→°]+$"
)


def _valid_sentence(sentence: str) -> bool:
    if len(sentence) < 12 or not ALLOWED_SENTENCE_CHARS.match(sentence):
        return False
    if sentence.count("（") != sentence.count("）") or sentence.count("《") != sentence.count("》"):
        return False
    return len(re.findall(r"[\u4e00-\u9fff]", sentence)) >= 6


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[。！？；])", text)
    return [p.strip() for p in parts if _valid_sentence(p.strip())]


def _select_sentences(question: str, hits: list[Hit], limit: int = 3) -> list[tuple[str, int]]:
    q_tokens = set(tokenize(question, query=True))
    candidates: list[tuple[float, str, int]] = []
    for order, hit in enumerate(hits):
        for sent in _sentences(hit.text):
            s_tokens = set(tokenize(sent))
            overlap = len(q_tokens & s_tokens)
            if overlap == 0:
                continue
            score = overlap / max(len(s_tokens) ** 0.5, 1.0)
            candidates.append((score, sent, order))
    candidates.sort(key=lambda x: x[0], reverse=True)
    chosen: list[tuple[str, int]] = []
    used = set()
    for _, sent, order in candidates:
        if sent in used:
            continue
        used.add(sent)
        chosen.append((sent, order))
        if len(chosen) >= limit:
            break
    return chosen


def _format_answer(question: str, hits: list[Hit]) -> tuple[str, list[Hit]]:
    accepted = hits[:MAX_EVIDENCE]
    # The first version prefers faithful excerpts over a generated paraphrase.
    # Two short excerpts are easier to verify than a possibly-wrong summary.
    used = accepted[:1]
    lines = ["根据知识库检索到的指南/教材原文，与问题最相关的片段如下："]
    for i, hit in enumerate(used, 1):
        lines.append("")
        lines.append(f"[{i}] {hit.citation}")
        lines.append(hit.text)
    lines.append("")
    lines.append("以上内容是一般健康信息，不构成诊断或用药处方；如有不适或正在用药，请咨询医生。")
    return "\n".join(lines), used


def answer_question(session: Session, user_id: int, question: str) -> ChatMessage:
    question = (question or "").strip()
    if len(question) < 2:
        return _refuse(session, user_id, question, "empty_question", "问题过短")

    safety = safety_refusal(question)
    if safety:
        return _refuse(session, user_id, question, safety[0], safety[1])

    lowered = question.lower()
    if not any(term in lowered for term in DOMAIN_TERMS):
        return _refuse(session, user_id, question, "out_of_scope", "问题不在糖尿病相关问答范围内")

    hits = search(session, question, top_k=5)
    if not hits or hits[0].score < MIN_SCORE or hits[0].coverage < MIN_COVERAGE:
        return _refuse(
            session, user_id, question, "insufficient_evidence",
            "检索结果不足，无法找到能支持回答的指南/教材原文",
        )

    text, used_hits = _format_answer(question, hits)
    evidence = [evidence_dict(h) for h in used_hits]
    citations = [h.citation for h in used_hits]
    graph = graph_related(session, question)
    if graph:
        lines = [text, "", "知识图谱中与问题直接相关的已标注关系："]
        for triple in graph[:3]:
            lines.append(f"- {triple.subject} — {triple.predicate} → {triple.object}（PDF 第 {triple.page} 页）")
        text = "\n".join(lines)
        evidence.append({"graph": [
            {"subject": t.subject, "predicate": t.predicate, "object": t.object,
             "page": t.page, "source_key": t.source_key}
            for t in graph[:3]
        ]})
    msg = ChatMessage(
        user_id=user_id, question=question, answer=text, status="answered",
        citations_json=citations, evidence_json=evidence,
    )
    session.add(msg)
    session.commit()
    return msg


def _refuse(session: Session, user_id: int, question: str, reason_code: str, reason_text: str) -> ChatMessage:
    answer = (
        "当前知识库没有足够明确、可追溯的依据来回答这个问题。"
        "为避免给出不可靠的医学信息，本次不输出实质性回答；已记录到管理端，等待人工复核或补充资料。"
        "如涉及身体不适或用药，请及时咨询医生。"
    )
    msg = ChatMessage(
        user_id=user_id, question=question, answer=answer, status="refused",
        refusal_reason=reason_code, citations_json=[], evidence_json=[],
    )
    session.add(msg)
    session.flush()
    if question:
        session.add(ReviewCase(
            message_id=msg.id, user_id=user_id, question=question,
            reason=f"{reason_text}（{reason_code}）", status="pending",
        ))
    session.commit()
    return msg
