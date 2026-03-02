import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from app.database import Base

_uuid = lambda: uuid.uuid4().hex[:12]
_now = lambda: datetime.now(timezone.utc)


class CoverLetter(Base):
    __tablename__ = "cover_letters"

    id = Column(String, primary_key=True, default=_uuid)
    resume_id = Column(String, ForeignKey("resumes.id"), nullable=False)
    job_id = Column(String, ForeignKey("jobs.id"), nullable=False)

    body = Column(Text, nullable=False)
    tone = Column(String, default="professional")
    brand_voice = Column(String)         # NEW: custom brand voice profile name
    generation_method = Column(String)

    created_at = Column(DateTime, default=_now)

    resume = relationship("Resume", back_populates="cover_letters")
    job = relationship("Job", back_populates="cover_letters")
