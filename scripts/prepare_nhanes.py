"""Download NHANES 2017-2018 public-use files and build the initial screening cohort.

The outcome is deliberately not defined by fasting glucose, because fasting glucose
is one of the predictors: diabetes_label = doctor-diagnosed diabetes OR HbA1c >= 6.5%.
HbA1c is NOT used as a feature. Fasting glucose is used as a feature.

Run:  python scripts/prepare_nhanes.py
"""
from __future__ import annotations

import io
import json
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw" / "nhanes" / "2017-2018"
OUT_DIR = ROOT / "data" / "processed"
BASE_URL = "https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2017/DataFiles/"
FILES = ["DEMO_J", "GLU_J", "GHB_J", "BMX_J", "BPX_J", "DIQ_J"]


def download(name: str) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    path = RAW_DIR / f"{name}.xpt"
    if path.exists() and path.stat().st_size > 1000:
        return path
    url = BASE_URL + name + ".xpt"
    req = urllib.request.Request(url, headers={"User-Agent": "graduation-project-local/1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read()
    path.write_bytes(data)
    return path


def read_file(name: str) -> pd.DataFrame:
    path = download(name)
    return pd.read_sas(io.BytesIO(path.read_bytes()), format="xport")


def main() -> None:
    frames = {name: read_file(name) for name in FILES}

    demo = frames["DEMO_J"][
        ["SEQN", "RIDAGEYR", "RIAGENDR", "RIDEXPRG", "WTMEC2YR", "SDMVPSU", "SDMVSTRA"]
    ].copy()
    demo = demo.rename(
        columns={
            "SEQN": "seqn",
            "RIDAGEYR": "age",
            "RIAGENDR": "gender_code",
            "RIDEXPRG": "pregnancy_code",
            "WTMEC2YR": "wtmec2yr",
            "SDMVPSU": "psu",
            "SDMVSTRA": "strata",
        }
    )
    demo["sex_male"] = demo["gender_code"].map({1: 1.0, 2: 0.0})

    glucose = frames["GLU_J"][["SEQN", "WTSAF2YR", "LBDGLUSI"]].rename(
        columns={"SEQN": "seqn", "WTSAF2YR": "wtsaf2yr", "LBDGLUSI": "fpg_mmol_l"}
    )
    hba1c = frames["GHB_J"][["SEQN", "LBXGH"]].rename(
        columns={"SEQN": "seqn", "LBXGH": "hba1c"}
    )
    bmi = frames["BMX_J"][["SEQN", "BMXBMI"]].rename(
        columns={"SEQN": "seqn", "BMXBMI": "bmi"}
    )
    bp = frames["BPX_J"].copy()
    sbp_cols = [c for c in bp.columns if c.startswith("BPXSY") and c[-1].isdigit()]
    dbp_cols = [c for c in bp.columns if c.startswith("BPXDI") and c[-1].isdigit()]
    for cols in (sbp_cols, dbp_cols):
        bp[cols] = bp[cols].where(bp[cols] > 0)
    bp["sbp"] = bp[sbp_cols].mean(axis=1)
    bp["dbp"] = bp[dbp_cols].mean(axis=1)
    bp = bp[["SEQN", "sbp", "dbp"]].rename(columns={"SEQN": "seqn"})
    diq = frames["DIQ_J"][["SEQN", "DIQ010"]].rename(
        columns={"SEQN": "seqn", "DIQ010": "doctor_diabetes_code"}
    )

    m = demo
    for frame in (glucose, hba1c, bmi, bp, diq):
        m = m.merge(frame, on="seqn", how="left")

    counts: dict[str, int] = {}
    counts["all_rows"] = int(len(m))
    m = m[m["age"] >= 18].copy()
    counts["age_18_plus"] = int(len(m))

    # Exclude participants whose pregnancy status is reported as "yes".
    pregnant = m["pregnancy_code"] == 1
    counts["pregnant_excluded"] = int(pregnant.sum())
    m = m[~pregnant].copy()

    # Keep only a usable binary diabetes history code. 3 is borderline, 7/9 unknown.
    m = m[m["doctor_diabetes_code"].isin([1, 2])].copy()
    m = m[m["hba1c"].notna()].copy()
    counts["known_diabetes_code_and_hba1c"] = int(len(m))

    m["doctor_diabetes"] = (m["doctor_diabetes_code"] == 1).astype(int)
    m["hba1c_ge_65"] = (m["hba1c"] >= 6.5).astype(int)
    m["diabetes_label"] = ((m["doctor_diabetes"] == 1) | (m["hba1c_ge_65"] == 1)).astype(int)

    features = ["age", "sex_male", "bmi", "sbp", "dbp", "fpg_mmol_l"]
    valid = m[features + ["diabetes_label"]].notna().all(axis=1)
    m = m[valid].copy()
    counts["complete_features_and_label"] = int(len(m))
    counts["diabetes_cases"] = int(m["diabetes_label"].sum())
    counts["diabetes_controls"] = int((m["diabetes_label"] == 0).sum())
    counts["diabetes_prevalence_pct"] = round(100 * m["diabetes_label"].mean(), 2)

    out_cols = [
        "seqn", "age", "sex_male", "bmi", "sbp", "dbp", "fpg_mmol_l", "hba1c",
        "doctor_diabetes", "hba1c_ge_65", "diabetes_label",
        "wtsaf2yr", "wtmec2yr", "psu", "strata",
    ]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / "nhanes_2017_2018_risk_cohort.csv"
    m[out_cols].to_csv(out_path, index=False)

    summary = {
        "source": "NHANES 2017-2018 public-use files, CDC/NCHS",
        "files": FILES,
        "base_url": BASE_URL,
        "cohort": "Adults (18+) with complete age, sex, BMI, blood pressure, fasting glucose, HbA1c and diabetes questionnaire; pregnant participants excluded.",
        "outcome": "diabetes_label = doctor-diagnosed diabetes (DIQ010=1) OR HbA1c >= 6.5%; borderline/unknown diagnosis codes excluded; HbA1c is NOT a feature.",
        "features": ["age", "sex_male", "bmi", "sbp", "dbp", "fpg_mmol_l"],
        "counts": counts,
        "limitations": [
            "NHANES is a cross-sectional survey; this is concurrent screening, not future-incidence prediction.",
            "Fasting glucose is a predictor and is not used to define the outcome, avoiding direct same-field label leakage.",
            "Family history was not used: DIQ175A is only asked to those who believe they are at risk and is not a general family-history measure.",
            "Model uses fasting-subsample participants; survey weights are retained in the CSV for later weighted analyses.",
            "Age is top-coded at 80 years in NHANES public release."
        ],
    }
    (OUT_DIR / "nhanes_risk_dictionary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({"output": str(out_path), "counts": counts}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
