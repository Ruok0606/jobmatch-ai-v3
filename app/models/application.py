import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from app.database import Base

_uuid = lambda: uuid.uuid4().hex[:12]
_now = lambda: datetime.now(timezone.utc)


class Application(Base):
    __tablename__ = "applications"

    id = Column(String, primary_key=True, default=_uuid)
    job_id = Column(String, ForeignKey("jobs.id"), nullable=False)
    resume_id = Column(String, ForeignKey("resumes.id"))
    cover_letter_id = Column(String, ForeignKey("cover_letters.id"))

    status = Column(String, default="applied")
    notes = Column(Text, default="")
    applied_date = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now, onupdate=_now)
    created_at = Column(DateTime, default=_now)

    job = relationship("Job")
    resume = relationship("Resume")
    cover_letter = relationship("CoverLetter")
