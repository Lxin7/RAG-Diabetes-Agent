"""Create demo users, import the v0.1 knowledge base and curated graph.

Run:  python scripts/seed_demo.py
Re-running is safe: existing usernames/documents/triples are kept.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import select  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

from app import create_app  # noqa: E402
from app.admin import import_chunks  # noqa: E402
from app.db import db  # noqa: E402
from app.models import (  # noqa: E402
    HealthPlan, HealthProfile, KGTriple, KnowledgeDocument, RiskAssessment, User,
)
from app.services import plan as plan_service  # noqa: E402
from app.services import risk as risk_service  # noqa: E402


def seed(app=None) -> None:
    app = app or create_app()
    with app.app_context():
        for username, password, is_admin in (("admin", "admin123", True), ("demo", "demo123", False)):
            if not db.scalar(select(User).where(User.username == username)):
                db.add(User(username=username, password_hash=generate_password_hash(password), is_admin=is_admin))
        db.commit()

        if not db.scalar(select(KnowledgeDocument).limit(1)):
            records = json.loads((ROOT / "data" / "processed" / "kb_chunks.json").read_text(encoding="utf-8"))
            print("knowledge import:", import_chunks(records))
        else:
            print("knowledge documents already present")

        if not db.scalar(select(KGTriple).limit(1)):
            triples = json.loads((ROOT / "data" / "processed" / "curated_kg.json").read_text(encoding="utf-8"))
            for t in triples:
                db.add(KGTriple(
                    subject=t["subject"], predicate=t["predicate"], object=t["object"],
                    source_key=t["source_key"], page=t.get("page"), evidence=t.get("evidence", ""),
                    reviewed=bool(t.get("reviewed", False)),
                ))
            db.commit()
            print("curated graph imported:", len(triples))

        demo = db.scalar(select(User).where(User.username == "demo"))
        if demo and demo.profile is None:
            profile = HealthProfile(
                user_id=demo.id, age=52, sex="male", height_cm=172, weight_kg=88,
                fasting_glucose_mmol_l=7.2, systolic_mmhg=142, diastolic_mmhg=92,
                family_history="父亲患2型糖尿病", diet_habits="外卖较多，蔬菜和水果摄入偏少",
                exercise_habits="每周快走约60分钟", activity_level="light",
            )
            db.add(profile)
            db.commit()
            print("demo profile created")
            inputs = risk_service.profile_to_inputs(profile)
            result = risk_service.predict(inputs)
            assessment = RiskAssessment(
                user_id=demo.id,
                inputs_json={"inputs": inputs, "bmi": profile.bmi, "thresholds": result["thresholds"]},
                probability=result["probability"], risk_level=result["risk_level"],
                factors_json=result["factors"], model_version=result["model_version"],
            )
            db.add(assessment)
            db.commit()
            generated = plan_service.generate_plan(db, profile, assessment)
            db.add(HealthPlan(user_id=demo.id, risk_id=assessment.id, sections_json=generated))
            db.commit()
            print("demo risk:", result["risk_level"], result["probability"])

        print("users:", db.scalar(select(User.id).where(User.username == "demo").limit(1)))
        print("documents:", db.scalar(select(KnowledgeDocument.id).limit(1)))
        print("done. accounts: demo/demo123 (user), admin/admin123 (admin)")


if __name__ == "__main__":
    seed()
