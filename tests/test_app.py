"""Smoke/integration tests for the local v0.1 Flask prototype."""
from __future__ import annotations

import uuid
import unittest
from pathlib import Path

from sqlalchemy import select

from app import create_app
from app.db import db
from app.models import (
    ChatMessage, HealthPlan, HealthProfile, KnowledgeChunk, KnowledgeDocument, ReviewCase,
    RiskAssessment, User,
)
from app.services import qa as qa_service
from app.services import risk as risk_service
from scripts.seed_demo import seed


class AppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        dbpath = Path(__file__).resolve().parents[1] / "instance" / ("test_" + uuid.uuid4().hex + ".db")
        cls.app = create_app({
            "TESTING": True, "SECRET_KEY": "test-only",
            "DATABASE_URL": "sqlite:///" + dbpath.as_posix(),
        })
        seed(cls.app)

    @classmethod
    def tearDownClass(cls):
        # A short-lived test database is left in instance/ (ignored by Git).
        pass

    def setUp(self):
        self.client = self.app.test_client()

    def login(self, username="demo", password="demo123"):
        return self.client.post("/login", data={"username": username, "password": password})

    def test_anonymous_requires_login(self):
        r = self.client.get("/dashboard")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login", r.headers["Location"])

    def test_login_and_main_pages(self):
        r = self.login()
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/dashboard"))
        for path in ["/dashboard", "/profile", "/risk", "/plan", "/chat", "/history"]:
            r = self.client.get(path, follow_redirects=True)
            self.assertEqual(r.status_code, 200, path)
        self.assertEqual(self.client.get("/history").headers["Location"], "/chat#history")

    def test_risk_and_plan_use_saved_profile(self):
        self.login()
        r = self.client.post("/risk", follow_redirects=False)
        self.assertEqual(r.status_code, 302)
        self.assertIn("/risk/", r.headers["Location"])
        with self.app.app_context():
            a = db.scalars(select(RiskAssessment).order_by(RiskAssessment.id.desc())).first()
            self.assertIn(a.risk_level, ["低风险", "中风险", "高风险"])
            self.assertTrue(a.factors_json)
            self.assertLessEqual(a.probability, 1)
            self.assertGreaterEqual(a.probability, 0)
        r = self.client.post("/plan", follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("每日能量摄入建议", r.get_data(as_text=True))
        with self.app.app_context():
            p = db.scalars(select(HealthPlan).order_by(HealthPlan.id.desc())).first()
            self.assertIn("饮食建议", [s["heading"] for s in p.sections_json["sections"]])

    def test_profile_update_validation(self):
        # use a new user so the seeded demo profile is unchanged
        username = "profile_test"
        with self.app.app_context():
            if not db.scalar(select(User).where(User.username == username)):
                from werkzeug.security import generate_password_hash
                db.add(User(username=username, password_hash=generate_password_hash("abcdef")))
                db.commit()
        self.login(username, "abcdef")
        r = self.client.get("/risk")  # no profile yet -> redirect to profile
        self.assertIn("/profile", r.headers["Location"])
        data = {
            "age": "45", "sex": "female", "height_cm": "160", "weight_kg": "65",
            "fasting_glucose_mmol_l": "5.6", "systolic_mmhg": "120", "diastolic_mmhg": "78",
            "family_history": "母亲有糖尿病", "diet_habits": "均衡", "exercise_habits": "每周快走",
            "activity_level": "light",
        }
        r = self.client.post("/profile", data=data, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("已保存", r.get_data(as_text=True))
        self.assertIn("风险与健康方案", r.get_data(as_text=True))
        with self.app.app_context():
            u = db.scalar(select(User).where(User.username == username))
            self.assertAlmostEqual(u.profile.fasting_glucose_mmol_l, 5.6)
            self.assertEqual(u.profile.bmi, 25.4)
            self.assertEqual(len(db.scalars(select(RiskAssessment).where(RiskAssessment.user_id == u.id)).all()), 1)
            self.assertEqual(len(db.scalars(select(HealthPlan).where(HealthPlan.user_id == u.id)).all()), 1)
        # invalid range must not be saved
        data["fasting_glucose_mmol_l"] = "100"
        r = self.client.post("/profile", data=data)
        self.assertEqual(r.status_code, 200)
        self.assertIn("空腹血糖需在", r.get_data(as_text=True))
        with self.app.app_context():
            u = db.scalar(select(User).where(User.username == username))
            self.assertAlmostEqual(u.profile.fasting_glucose_mmol_l, 5.6)
            self.assertEqual(len(db.scalars(select(RiskAssessment).where(RiskAssessment.user_id == u.id)).all()), 1)

    def test_role_landing_and_role_separation(self):
        r = self.login()
        self.assertTrue(r.headers["Location"].endswith("/dashboard"))
        self.assertEqual(self.client.get("/admin/").status_code, 403)
        self.client.post("/logout")
        r = self.login("admin", "admin123")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/admin/"))
        for path in ["/dashboard", "/profile", "/risk", "/plan", "/chat", "/history"]:
            r = self.client.get(path)
            self.assertEqual(r.status_code, 302, path)
            self.assertTrue(r.headers["Location"].endswith("/admin/"), path)
        home = self.client.get("/admin/").get_data(as_text=True)
        self.assertIn("管理员 · admin", home)
        self.assertIn("模型评测", home)
        self.assertIn("复核队列", home)
        self.assertNotIn("智能问答", home)

    def test_answer_with_citations_and_refusal_logging(self):
        self.login()
        r = self.client.post("/chat", data={"question": "糖尿病患者可以吃水果吗？"}, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("PDF 第", r.get_data(as_text=True))
        with self.app.app_context():
            ok = db.scalars(select(ChatMessage).where(ChatMessage.status == "answered").order_by(ChatMessage.id.desc())).first()
            self.assertIsNotNone(ok.citations_json)
            self.assertTrue(ok.citations_json)
            self.assertIn("水果", ok.answer)
        before = None
        with self.app.app_context():
            before = db.query(ReviewCase).count()
        r = self.client.post("/chat", data={"question": "二甲双胍我应该吃多少？"}, follow_redirects=True)
        self.assertIn("管理员复核", r.get_data(as_text=True))
        with self.app.app_context():
            last = db.scalars(select(ChatMessage).order_by(ChatMessage.id.desc())).first()
            self.assertEqual(last.status, "refused")
            self.assertEqual(last.refusal_reason, "safety_medication")
            self.assertEqual(db.query(ReviewCase).count(), before + 1)
        # insufficient evidence (watermelon is not in the corpus)
        self.client.post("/chat", data={"question": "糖尿病能吃西瓜吗？"}, follow_redirects=True)
        with self.app.app_context():
            last = db.scalars(select(ChatMessage).order_by(ChatMessage.id.desc())).first()
            self.assertEqual(last.status, "refused")
            self.assertEqual(last.refusal_reason, "insufficient_evidence")

    def test_admin_permission_reviews_and_kb_crud(self):
        self.login()  # demo is not admin -> 403
        self.assertEqual(self.client.get("/admin/").status_code, 403)
        self.client.post("/logout")
        r = self.login("admin", "admin123")
        self.assertTrue(r.headers["Location"].endswith("/admin/"))
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        self.assertEqual(self.client.get("/admin/kb").status_code, 200)
        # create a document, add a chunk, edit it, then delete the document
        r = self.client.post("/admin/kb/new", data={"title": "测试导入文档", "kind": "其他", "year": "2026"}, follow_redirects=False)
        self.assertEqual(r.status_code, 302)
        with self.app.app_context():
            doc = db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.title == "测试导入文档"))
            self.assertIsNotNone(doc)
            docid = doc.id
        r = self.client.post(f"/admin/kb/{docid}/chunks", data={"page": "1", "text": "这是一个用于测试知识库增删改查的示例片段，包含至少二十个字符。"}, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        with self.app.app_context():
            chunk = db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.document_id == docid)).first()
            cid = chunk.id
        r = self.client.post(f"/admin/kb/chunk/{cid}/edit", data={"page": "2", "text": "这是修改之后用于测试知识库增删改查的示例片段。"}, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        with self.app.app_context():
            self.assertEqual(db.get(KnowledgeChunk, cid).page, 2)
        r = self.client.post(f"/admin/kb/{docid}/delete", follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        with self.app.app_context():
            self.assertIsNone(db.get(KnowledgeDocument, docid))
            self.assertIsNone(db.get(KnowledgeChunk, cid))

    def test_admin_eval_page_and_retrieval_run(self):
        r = self.login("admin", "admin123")
        self.assertEqual(r.status_code, 302)
        r = self.client.get("/admin/eval")
        self.assertEqual(r.status_code, 200)
        self.assertIn("AUROC", r.get_data(as_text=True))
        r = self.client.post("/admin/eval/retrieval", follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("Hit@3", r.get_data(as_text=True))

    def test_risk_model_metadata(self):
        meta = risk_service.model_metadata()
        self.assertEqual(meta["features"], ["age", "sex_male", "bmi", "sbp", "dbp", "fpg_mmol_l"])
        self.assertNotIn("hba1c", meta["features"])
        self.assertGreater(meta["metrics"]["roc_auc"], 0.5)


if __name__ == "__main__":
    unittest.main()
