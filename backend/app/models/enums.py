from enum import StrEnum


class UserRole(StrEnum):
    EXPERT = "EXPERT"
    INSTITUTION = "INSTITUTION"
    COMMUNITY = "COMMUNITY"
    PLATFORM_ADMIN = "PLATFORM_ADMIN"


class SelfAssignableRole(StrEnum):
    """Roles a user may choose at registration or activate later. Never PLATFORM_ADMIN."""

    EXPERT = "EXPERT"
    INSTITUTION = "INSTITUTION"
    COMMUNITY = "COMMUNITY"


class TokenType(StrEnum):
    REFRESH = "REFRESH"
    EMAIL_VERIFY = "EMAIL_VERIFY"
    PASSWORD_RESET = "PASSWORD_RESET"


class ConsentType(StrEnum):
    TERMS = "TERMS"
    PRIVACY_POLICY = "PRIVACY_POLICY"
    CONTACT_SHARING = "CONTACT_SHARING"


class VerificationClaimType(StrEnum):
    EMAIL = "EMAIL"
    IDENTITY = "IDENTITY"
    QUALIFICATION = "QUALIFICATION"
    AFFILIATION = "AFFILIATION"
    INSTITUTION = "INSTITUTION"
    COMMUNITY = "COMMUNITY"


class VerificationStatus(StrEnum):
    UNVERIFIED = "UNVERIFIED"
    PENDING = "PENDING"
    UNDER_REVIEW = "UNDER_REVIEW"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


class OrgKind(StrEnum):
    INSTITUTION = "INSTITUTION"
    COMMUNITY = "COMMUNITY"


class OrgMemberRole(StrEnum):
    OWNER = "OWNER"
    ADMIN = "ADMIN"
    MEMBER = "MEMBER"
    AFFILIATE = "AFFILIATE"


class OrgMemberStatus(StrEnum):
    INVITED = "INVITED"
    ACTIVE = "ACTIVE"
    REMOVED = "REMOVED"


class WorkMode(StrEnum):
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"
    HYBRID = "HYBRID"


class FeeType(StrEnum):
    FIXED = "FIXED"
    PER_HOUR = "PER_HOUR"
    PER_DAY = "PER_DAY"
    PER_SESSION = "PER_SESSION"
    NEGOTIABLE = "NEGOTIABLE"


class AvailabilityStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    LIMITED = "LIMITED"
    UNAVAILABLE = "UNAVAILABLE"


class DocumentPurpose(StrEnum):
    CV = "CV"
    DEGREE = "DEGREE"
    ID_PROOF = "ID_PROOF"
    AFFILIATION_LETTER = "AFFILIATION_LETTER"
    INSTITUTION_REG = "INSTITUTION_REG"
    COMMUNITY_REG = "COMMUNITY_REG"
    LOGO = "LOGO"
    AVATAR = "AVATAR"
    OTHER = "OTHER"


class DocumentScanStatus(StrEnum):
    PENDING = "PENDING"
    CLEAN = "CLEAN"
    INFECTED = "INFECTED"
    ERROR = "ERROR"
    SKIPPED_DEV = "SKIPPED_DEV"


class EmailOutboxStatus(StrEnum):
    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"
    DEAD_LETTER = "DEAD_LETTER"


class DocumentVisibility(StrEnum):
    PRIVATE = "PRIVATE"
    ADMIN_ONLY = "ADMIN_ONLY"
    CONSENT_SHARED = "CONSENT_SHARED"
    PUBLIC_ASSET = "PUBLIC_ASSET"


class ServiceStatus(StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    UNPUBLISHED = "UNPUBLISHED"


class RequirementStatus(StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    PAUSED = "PAUSED"
    CLOSED = "CLOSED"
    EXPIRED = "EXPIRED"


class ApplicationStatus(StrEnum):
    PENDING = "PENDING"
    VIEWED = "VIEWED"
    SHORTLISTED = "SHORTLISTED"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"


class InvitationStatus(StrEnum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    DECLINED = "DECLINED"
    WITHDRAWN = "WITHDRAWN"


class ConnectionStatus(StrEnum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"


class ReportStatus(StrEnum):
    OPEN = "OPEN"
    REVIEWING = "REVIEWING"
    RESOLVED = "RESOLVED"
    DISMISSED = "DISMISSED"


class ReportTargetType(StrEnum):
    USER = "USER"
    EXPERT = "EXPERT"
    ORGANIZATION = "ORGANIZATION"
    REQUIREMENT = "REQUIREMENT"
    SERVICE = "SERVICE"
    REVIEW = "REVIEW"


class SkillStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
