from datetime import datetime
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field
from app.schemas.jobs import JobOut


class MatchRequest(BaseModel):
    resume_id: str
    search_id: str
    min_score: float = Field(default=0.0, ge=0.0, le=1.0)
    # Allow users to customize scoring weights
    custom_weights: Optional[Dict[str, float]] = None
    # Example: {"skills": 0.5, "experience": 0.2, "title": 0.15, "location": 0.1, "salary": 0.05}


class MatchOut(BaseModel):
    id: str
    score: float
    job: JobOut
    skills_matched: List[str] = []
    skills_missing: List[str] = []
    reasons: List[str] = []
    breakdown: Dict[str, Any] = {}
    # ATS Simulation transparency
    keyword_gaps: List[Dict[str, Any]] = []
    experience_alignment: str = "unknown"
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class MatchResponse(BaseModel):
    total_matches: int
    matches: List[MatchOut]
    # Scoring weights used (so user sees exactly how scores were calculated)
    weights_used: Dict[str, float] = {}
