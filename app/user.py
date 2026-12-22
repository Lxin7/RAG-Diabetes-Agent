"""User-facing routes: profile, risk, plan, chat, history."""
from __future__ import annotations

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from sqlalchemy import select

from .auth import user_required
from .db import db
from .models import ChatMessage, HealthPlan, HealthProfile, RiskAssessment
from .services import plan as plan_service
from .services import qa as qa_service
from .services import risk as risk_service

bp = Blueprint("user", __name__)

ACTIVITY_OPTIONS = {
    "sedentary": "久坐少动/平时活动很少",
    "light": "轻度活动（每周 1–3 天运动）",
    "moderate": "中度活动（每周 3–5 天运动）",
    "active": "高度活动（每周 6–7 天运动）",
}


def _f(name: str):
    raw = (request.form.get(name) or "").strip()
    if raw == "":
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _profile_values(profile) -> dict:
    empty = {
        "age": "", "sex": "male", "height_cm": "", "weight_kg": "",
        "fasting_glucose_mmol_l": "", "systolic_mmhg": "", "diastolic_mmhg": "",
        "family_history": "", "diet_habits": "", "exercise_habits": "", "activity_level": "light",
    }
    if not profile:
        return empty
    returned = {}
    for key in empty:
        value = getattr(profile, key, None)
        returned[key] = value if value is not None else ""
    return returned


def _latest_risk(user_id: int):
    return db.scalar(
        select(RiskAssessment).where(RiskAssessment.user_id == user_id).order_by(RiskAssessment.id.desc()).limit(1)
    )


def _plan_for_risk(risk_id: int):
    return db.scalar(
        select(HealthPlan).where(HealthPlan.risk_id == risk_id).order_by(HealthPlan.id.desc()).limit(1)
    )


def _assess_and_plan(profile):
    """Create one risk assessment and its plan in one step, returning (row, errors)."""
    inputs = risk_service.profile_to_inputs(profile)
    errors = risk_service.validate_inputs(inputs)
    if errors:
        return None, errors
    result = risk_service.predict(inputs)
    assessment = RiskAssessment(
        user_id=g.user.id,
        inputs_json={"inputs": inputs, "bmi": profile.bmi, "thresholds": result["thresholds"]},
        probability=result["probability"],
        risk_level=result["risk_level"],
        factors_json=result["factors"],
        model_version=result["model_version"],
    )
    db.add(assessment)
    db.flush()
    generated = plan_service.generate_plan(db, profile, assessment)
    db.add(HealthPlan(user_id=g.user.id, risk_id=assessment.id, sections_json=generated))
    db.commit()
    return assessment, []


@bp.route("/")
def index():
    if not g.user:
        return redirect(url_for("auth.login"))
    return redirect(url_for("admin.dashboard") if g.user.is_admin else url_for("user.dashboard"))


@bp.route("/dashboard")
@user_required
def dashboard():
    profile = g.user.profile
    return render_template("dashboard.html", profile=profile, risk=_latest_risk(g.user.id))


@bp.route("/profile", methods=["GET", "POST"])
@user_required
def profile_view():
    profile = g.user.profile
    errors = []
    values = _profile_values(profile)
    if request.method == "POST":
        values = {key: (request.form.get(key) or "").strip() for key in (
            "age", "sex", "height_cm", "weight_kg", "fasting_glucose_mmol_l", "systolic_mmhg",
            "diastolic_mmhg", "family_history", "diet_habits", "exercise_habits", "activity_level",
        )}
        for key in ("age", "height_cm", "weight_kg", "fasting_glucose_mmol_l", "systolic_mmhg", "diastolic_mmhg"):
            try:
                values[key] = float(values[key]) if values[key] != "" else None
            except ValueError:
                values[key] = None
        if values.get("sex") not in ("male", "female"):
            errors.append("请选择性别。")
        if values.get("activity_level") not in ACTIVITY_OPTIONS:
            errors.append("请选择活动水平。")
        if values.get("age") is None or not 18 <= values["age"] <= 100:
            errors.append("年龄需在 18–100 岁之间。")
        if values.get("height_cm") is None or not 100 <= values["height_cm"] <= 250:
            errors.append("身高需在 100–250 厘米之间。")
        if values.get("weight_kg") is None or not 20 <= values["weight_kg"] <= 300:
            errors.append("体重需在 20–300 公斤之间。")
        if values.get("fasting_glucose_mmol_l") is None or not 1.5 <= values["fasting_glucose_mmol_l"] <= 35:
            errors.append("空腹血糖需在 1.5–35 mmol/L 之间。")
        if values.get("systolic_mmhg") is None or not 60 <= values["systolic_mmhg"] <= 260:
            errors.append("收缩压需在 60–260 mmHg 之间。")
        if values.get("diastolic_mmhg") is None or not 30 <= values["diastolic_mmhg"] <= 160:
            errors.append("舒张压需在 30–160 mmHg 之间。")
        if not errors and values["diastolic_mmhg"] >= values["systolic_mmhg"]:
            errors.append("舒张压应低于收缩压。")
        if not errors:
            if profile is None:
                profile = HealthProfile(user_id=g.user.id)
                db.add(profile)
            profile.age = int(values["age"])
            profile.sex = values["sex"]
            profile.height_cm = float(values["height_cm"])
            profile.weight_kg = float(values["weight_kg"])
            profile.fasting_glucose_mmol_l = float(values["fasting_glucose_mmol_l"])
            profile.systolic_mmhg = int(values["systolic_mmhg"])
            profile.diastolic_mmhg = int(values["diastolic_mmhg"])
            profile.family_history = values["family_history"][:1000]
            profile.diet_habits = values["diet_habits"][:1000]
            profile.exercise_habits = values["exercise_habits"][:1000]
            profile.activity_level = values["activity_level"]
            db.commit()
            assessment, errors = _assess_and_plan(profile)
            for error in errors:
                flash(error, "danger")
            if assessment is None:
                return redirect(url_for("user.profile_view"))
            flash("健康档案已保存，已自动更新风险分级和健康方案。", "success")
            return redirect(url_for("user.risk_detail", risk_id=assessment.id))
    return render_template(
        "profile.html", values=values, profile=profile, errors=errors, activity_options=ACTIVITY_OPTIONS
    )


