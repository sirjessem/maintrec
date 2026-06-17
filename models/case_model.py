"""Case model – a maintenance/investigation case linked to an asset."""

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func, select
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import Base


class Case(Base):
    """A maintenance case (work order / investigation) for an asset."""

    __tablename__ = "cases"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_number: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"))
    title: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(50), server_default="open",
        comment='"open"|"in_progress"|"resolved"|"closed"',
    )
    priority: Mapped[str] = mapped_column(
        String(20), server_default="medium",
        comment='"low"|"medium"|"high"|"critical"',
    )
    reported_by: Mapped[str | None] = mapped_column(String(200))
    reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_summary: Mapped[str | None] = mapped_column(Text)

    # Relationships
    asset = relationship("Asset", back_populates="cases")
    symptoms = relationship(
        "Symptom", back_populates="case", cascade="all, delete-orphan", lazy="select"
    )
    resolutions = relationship(
        "Resolution", back_populates="case", cascade="all, delete-orphan", lazy="select"
    )

    def __repr__(self) -> str:
        return f"<Case {self.case_number}: {self.title}>"


def generate_case_number(session) -> str:
    """Generate a unique case number of the form MC-{year}-{4-digit sequence}.

    Increments the highest existing sequence for the current year.
    Returns e.g. ``"MC-2026-0001"``.
    """
    year = datetime.now(timezone.utc).year
    prefix = f"MC-{year}-"

    # Find the highest case_number starting with this year's prefix
    result = session.execute(
        select(func.max(Case.case_number)).where(
            Case.case_number.like(prefix + "%")
        )
    ).scalar_one_or_none()

    if result is None:
        seq = 1
    else:
        # Extract the sequence portion (everything after the last dash)
        try:
            seq = int(result.rsplit("-", 1)[-1]) + 1
        except ValueError:
            seq = 1

    return f"MC-{year}-{seq:04d}"
