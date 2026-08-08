from typing import TYPE_CHECKING, List, Optional
from sqlalchemy import String, ForeignKey, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from geoalchemy2 import Geometry
from app.models.base import Base, TimestampMixin
from app.models.enums import WorkerStatus

if TYPE_CHECKING:
    from app.models.department import Department
    from app.models.issue import Issue
    from app.models.dispatch_log import DispatchLog


class Worker(Base, TimestampMixin):
    __tablename__ = "workers"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    department_id: Mapped[int] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[WorkerStatus] = mapped_column(
        SQLEnum(WorkerStatus, name="worker_status_enum"),
        default=WorkerStatus.AVAILABLE,
        nullable=False,
        index=True,
    )

    # PostGIS Geometry: Point (longitude, latitude) with SRID 4326 and GiST spatial index
    location: Mapped[Geometry] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True),
        nullable=False,
    )

    # Relationships
    department: Mapped["Department"] = relationship("Department", back_populates="workers")
    assigned_issues: Mapped[List["Issue"]] = relationship(
        "Issue",
        back_populates="assigned_worker",
        foreign_keys="Issue.assigned_worker_id",
    )
    dispatch_logs: Mapped[List["DispatchLog"]] = relationship(
        "DispatchLog",
        back_populates="worker",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Worker(id={self.id}, name='{self.name}', status='{self.status.value}', dept_id={self.department_id})>"
