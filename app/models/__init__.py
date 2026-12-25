"""ORM models. Import everything here so `Base.metadata` knows all tables."""

from app.models.agent import (
    ApprovalRequest,
    AuditLog,
    Notification,
    OptOutContact,
    OutreachMessage,
)
from app.models.assessment import Quiz, QuizAttempt
from app.models.base import (
    ApprovalStatus,
    Base,
    Budget,
    DocumentKind,
    ExperienceKind,
    ExtractionStatus,
    JobMatchStatus,
    OERFormat,
    OutreachStatus,
    QuizKind,
    RegistrationStatus,
    ResourceStatus,
    SkillLevel,
    SkillSource,
    StageStatus,
    UserStatus,
)
from app.models.career import AgentTask, AgentToolCall, CVVersion, ProfileVersion
from app.models.chat import ChatMessage
from app.models.document import Document, DocumentFile
from app.models.jobs import JobMatch, JobPosting
from app.models.oer import OERResource, OERResourceSkill
from app.models.profile import Certificate, Experience, Profile, Project
from app.models.roadmap import CalendarEvent, Registration, Resource, Roadmap, Stage
from app.models.skill import Role, RoleSkillRequirement, Skill, UserSkill
from app.models.state import AppState
from app.models.user import OAuthAccount, User

__all__ = [
    "AgentTask",
    "AgentToolCall",
    "AppState",
    "CVVersion",
    "ProfileVersion",
    "ApprovalRequest",
    "ApprovalStatus",
    "AuditLog",
    "Base",
    "Budget",
    "CalendarEvent",
    "Certificate",
    "ChatMessage",
    "Document",
    "DocumentFile",
    "DocumentKind",
    "Experience",
    "ExperienceKind",
    "ExtractionStatus",
    "JobMatch",
    "JobMatchStatus",
    "JobPosting",
    "Notification",
    "OERFormat",
    "OERResource",
    "OERResourceSkill",
    "OAuthAccount",
    "OptOutContact",
    "OutreachMessage",
    "OutreachStatus",
    "Profile",
    "Project",
    "Quiz",
    "QuizAttempt",
    "QuizKind",
    "Registration",
    "RegistrationStatus",
    "Resource",
    "ResourceStatus",
    "Roadmap",
    "Role",
    "RoleSkillRequirement",
    "Skill",
    "SkillLevel",
    "SkillSource",
    "Stage",
    "StageStatus",
    "User",
    "UserSkill",
    "UserStatus",
]
