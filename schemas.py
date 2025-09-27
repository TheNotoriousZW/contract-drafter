from pydantic import BaseModel, Field, EmailStr, field_validator
from datetime import date
from ContractEnums import Status
from typing import List, Optional, Any, Literal

# ---- Enums kept lightweight so the model stays generic ----
ContractCategory = Literal[
    "Business & Commercial", "Employment & HR", "Real Estate", "Finance & Lending",
    "Corporate & Governance", "IP & Technology", "Healthcare & Life Sciences",
    "Construction & Engineering", "Entertainment & Media", "Government & Public Sector",
    "Dispute Resolution & Settlement", "Personal & Family"
]

class Contact(BaseModel):
    fullname: str
    title: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None

class Party(BaseModel):
    role: str  # free text (e.g., "Employer", "Tenant"), keep flexible
    address: Optional[str] = None
    contact: Optional[Contact] = None

class SignatureBlock(BaseModel):
    role: str
    name: str

class MoneyTerm(BaseModel):
    amount: float
    currency: str = Field("USD", min_length=3, max_length=3)

class TermLimit(BaseModel):
    months: Optional[int] = None
    days: Optional[int] = None
    auto_renew: Optional[bool] = None
    renewal_months: Optional[int] = None

class Matter(BaseModel):
    client_reference: Optional[str] = Field(None, description="Client’s internal reference")

    # Parties
    client: Party = Field(..., description="Your client / principal")
    counterparty: Party = Field(..., description="The other side")

    # Key legal settings
    effective_date: Optional[date] = None
    governing_law: Optional[str] = Field(None, description="e.g., New York, USA")
    jurisdiction: Optional[str] = Field(None, description="Venue / courts, if known")

    # Business terms / Variables (map to ContractPayload.variables)
    purpose: Optional[str] = Field(None, description="High-level purpose of the engagement")
    scope_summary: Optional[str] = Field(None, description="Short plain-English scope")
    term_limit: Optional[TermLimit] = None
    fee: Optional[MoneyTerm] = None
    payment_terms: Optional[str] = None
    deliverables: Optional[List[str]] = Field(default_factory=list)
    milestones: Optional[List[str]] = Field(default_factory=list)

    # Risk + constraints (feed directly into drafting prompts or payload variables)
    constraints: List[str] = Field(default_factory=list, description="Hard requirements (deadlines, policies, regs)")
    ip_requirements: Optional[str] = Field(None, description="Ownership, license, background IP, etc.")
    confidentiality_level: Optional[str] = Field(None, description="e.g., standard NDA, mutual NDA, HIPAA BAA")
    data_protection: Optional[str] = Field(None, description="Privacy/security constraints (e.g., SOC2, GDPR)")
    termination_preferences: Optional[str] = Field(None, description="Termination for convenience, cure periods, etc.")


    # Free-form attachments / references (links, filenames, clause keys)
    attachments: Optional[List[str]] = Field(default_factory=list)
    references: Optional[dict[str, str]] = Field(default_factory=dict)

    # Arbitrary extras for downstream systems
    extra: Optional[dict[str, Any]] = Field(default_factory=dict)


class DraftRequest(BaseModel):
    lawyer: str
    client: str
    matter: Matter
    thread_id: str | None

class ReviseRequest(BaseModel):
    draft: DraftRequest
    status: Status
    revision: str

class View(BaseModel):
    heading: str
    paragraphs: List[str]