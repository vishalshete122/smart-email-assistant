"""User professional profile schemas."""

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

ObjectiveType = Literal[
    "find_job",
    "find_freelance_clients",
    "find_internships",
    "business_networking",
    "other_professional_outreach",
]


class UserProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    headline: str = Field(default="", max_length=255)
    skills: List[str] = Field(default_factory=list)
    experience: str = Field(default="", max_length=6000)
    education: str = Field(default="", max_length=3000)
    professional_domain: str = Field(default="", max_length=150)
    target_job_roles: List[str] = Field(default_factory=list)
    freelance_services: List[str] = Field(default_factory=list)
    portfolio_url: str = Field(default="", max_length=500)
    linkedin_url: str = Field(default="", max_length=500)
    objective: ObjectiveType = "find_job"


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    full_name: str
    email: str
    headline: str
    skills: List[str]
    experience: str
    education: str
    professional_domain: str
    target_job_roles: List[str]
    freelance_services: List[str]
    portfolio_url: str
    linkedin_url: str
    objective: str
    resume_filename: Optional[str] = None
    resume_excerpt: str = ""
    updated_at: datetime
