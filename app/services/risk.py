"""Inference + per-person contribution explanation for the NHANES baseline."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
ARTIFACT = ROOT / "artifacts" / "risk_model.joblib"
MODEL_VERSION = "NHANES-2017-2018-logreg-v0.1"

FEATURE_LABELS = {
    "age": "年龄",
    "sex_male": "性别",
    "bmi": "BMI",
    "sbp": "收缩压",
    "dbp": "舒张压",
    "fpg_mmol_l": "空腹血糖",
}


@lru_cache(maxsize=1)
def _artifact():
    return joblib.load(ARTIFACT)


def model_metadata() -> dict:
    return _artifact()["metadata"]


def required_fields_missing(profile) -> list[str]:
    missing = []
    for field in ("age", "sex", "height_cm", "weight_kg", "fasting_glucose_mmol_l", "systolic_mmhg", "diastolic_mmhg"):
        if getattr(profile, field, None) in (None, ""):
            missing.append(field)
    return missing


def validate_inputs(inputs: dict) -> list[str]:
    errors = []
    age = inputs.get("age")
    if age is not None and not 18 <= age <= 100:
        errors.append("年龄需在 18–100 岁之间")
    if inputs.get("sex") not in ("male", "female"):
        errors.append("请选择性别")
    bmi = inputs.get("bmi")
    if bmi is not None and not 12 <= bmi <= 70:
        errors.append("BMI 数值看起来不在合理范围")
    if inputs.get("sbp") is not None and not 60 <= inputs["sbp"] <= 260:
        errors.append("收缩压数值不在合理范围")
    if inputs.get("dbp") is not None and not 30 <= inputs["dbp"] <= 160:
        errors.append("舒张压数值不在合理范围")
    fpg = inputs.get("fpg_mmol_l")
    if fpg is not None and not 1.5 <= fpg <= 35:
        errors.append("空腹血糖数值不在合理范围")
    if inputs.get("sbp") is not None and inputs.get("dbp") is not None and inputs["dbp"] >= inputs["sbp"]:
        errors.append("舒张压应低于收缩压")
    return errors


def profile_to_inputs(profile) -> dict:
    return {
        "age": profile.age,
        "sex": profile.sex,
        "bmi": profile.bmi,
        "sbp": profile.systolic_mmhg,
        "dbp": profile.diastolic_mmhg,
        "fpg_mmol_l": profile.fasting_glucose_mmol_l,
    }


def predict(inputs: dict) -> dict:
    """Return probability, three-level label and top model contributions.

    contributions are log-odds contributions of the standardised inputs for
    this person. They are associations learned by the model, not causal effects.
    """
    art = _artifact()
    pipeline = art["pipeline"]
    meta = art["metadata"]
    vector = [
        float(inputs["age"]), 1.0 if inputs["sex"] == "male" else 0.0, float(inputs["bmi"]),
        float(inputs["sbp"]), float(inputs["dbp"]), float(inputs["fpg_mmol_l"]),
    ]
    array = np.array([vector], dtype=float)
    probability = float(pipeline.predict_proba(array)[0, 1])

    thresholds = meta["thresholds"]
    if probability < thresholds["low_below"]:
        level = "低风险"
    elif probability < thresholds["high_at_or_above"]:
        level = "中风险"
    else:
        level = "高风险"

    scaled = pipeline.named_steps["scale"].transform(array)[0]
    coef = pipeline.named_steps["clf"].coef_[0]
    features = meta["features"]
    factors = []
    for name, value, standardized, weight in zip(features, vector, scaled, coef):
        contribution = float(standardized * weight)
        factors.append({
            "feature": name,
            "label": FEATURE_LABELS.get(name, name),
            "value": round(float(value), 2),
            "contribution": round(contribution, 4),
            "direction": "升高相关" if contribution > 0 else "降低相关",
        })
    factors.sort(key=lambda f: abs(f["contribution"]), reverse=True)
    return {
        "probability": round(probability, 4),
        "risk_level": level,
        "factors": factors[:4],
        "all_factors": factors,
        "thresholds": thresholds,
        "model_version": MODEL_VERSION,
        "note": "低/中/高风险是初版模型的相对分级，不是临床诊断标准；模型为 NHANES 横断面数据的教学基线。",
    }
