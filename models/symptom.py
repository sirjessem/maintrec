"""Symptom model – observed symptom logged against a case."""

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import Base


class Symptom(Base):
    """A symptom or observation recorded during a maintenance case."""

    __tablename__ = "symptoms"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"))
    symptom_text: Mapped[str | None] = mapped_column(Text, comment="Free-form description")
    symptom_tag: Mapped[str | None] = mapped_column(
        String(100),
        comment='Categorized tag e.g. "vibration_high","overheating","fault_code_XX"',
    )
    severity: Mapped[str] = mapped_column(
        String(20), server_default="moderate",
        comment='"minor"|"moderate"|"severe"',
    )
    logged_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    case = relationship("Case", back_populates="symptoms")
