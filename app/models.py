"""Database models for the initial local diabetes-screening assistant."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, relationship


def utcnow() -> datetime:
    # Local naive time: the prototype is displayed only on this computer.
    return datetime.now()


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    is_admin = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=utcnow)

    profile = relationship(
        "HealthProfile", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class HealthProfile(Base):
    __tablename__ = "health_profiles"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    age = Column(Integer)
    sex = Column(String(10))  # male / female
    height_cm = Column(Float)
    weight_kg = Column(Float)
    fasting_glucose_mmol_l = Column(Float)
    systolic_mmhg = Column(Integer)
    diastolic_mmhg = Column(Integer)
    family_history = Column(Text, default="")
    diet_habits = Column(Text, default="")
    exercise_habits = Column(Text, default="")
    activity_level = Column(String(20), default="light")  # sedentary/light/moderate/active
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="profile")

    @property
    def bmi(self) -> float | None:
        if self.height_cm and self.weight_kg and self.height_cm > 0:
            return round(self.weight_kg / (self.height_cm / 100) ** 2, 1)
        return None

    @property
    def bmi_class(self) -> str:
        bmi = self.bmi
        if bmi is None:
            return "未计算"
        if bmi < 18.5:
            return "偏瘦"
        if bmi < 24:
            return "正常范围"
        if bmi < 28:
            return "超重"
        return "肥胖"


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    inputs_json = Column(JSON, nullable=False)
    probability = Column(Float, nullable=False)
    risk_level = Column(String(20), nullable=False)
    factors_json = Column(JSON, nullable=False)
    model_version = Column(String(80), nullable=False)
    created_at = Column(DateTime, default=utcnow)


class HealthPlan(Base):
    __tablename__ = "health_plans"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    risk_id = Column(Integer, ForeignKey("risk_assessments.id"), nullable=True)
    sections_json = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=utcnow)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False, default="")
    status = Column(String(20), nullable=False)  # answered / refused
    refusal_reason = Column(String(200), default="")
    citations_json = Column(JSON, nullable=False, default=list)
    evidence_json = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime, default=utcnow)


class ReviewCase(Base):
    __tablename__ = "review_cases"

    id = Column(Integer, primary_key=True)
    message_id = Column(Integer, ForeignKey("chat_messages.id"), nullable=False, unique=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    question = Column(Text, nullable=False)
    reason = Column(String(200), nullable=False)
    status = Column(String(20), nullable=False, default="pending")  # pending / reviewed / dismissed
    admin_note = Column(Text, default="")
    reviewer_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=utcnow)
    resolved_at = Column(DateTime, nullable=True)


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id = Column(Integer, primary_key=True)
    source_key = Column(String(64), unique=True, nullable=False, index=True)
    title = Column(String(255), nullable=False)
    kind = Column(String(30), default="指南")
    publisher = Column(String(255), default="")
    publication = Column(String(255), default="")
    year = Column(Integer)
    url = Column(String(500), default="")
    note = Column(Text, default="")
    created_at = Column(DateTime, default=utcnow)

    chunks = relationship(
        "KnowledgeChunk", back_populates="document", cascade="all, delete-orphan",
        order_by="KnowledgeChunk.id",
    )


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"

    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("knowledge_documents.id"), nullable=False, index=True)
    page = Column(Integer, nullable=False)
    chunk_index = Column(Integer, default=0)
    text = Column(Text, nullable=False)
    section = Column(String(255), default="")
    active = Column(Boolean, default=True)
    review_status = Column(String(100), default="自动抽取，待医学专业复核")
    created_at = Column(DateTime, default=utcnow)

    document = relationship("KnowledgeDocument", back_populates="chunks")


class KGTriple(Base):
    __tablename__ = "kg_triples"

    id = Column(Integer, primary_key=True)
    subject = Column(String(100), nullable=False)
    predicate = Column(String(100), nullable=False)
    object = Column(String(255), nullable=False)
    source_key = Column(String(64), nullable=False)
    page = Column(Integer)
    evidence = Column(Text, default="")
    reviewed = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)


class EvalRun(Base):
    __tablename__ = "eval_runs"

    id = Column(Integer, primary_key=True)
    kind = Column(String(30), nullable=False)
    summary_json = Column(JSON, nullable=False)
    detail_json = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime, default=utcnow)
