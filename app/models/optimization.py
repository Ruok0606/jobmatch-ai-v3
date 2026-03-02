"""Optimization model — Human-in-the-Loop bullet-point rewrite queue.

Each row represents one original resume bullet point and its AI-optimized version,
targeted at a specific job description. Users approve/reject before the bullet
is considered "finalized" for their tailored resume.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, Text, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from app.database import Base

_uuid = lambda: uuid.uuid4().hex[:12]
_now = lambda: datetime.now(timezone.utc)


class OptimizedBullet(Base):
    __tablename__ = "optimized_bullets"

    id = Column(String, primary_key=True, default=_uuid)
    resume_id = Column(String, ForeignKey("resumes.id"), nullable=False)
    job_id = Column(String, ForeignKey("jobs.id"), nullable=False)

    # Original text from the resume
    original_text = Column(Text, nullable=False)

    # AI-rewritten version aligned to the JD
    optimized_text = Column(Text, nullable=False)

    # Which keywords from the JD this bullet now targets
    targeted_keywords = Column(String)  # comma-separated

    # Section of the resume this came from (e.g. "experience", "summary")
    section = Column(String, default="experience")

    # HITL workflow
    status = Column(String, default="pending")  # pending | approved | rejected | edited
    user_edited_text = Column(Text)              # If user modified the AI suggestion
    reviewed_at = Column(DateTime)

    created_at = Column(DateTime, default=_now)

    resume = relationship("Resume", back_populates="optimized_bullets")
    job = relationship("Job")
