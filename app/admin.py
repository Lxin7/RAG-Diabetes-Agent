"""Admin routes: knowledge base CRUD/import, review queue, evaluation display."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from sqlalchemy import func, select

from .auth import admin_required
from .db import db
from .models import (
    ChatMessage, EvalRun, KGTriple, KnowledgeChunk, KnowledgeDocument, ReviewCase, RiskAssessment, User,
)
from .services import risk as risk_service

bp = Blueprint("admin", __name__, url_prefix="/admin")


def import_chunks(records: list[dict]) -> dict:
    """Import an array of chunk records; create missing documents by source_key."""
    if not isinstance(records, list) or not records:
        raise ValueError("导入文件必须是 JSON 数组，且至少有一条记录。")
    created = 0
    skipped = 0
    docs_created = 0
    doc_cache: dict[str, KnowledgeDocument] = {}
    for index, rec in enumerate(records):
        if not isinstance(rec, dict):
            raise ValueError(f"第 {index + 1} 条不是对象。")
        text = (rec.get("text") or "").strip()
        if len(text) < 20:
            raise ValueError(f"第 {index + 1} 条 text 少于 20 个字符。")
        try:
            page = int(rec.get("pdf_page") or rec.get("page"))
        except (TypeError, ValueError):
            raise ValueError(f"第 {index + 1} 条缺少有效页码。")
        key = str(rec.get("source_key") or "").strip()
        if not key:
            key = "manual_" + uuid4().hex[:10]
        doc = doc_cache.get(key) or db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.source_key == key))
        if doc is None:
            title = str(rec.get("source_title") or rec.get("title") or key)[:255]
            doc = KnowledgeDocument(
                source_key=key, title=title, kind=str(rec.get("source_kind") or rec.get("kind") or "指南"),
                publisher=str(rec.get("publisher") or ""), publication=str(rec.get("publication") or ""),
                year=rec.get("year"), url=str(rec.get("url") or ""), note=str(rec.get("note") or ""),
            )
            db.add(doc)
            db.flush()
            docs_created += 1
        doc_cache[key] = doc
        # The same page/text in the same document is treated as a duplicate on re-import.
        duplicate = any(c.page == page and c.text == text for c in doc.chunks)
        if duplicate:
            skipped += 1
            continue
        idx = rec.get("chunk_index")
        if idx is None:
            idx = len(doc.chunks) + created
        db.add(KnowledgeChunk(
            document_id=doc.id, page=page, chunk_index=int(idx), text=text,
            section=str(rec.get("section") or ""),
            review_status=str(rec.get("review_status") or "自动抽取，待医学专业复核"),
        ))
        db.flush()
        created += 1
    db.commit()
    return {"created": created, "skipped": skipped, "docs_created": docs_created}


@bp.route("/")
@admin_required
def dashboard():
    stats = {
        "users": db.scalar(select(func.count()).select_from(User)),
        "docs": db.scalar(select(func.count()).select_from(KnowledgeDocument)),
        "chunks": db.scalar(select(func.count()).select_from(KnowledgeChunk)),
        "triples": db.scalar(select(func.count()).select_from(KGTriple)),
        "pending_reviews": db.scalar(select(func.count()).select_from(ReviewCase).where(ReviewCase.status == "pending")),
        "risk_assessments": db.scalar(select(func.count()).select_from(RiskAssessment)),
    }
    return render_template("admin_dashboard.html", stats=stats)


@bp.route("/kb")
@admin_required
def kb():
    docs = db.scalars(select(KnowledgeDocument).order_by(KnowledgeDocument.id)).all()
    return render_template("admin_kb.html", docs=docs)


@bp.route("/kb/new", methods=["POST"])
@admin_required
def kb_new_doc():
    title = (request.form.get("title") or "").strip()
    if not title:
        flash("请填写文档标题。", "danger")
        return redirect(url_for("admin.kb"))
    doc = KnowledgeDocument(
        source_key="manual_" + uuid4().hex[:10], title=title[:255],
        kind=(request.form.get("kind") or "指南")[:30],
        publisher=(request.form.get("publisher") or "")[:255],
        publication=(request.form.get("publication") or "")[:255],
        year=int(request.form["year"]) if (request.form.get("year") or "").isdigit() else None,
        url=(request.form.get("url") or "")[:500], note=(request.form.get("note") or "")[:1000],
    )
    db.add(doc)
    db.commit()
    flash("文档已创建，现在可以添加或导入片段。", "success")
    return redirect(url_for("admin.kb_doc", doc_id=doc.id))


@bp.route("/kb/<int:doc_id>")
@admin_required
def kb_doc(doc_id: int):
    doc = db.get(KnowledgeDocument, doc_id)
    if not doc:
        from flask import abort
        abort(404)
    return render_template("admin_kb_doc.html", doc=doc)


@bp.route("/kb/<int:doc_id>/chunks", methods=["POST"])
@admin_required
def kb_add_chunk(doc_id: int):
    doc = db.get(KnowledgeDocument, doc_id)
    if not doc:
        from flask import abort
        abort(404)
    text = (request.form.get("text") or "").strip()
    try:
        page = int(request.form.get("page"))
    except ValueError:
        page = 0
    if page < 1 or len(text) < 20:
        flash("请填写有效页码和至少 20 个字符的片段文字。", "danger")
        return redirect(url_for("admin.kb_doc", doc_id=doc_id))
    db.add(KnowledgeChunk(
        document_id=doc.id, page=page, chunk_index=len(doc.chunks), text=text,
        section=(request.form.get("section") or "")[:255],
    ))
    db.commit()
    flash("片段已添加。", "success")
    return redirect(url_for("admin.kb_doc", doc_id=doc_id))


@bp.route("/kb/chunk/<int:chunk_id>/edit", methods=["POST"])
@admin_required
def kb_edit_chunk(chunk_id: int):
    chunk = db.get(KnowledgeChunk, chunk_id)
    if not chunk:
        from flask import abort
        abort(404)
    text = (request.form.get("text") or "").strip()
    try:
        page = int(request.form.get("page"))
    except ValueError:
        page = 0
    if page < 1 or len(text) < 20:
        flash("页码无效或片段少于 20 个字符。", "danger")
    else:
        chunk.page = page
        chunk.text = text
        chunk.section = (request.form.get("section") or "")[:255]
        db.commit()
        flash("片段已更新。", "success")
    return redirect(url_for("admin.kb_doc", doc_id=chunk.document_id))


@bp.route("/kb/chunk/<int:chunk_id>/delete", methods=["POST"])
@admin_required
def kb_delete_chunk(chunk_id: int):
    chunk = db.get(KnowledgeChunk, chunk_id)
    if chunk:
        doc_id = chunk.document_id
        db.delete(chunk)
        db.commit()
        flash("片段已删除。", "success")
        return redirect(url_for("admin.kb_doc", doc_id=doc_id))
    return redirect(url_for("admin.kb"))


@bp.route("/kb/<int:doc_id>/delete", methods=["POST"])
@admin_required
def kb_delete_doc(doc_id: int):
    doc = db.get(KnowledgeDocument, doc_id)
    if doc:
        for triple in db.scalars(select(KGTriple).where(KGTriple.source_key == doc.source_key)).all():
            db.delete(triple)
        db.delete(doc)
        db.commit()
        flash("文档及片段已删除。", "success")
    return redirect(url_for("admin.kb"))


@bp.route("/kb/import", methods=["POST"])
@admin_required
def kb_import():
    raw = ""
    upload = request.files.get("file")
    if upload and upload.filename:
        raw = upload.read().decode("utf-8-sig", errors="replace")
    else:
        raw = request.form.get("json_text") or ""
    if not raw.strip():
        flash("请选择 JSON 文件或粘贴记录数组。", "danger")
        return redirect(url_for("admin.kb"))
    try:
        records = json.loads(raw)
        result = import_chunks(records)
        flash(f"导入完成：新增 {result['created']} 个片段，跳过重复 {result['skipped']} 个，新建文档 {result['docs_created']} 个。", "success")
    except (ValueError, json.JSONDecodeError) as exc:
        flash(f"导入失败：{exc}", "danger")
    return redirect(url_for("admin.kb"))


@bp.route("/reviews")
@admin_required
def reviews():
    rows = db.scalars(select(ReviewCase).order_by(ReviewCase.id.desc()).limit(300)).all()
    return render_template("admin_reviews.html", reviews=rows)


@bp.route("/reviews/<int:review_id>/resolve", methods=["POST"])
@admin_required
def review_resolve(review_id: int):
    row = db.get(ReviewCase, review_id)
    if not row:
        from flask import abort
        abort(404)
    status = request.form.get("status")
    if status not in ("reviewed", "dismissed"):
        status = "reviewed"
    row.status = status
    row.admin_note = (request.form.get("note") or "")[:2000]
    row.reviewer_id = g_user_id()
    row.resolved_at = datetime.now()
    db.commit()
    flash("复核记录已更新。", "success")
    return redirect(url_for("admin.reviews"))


def g_user_id() -> int:
    from flask import g
    return g.user.id


@bp.route("/eval", methods=["GET"])
@admin_required
def evaluation():
    metrics_path = Path(current_app.root_path).parent / "artifacts" / "risk_metrics.json"
    risk_metrics = json.loads(metrics_path.read_text(encoding="utf-8")) if metrics_path.exists() else {}
    run = db.scalar(select(EvalRun).where(EvalRun.kind == "retrieval").order_by(EvalRun.id.desc()).limit(1))
    return render_template("admin_eval.html", risk_metrics=risk_metrics, retrieval=run)


@bp.route("/eval/retrieval", methods=["POST"])
@admin_required
def evaluate_retrieval():
    from scripts.eval_retrieval import evaluate_retrieval as run_eval
    result = run_eval(db)
    db.add(EvalRun(kind="retrieval", summary_json=result["summary"], detail_json=result["detail"]))
    db.commit()
    flash("关键词检索评测已重新运行并保存。", "success")
    return redirect(url_for("admin.evaluation"))
