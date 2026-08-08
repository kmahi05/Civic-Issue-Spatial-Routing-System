from enum import Enum


class DepartmentType(str, Enum):
    ROADWAYS = "roadways"
    SANITATION = "sanitation"
    WATER_SEWAGE = "water_sewage"
    ELECTRICAL_LIGHTING = "electrical_lighting"


class WorkerStatus(str, Enum):
    AVAILABLE = "available"
    DISPATCHED = "dispatched"
    ON_SITE = "on_site"
    OFFLINE = "offline"


class IssueSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class IssueStatus(str, Enum):
    REPORTED = "reported"
    TRIAGED = "triaged"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CANCELLED = "cancelled"
