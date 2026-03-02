from datetime import datetime
from typing import Dict, List, Optional, Any
from pydantic import BaseModel


class ResumePasteRequest(BaseModel):
    raw_text: str


class ResumeUpdateRequest(BaseModel):
    """Partial update for resume fields. All fields optional — only send what changed."""
    personal_info: Optional[Dict[str, Any]] = None
    skills: Optional[List[str]] = None
    experience: Optional[List[Dict[str, Any]]] = None
    education: Optional[List[Dict[str, Any]]] = None
    certifications: Optional[List[str]] = None
    summary: Optional[str] = None
    current_title: Optional[str] = None
    years_experience: Optional[int] = None


class ResumeOut(BaseModel):
    id: str
    filename: str
    personal_info: Dict[str, Any] = {}
    skills: List[str] = []
    skills_by_category: Dict[str, List[str]] = {}
    experience: List[Dict[str, Any]] = []
    education: List[Dict[str, Any]] = []
    certifications: List[str] = []
    summary: Optional[str] = None
    current_title: Optional[str] = None
    seniority_level: Optional[str] = None
    years_experience: Optional[int] = None
    career_trajectory: List[Dict[str, Any]] = []
    resume_score: Dict[str, Any] = {}
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