@bp.route("/risk", methods=["GET", "POST"])
@user_required
def risk_view():
    profile = g.user.profile
    if not profile or risk_service.required_fields_missing(profile):
        flash("请先完整填写健康档案，再进行风险预测。", "warning")
        return redirect(url_for("user.profile_view"))
    if request.method == "GET":
        latest = _latest_risk(g.user.id)
        if latest:
            return redirect(url_for("user.risk_detail", risk_id=latest.id))
    assessment, errors = _assess_and_plan(profile)
    for error in errors:
        flash(error, "danger")
    if assessment is None:
        return redirect(url_for("user.profile_view"))
    flash("已按当前档案更新风险结果和健康方案。", "success")
    return redirect(url_for("user.risk_detail", risk_id=assessment.id))


@bp.route("/risk/<int:risk_id>")
@user_required
def risk_detail(risk_id: int):
    assessment = db.get(RiskAssessment, risk_id)
    if not assessment or assessment.user_id != g.user.id:
        abort(404)
    plan = _plan_for_risk(assessment.id)
    if plan is None:
        generated = plan_service.generate_plan(db, g.user.profile, assessment)
        plan = HealthPlan(user_id=g.user.id, risk_id=assessment.id, sections_json=generated)
        db.add(plan)
        db.commit()
    factors = assessment.factors_json or []
    max_contrib = max([abs(f.get("contribution", 0)) for f in factors] or [1]) or 1
    return render_template(
        "risk_detail.html", assessment=assessment, factors=factors, max_contrib=max_contrib, plan=plan,
        thresholds=risk_service.model_metadata().get("thresholds", {}),
    )


@bp.route("/plan", methods=["GET", "POST"])
@user_required
def plan_view():
    risk = _latest_risk(g.user.id)
    if not risk:
        flash("请先完成一次风险预测，再生成个性化健康方案。", "warning")
        return redirect(url_for("user.risk_view"))
    if request.method == "POST":
        plan = plan_service.generate_plan(db, g.user.profile, risk)
        row = HealthPlan(user_id=g.user.id, risk_id=risk.id, sections_json=plan)
        db.add(row)
        db.commit()
        flash("健康方案已生成。", "success")
    return redirect(url_for("user.risk_detail", risk_id=risk.id, _anchor="plan"))


@bp.route("/chat", methods=["GET", "POST"])
@user_required
def chat_view():
    if request.method == "POST":
        question = (request.form.get("question") or "").strip()
        if not question:
            flash("请输入问题。", "warning")
        else:
            msg = qa_service.answer_question(db, g.user.id, question[:1000])
            return redirect(url_for("user.chat_view", _anchor=f"m{msg.id}"))
    messages = db.scalars(
        select(ChatMessage).where(ChatMessage.user_id == g.user.id).order_by(ChatMessage.id.desc()).limit(50)
    ).all()
    return render_template("chat.html", messages=list(reversed(messages)))


@bp.route("/history")
@user_required
def history_view():
    return redirect(url_for("user.chat_view", _anchor="history"))
