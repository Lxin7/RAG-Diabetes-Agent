"""Deterministic lifestyle-plan generator with guideline page references."""
from __future__ import annotations

from sqlalchemy.orm import Session

from .retrieval import search

ACTIVITY_FACTOR = {"sedentary": 1.2, "light": 1.375, "moderate": 1.55, "active": 1.725}
ACTIVITY_LABEL = {
    "sedentary": "久坐少动/平时活动很少",
    "light": "轻度活动（每周 1–3 天运动）",
    "moderate": "中度活动（每周 3–5 天运动）",
    "active": "高度活动（每周 6–7 天运动）",
}

GUIDANCE_QUERY = "超重 肥胖 体重管理 合理膳食 有氧运动 抗阻 150分钟"


def _source_label(session: Session) -> str:
    hits = search(session, GUIDANCE_QUERY, top_k=1)
    return hits[0].citation if hits else "《国家基层糖尿病防治管理指南（2025）》PDF 第 9 页"


def _round50(x: float) -> int:
    return int(round(x / 50.0) * 50)


def _energy(profile) -> dict | None:
    if not (profile.age and profile.sex in ("male", "female") and profile.height_cm and profile.weight_kg):
        return None
    bmr = 10 * float(profile.weight_kg) + 6.25 * float(profile.height_cm) - 5 * int(profile.age)
    bmr += 5 if profile.sex == "male" else -161
    tdee = bmr * ACTIVITY_FACTOR.get(profile.activity_level or "light", 1.375)
    bmi = profile.bmi or 0
    high_or_medium = getattr(profile, "_current_risk_key", "medium") in ("medium", "high")
    if bmi >= 24 or high_or_medium:
        floor = 1500 if profile.sex == "male" else 1200
        low = max(floor, tdee - 500)
        high = max(floor, tdee - 300)
        if low > high:
            low = high = _round50(max(tdee - 400, floor))
    else:
        low, high = tdee - 100, tdee + 100
    return {
        "bmr": round(bmr), "tdee": round(tdee),
        "low": _round50(low), "high": _round50(high),
        "activity": ACTIVITY_LABEL.get(profile.activity_level or "light"),
    }


def generate_plan(session: Session, profile, assessment) -> dict:
    """Return a plan JSON object; set assessment key on profile for energy logic."""
    profile._current_risk_key = {"低风险": "low", "中风险": "medium", "高风险": "high"}.get(
        assessment.risk_level, "medium"
    )
    energy = _energy(profile)
    bmi = profile.bmi
    source = _source_label(session)
    sections = []

    if energy:
        sections.append({
            "heading": "每日能量摄入建议（估算）",
            "body": (
                f"按目前的身高、体重、年龄、性别和活动水平粗算，维持热量约 {energy['tdee']} kcal/日；"
                f"建议先把每日总摄入控制在约 {energy['low']}–{energy['high']} kcal 的范围内。"
                f"这是生活方式管理的起点估算，不是处方；不要自行采取极低热量饮食。"
            ),
            "source": "Mifflin–St Jeor 公式 + 活动系数（初版估算）；需在医生/营养师指导下调整。",
        })
    else:
        sections.append({
            "heading": "每日能量摄入建议（估算）",
            "body": "身高、体重、年龄、性别等资料不完整，无法计算可靠的热量范围。请先补全健康档案。",
            "source": "信息不足",
        })

    if bmi is not None and bmi >= 24:
        diet = (
            "控制总能量摄入；选择低热量、高纤维的食物（如蔬菜、水果、全谷物和豆类）；"
            "减少精制碳水化合物和高糖饮料、甜食。可以记录最近 1–3 天的饮食，以便在复诊时与医生/营养师讨论。"
        )
    else:
        diet = (
            "保持规律、均衡的日常饮食，优先选择蔬菜、全谷物和豆类，减少高糖饮料和甜食。"
            "不要因为“指标正常”而自行使用减肥药或保健品。"
        )
    sections.append({"heading": "饮食建议", "body": diet, "source": f"{source}（体重管理/合理膳食部分）"})

    if profile.exercise_habits:
        ex_note = f"你目前记录的习惯：{profile.exercise_habits}。"
    else:
        ex_note = "目前未记录运动习惯。"
    sections.append({
        "heading": "运动建议",
        "body": (
            ex_note + "指南建议每周至少 150 分钟中等强度有氧运动（如快走、跑步、游泳；可分次完成），"
            "并进行每周 2–3 次抗阻练习，两次抗阻练习间隔不少于 48 小时。"
            "从能承受的强度开始、循序渐进；如合并心血管疾病、关节问题或运动中不适，请先咨询医生。"
        ),
        "source": source,
    })
    sections.append({
        "heading": "监测与复诊",
        "body": (
            f"当前风险等级：{assessment.risk_level}。建议按医生安排复查空腹血糖、BMI 和血压，"
            "并记录变化；若出现明显不适或症状加重，请及时就医。"
        ),
        "source": source,
    })
    if profile.family_history:
        sections.append({
            "heading": "家族史备注",
            "body": f"你记录了家族史：{profile.family_history}。初版 NHANES 模型没有可靠的通用家族史变量，未将其计入模型贡献；它仍可作为与医生沟通时的背景信息。",
            "source": "当前模型限制说明",
        })

    return {
        "summary": f"{assessment.risk_level}（模型概率 {assessment.probability:.2f}），BMI {bmi if bmi is not None else '未计算'}。",
        "sections": sections,
        "notice": "本方案是一般性健康生活建议，基于已载入的指南章节和确定性规则，不构成诊断、用药处方或个体化治疗计划；用药、停药、剂量调整请咨询医生。",
        "model_version": assessment.model_version,
    }
