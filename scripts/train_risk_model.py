"""Train the initial NHANES screening baseline and write a reproducible model card.

Run:  python scripts/train_risk_model.py
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score, average_precision_score, brier_score_loss, confusion_matrix,
    f1_score, precision_score, recall_score, roc_auc_score, roc_curve,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed" / "nhanes_2017_2018_risk_cohort.csv"
ARTIFACTS = ROOT / "artifacts"
ARTIFACTS.mkdir(exist_ok=True)
FEATURES = ["age", "sex_male", "bmi", "sbp", "dbp", "fpg_mmol_l"]
FEATURE_LABELS = {
    "age": "年龄", "sex_male": "男性", "bmi": "BMI", "sbp": "收缩压",
    "dbp": "舒张压", "fpg_mmol_l": "空腹血糖",
}
SEED = 42


def main() -> None:
    df = pd.read_csv(DATA)
    X = df[FEATURES].astype(float)
    y = df["diabetes_label"].astype(int)

    from sklearn.model_selection import train_test_split
    X_train, X_temp, y_train, y_temp = train_test_split(
        X, y, test_size=0.30, random_state=SEED, stratify=y
    )
    X_valid, X_test, y_valid, y_test = train_test_split(
        X_temp, y_temp, test_size=0.50, random_state=SEED, stratify=y_temp
    )

    pipe = Pipeline([
        ("scale", StandardScaler()),
        ("clf", LogisticRegression(max_iter=2000, class_weight="balanced", random_state=SEED)),
    ])
    X_train_np, X_valid_np, X_test_np = X_train.to_numpy(), X_valid.to_numpy(), X_test.to_numpy()
    pipe.fit(X_train_np, y_train)
    valid_prob = pipe.predict_proba(X_valid_np)[:, 1]
    test_prob = pipe.predict_proba(X_test_np)[:, 1]

    # Provisional three-level cut-offs from the validation split:
    # high = Youden-optimal threshold for a screening flag; medium = half of it.
    fpr, tpr, thresholds = roc_curve(y_valid, valid_prob)
    j = tpr - fpr
    high = float(thresholds[int(np.argmax(j))])
    high = float(min(max(high, 0.20), 0.80))
    medium = round(high / 2, 3)
    high = round(high, 3)
    thresholds = {"low_below": medium, "high_at_or_above": high}

    pred = (test_prob >= high).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_test, pred, labels=[0, 1]).ravel()
    accuracy = accuracy_score(y_test, pred)
    metrics = {
        "n_train": int(len(X_train)), "n_validation": int(len(X_valid)), "n_test": int(len(X_test)),
        "test_positive": int(y_test.sum()), "test_prevalence_pct": round(100 * float(y_test.mean()), 2),
        "positive_definition": "doctor-diagnosed diabetes OR HbA1c >= 6.5%",
        "model": "StandardScaler + LogisticRegression(class_weight=balanced)",
        "thresholds": thresholds,
        "accuracy": round(float(accuracy), 4),
        "precision": round(float(precision_score(y_test, pred, zero_division=0)), 4),
        "recall_sensitivity": round(float(recall_score(y_test, pred)), 4),
        "specificity": round(float(tn / (tn + fp)) if (tn + fp) else 0.0, 4),
        "f1": round(float(f1_score(y_test, pred)), 4),
        "roc_auc": round(float(roc_auc_score(y_test, test_prob)), 4),
        "average_precision": round(float(average_precision_score(y_test, test_prob)), 4),
        "brier": round(float(brier_score_loss(y_test, test_prob)), 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
    }

    # Measure single-row prediction latency (CPU, current machine).
    single = X_test_np[[0]]
    for _ in range(20):
        pipe.predict_proba(single)
    lat = []
    for _ in range(300):
        t0 = time.perf_counter()
        pipe.predict_proba(single)
        lat.append((time.perf_counter() - t0) * 1000)
    metrics["latency_ms"] = {
        "p50": round(float(np.percentile(lat, 50)), 3),
        "p95": round(float(np.percentile(lat, 95)), 3),
        "mean": round(float(np.mean(lat)), 3),
    }

    scaler = pipe.named_steps["scale"]
    coef = pipe.named_steps["clf"].coef_[0]
    metadata = {
        "features": FEATURES,
        "feature_labels": FEATURE_LABELS,
        "coefficients_standardized": {f: round(float(c), 5) for f, c in zip(FEATURES, coef)},
        "intercept": round(float(pipe.named_steps["clf"].intercept_[0]), 5),
        "thresholds": thresholds,
        "metrics": metrics,
        "trained_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "limitations": [
            "初版教学/毕业设计基线，不是经过临床验证的正式筛查工具。",
            "NHANES 2017-2018 为横断面调查，结局为自报医生诊断或 HbA1c≥6.5%，不能解释为未来发病风险。",
            "未把 HbA1c 放进特征；空腹血糖进入模型，但未参与结局定义。",
            "家族史、饮食和运动未进入当前模型：该周期 NHANES 没有适用于全样本的家族史变量。",
            "概率尚未做临床校准，低/中/高阈值为初版暂定，需外部验证。"
        ],
    }
    joblib.dump({"pipeline": pipe, "metadata": metadata}, ARTIFACTS / "risk_model.joblib")
    (ARTIFACTS / "risk_metrics.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print("thresholds", thresholds)
    print("coefficients", metadata["coefficients_standardized"])


if __name__ == "__main__":
    main()
