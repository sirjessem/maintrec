"""Resolution model – actions taken to resolve a case."""

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import Base


class Resolution(Base):
    """A resolution entry documenting the fix applied to a case."""

    __tablename__ = "resolutions"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"))
    resolution_text: Mapped[str | None] = mapped_column(Text)
    action_taken: Mapped[str | None] = mapped_column(
        String(100),
        comment='"component_replaced"|"software_update"|"calibration"|'
                '"investigation_only"|"remote_reset"',
    )
    parts_used: Mapped[str | None] = mapped_column(Text)
    technician_name: Mapped[str | None] = mapped_column(String(200))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Relationships
    case = relationship("Case", back_populates="resolutions")
