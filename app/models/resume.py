import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, Text, Integer, DateTime, JSON
from sqlalchemy.orm import relationship
from app.database import Base

_uuid = lambda: uuid.uuid4().hex[:12]
_now = lambda: datetime.now(timezone.utc)


class Resume(Base):
    __tablename__ = "resumes"

    id = Column(String, primary_key=True, default=_uuid)
    filename = Column(String, nullable=False)
    raw_text = Column(Text)

    personal_info = Column(JSON, default=dict)
    skills = Column(JSON, default=list)           # List[str] — canonical skill names
    skills_by_category = Column(JSON, default=dict)  # NEW: {category: [skills]}
    experience = Column(JSON, default=list)
    education = Column(JSON, default=list)
    certifications = Column(JSON, default=list)
    summary = Column(Text)
    current_title = Column(String)
    seniority_level = Column(String)              # NEW: "entry" | "mid" | "senior" | "lead" | "executive"
    years_experience = Column(Integer)
    career_trajectory = Column(JSON, default=list)  # NEW: inferred career path
    resume_score = Column(JSON, default=dict)

    created_at = Column(DateTime, default=_now)

    matches = relationship("Match", back_populates="resume", cascade="all, delete-orphan")
    cover_letters = relationship("CoverLetter", back_populates="resume", cascade="all, delete-orphan")
    optimized_bullets = relationship("OptimizedBullet", back_populates="resume", cascade="all, delete-orphan")
