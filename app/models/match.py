import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, Float, DateTime, JSON, ForeignKey
from sqlalchemy.orm import relationship
from app.database import Base

_uuid = lambda: uuid.uuid4().hex[:12]
_now = lambda: datetime.now(timezone.utc)


class Match(Base):
    __tablename__ = "matches"

    id = Column(String, primary_key=True, default=_uuid)
    resume_id = Column(String, ForeignKey("resumes.id"), nullable=False)
    job_id = Column(String, ForeignKey("jobs.id"), nullable=False)

    score = Column(Float, nullable=False)
    skills_matched = Column(JSON, default=list)
    skills_missing = Column(JSON, default=list)
    reasons = Column(JSON, default=list)

    # ATS Simulation breakdown — transparent scoring
    breakdown = Column(JSON, default=dict)
    # Expected shape:
    # {
    #   "skill_score": 0.85,    "skill_weight": 0.45,
    #   "experience_score": 1.0, "experience_weight": 0.20,
    #   "title_score": 0.72,    "title_weight": 0.20,
    #   "location_score": 1.0,  "location_weight": 0.10,
    #   "salary_score": 0.5,    "salary_weight": 0.05,
    #   "keyword_gaps": ["terraform", "kubernetes"],
    #   "experience_alignment": "ideal_match" | "overqualified" | "underqualified" | "unknown"
    # }

    created_at = Column(DateTime, default=_now)

    resume = relationship("Resume", back_populates="matches")
    job = relationship("Job", back_populates="matches")
