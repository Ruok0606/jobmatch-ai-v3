from datetime import datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field


class JobType(str, Enum):
    FULLTIME = "fulltime"
    PARTTIME = "parttime"
    CONTRACT = "contract"
    INTERNSHIP = "internship"


class JobSearchRequest(BaseModel):
    search_term: str = Field(..., min_length=1)
    location: str = Field(default="")
    sites: List[str] = Field(default=["indeed", "linkedin"])
    results_wanted: int = Field(default=10, ge=1, le=50)
    hours_old: Optional[int] = Field(default=None, ge=1)
    job_type: Optional[JobType] = None
    is_remote: bool = False
    country: str = "USA"


class JobOut(BaseModel):
    id: str
    site: str
    title: str
    company: Optional[str] = None
    location: Optional[str] = None
    job_url: Optional[str] = None
    description: Optional[str] = None
    min_amount: Optional[float] = None
    max_amount: Optional[float] = None
    currency: Optional[str] = None
    interval: Optional[str] = None
    job_type: Optional[str] = None
    job_level: Optional[str] = None
    date_posted: Optional[str] = None
    is_remote: bool = False
    company_industry: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class JobSearchResponse(BaseModel):
    search_id: str
    total_jobs: int
    jobs: List[JobOut]
