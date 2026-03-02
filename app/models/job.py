import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, Text, Float, Integer, Boolean, DateTime, JSON
from sqlalchemy.orm import relationship
from app.database import Base

_uuid = lambda: uuid.uuid4().hex[:12]
_now = lambda: datetime.now(timezone.utc)


class Job(Base):
    __tablename__ = "jobs"

    id = Column(String, primary_key=True, default=_uuid)
    search_id = Column(String, index=True, nullable=False)
    search_term = Column(String)
    search_location = Column(String)

    site = Column(String, nullable=False)
    title = Column(String, nullable=False)
    company = Column(String)
    location = Column(String)
    job_url = Column(String)
    job_url_direct = Column(String)
    description = Column(Text)

    min_amount = Column(Float)
    max_amount = Column(Float)
    currency = Column(String, default="USD")
    interval = Column(String)
    salary_source = Column(String)

    job_type = Column(String)
    job_level = Column(String)
    job_function = Column(String)
    company_industry = Column(String)
    company_url = Column(String)
    date_posted = Column(String)
    is_remote = Column(Boolean, default=False)

    created_at = Column(DateTime, default=_now)

    matches = relationship("Match", back_populates="job", cascade="all, delete-orphan")
    cover_letters = relationship("CoverLetter", back_populates="job", cascade="all, delete-orphan")
