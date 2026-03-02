from datetime import datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel
from app.schemas.jobs import JobOut


class ApplicationStatus(str, Enum):
    SAVED = "saved"
    APPLIED = "applied"
    INTERVIEW = "interview"
    OFFER = "offer"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class ApplicationCreate(BaseModel):
    job_id: str
    resume_id: Optional[str] = None
    cover_letter_id: Optional[str] = None
    status: ApplicationStatus = ApplicationStatus.APPLIED
    notes: str = ""


class ApplicationUpdate(BaseModel):
    status: Optional[ApplicationStatus] = None
    notes: Optional[str] = None


class ApplicationOut(BaseModel):
    id: str
    job: JobOut
    status: str
    notes: str
    resume_id: Optional[str] = None
    cover_letter_id: Optional[str] = None
    applied_date: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ApplicationListResponse(BaseModel):
    total: int
    applications: List[ApplicationOut]
