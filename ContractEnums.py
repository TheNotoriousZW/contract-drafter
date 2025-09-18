from enum import StrEnum

class ContractCategory(StrEnum):
    BUSINESS_COMMERCIAL = "Business & Commercial"
    EMPLOYMENT_HR = "Employment & HR"
    REAL_ESTATE = "Real Estate"
    FINANCE_LENDING = "Finance & Lending"
    CORPORATE_GOVERNANCE = "Corporate & Governance"
    IP_TECHNOLOGY = "Intellectual Property & Technology"
    HEALTHCARE_LIFE_SCIENCES = "Healthcare & Life Sciences"
    CONSTRUCTION_ENGINEERING = "Construction & Engineering"
    ENTERTAINMENT_MEDIA_CREATIVE = "Entertainment, Media & Creative"
    GOVERNMENT_PUBLIC_SECTOR = "Government & Public Sector"
    DISPUTE_RESOLUTION_SETTLEMENT = "Dispute Resolution & Settlement"
    PERSONAL_FAMILY = "Personal & Family"

class Status(StrEnum):
    DRAFT = 'draft'
    IN_REVIEW = 'in review'
    APPROVED = 'approved'
    DECLINED = 'declined'
    ARCHIVED = 'archived'