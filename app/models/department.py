from typing import TYPE_CHECKING, List, Optional
from sqlalchemy import String, Text, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin
from app.models.enums import DepartmentType

if TYPE_CHECKING:
    from app.models.worker import Worker
    from app.models.issue import Issue


class Department(Base, TimestampMixin):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    code: Mapped[DepartmentType] = mapped_column(
        SQLEnum(DepartmentType, name="department_type_enum"),
        unique=True,
        nullable=False,
        index=True,
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    workers: Mapped[List["Worker"]] = relationship("Worker", back_populates="department", cascade="all, delete-orphan")
    issues: Mapped[List["Issue"]] = relationship("Issue", back_populates="department")

    def __repr__(self) -> str:
        return f"<Department(id={self.id}, code='{self.code.value}', name='{self.name}')>"
