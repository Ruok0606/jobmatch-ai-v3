from datetime import datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field


# ── Cover Letter ────────────────────────────────────────

class CoverLetterTone(str, Enum):
    PROFESSIONAL = "professional"
    CASUAL = "casual"
    ENTHUSIASTIC = "enthusiastic"
    FORMAL = "formal"


class CoverLetterRequest(BaseModel):
    resume_id: str
    job_id: str
    tone: CoverLetterTone = CoverLetterTone.PROFESSIONAL
    brand_voice: Optional[str] = Field(default=None, max_length=200,
        description="Custom brand voice description, e.g. 'Concise and technical, like Stripe's engineering blog'")
    custom_instructions: Optional[str] = Field(default=None, max_length=500)


class CoverLetterOut(BaseModel):
    id: str
    body: str
    tone: str
    brand_voice: Optional[str] = None
    generation_method: str
    job_title: Optional[str] = None
    company: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Resume Optimization (Bullet Rewriting) ──────────────

class OptimizeRequest(BaseModel):
    resume_id: str
    job_id: str
    sections: List[str] = Field(default=["experience", "summary"],
        description="Which resume sections to optimize")


class BulletStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EDITED = "edited"


class OptimizedBulletOut(BaseModel):
    id: str
    original_text: str
    optimized_text: str
    targeted_keywords: Optional[str] = None
    section: str
    status: str
    user_edited_text: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class OptimizeResponse(BaseModel):
    total_bullets: int
    bullets: List[OptimizedBulletOut]
    job_title: Optional[str] = None
    company: Optional[str] = None


class BulletReviewRequest(BaseModel):
    """HITL approval/rejection of an optimized bullet."""
    status: BulletStatus
    edited_text: Optional[str] = Field(default=None,
        description="If status=edited, the user's modified version")
