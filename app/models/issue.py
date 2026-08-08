from datetime import datetime
from typing import TYPE_CHECKING, List, Optional
from sqlalchemy import String, Text, Float, ForeignKey, DateTime, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from geoalchemy2 import Geometry
from app.models.base import Base, TimestampMixin
from app.models.enums import IssueSeverity, IssueStatus

if TYPE_CHECKING:
    from app.models.department import Department
    from app.models.worker import Worker
    from app.models.dispatch_log import DispatchLog


class Issue(Base, TimestampMixin):
    __tablename__ = "issues"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ticket_number: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    raw_description: Mapped[str] = mapped_column(Text, nullable=False)

    department_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    severity: Mapped[IssueSeverity] = mapped_column(
        SQLEnum(IssueSeverity, name="issue_severity_enum"),
        default=IssueSeverity.MEDIUM,
        nullable=False,
        index=True,
    )
    status: Mapped[IssueStatus] = mapped_column(
        SQLEnum(IssueStatus, name="issue_status_enum"),
        default=IssueStatus.REPORTED,
        nullable=False,
        index=True,
    )

    # PostGIS Geometry: Point (longitude, latitude) with SRID 4326 and GiST spatial index
    location: Mapped[Geometry] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True),
        nullable=False,
    )
    address_text: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    citizen_contact: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Assignment details
    assigned_worker_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("workers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    assigned_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # LLM Triage Metadata
    triage_confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    triage_reasoning: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    department: Mapped[Optional["Department"]] = relationship("Department", back_populates="issues")
    assigned_worker: Mapped[Optional["Worker"]] = relationship(
        "Worker",
        back_populates="assigned_issues",
        foreign_keys=[assigned_worker_id],
    )
    dispatch_logs: Mapped[List["DispatchLog"]] = relationship(
        "DispatchLog",
        back_populates="issue",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Issue(id={self.id}, ticket='{self.ticket_number}', severity='{self.severity.value}', status='{self.status.value}')>"
