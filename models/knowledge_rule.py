"""KnowledgeRule model – expert rules linking symptoms to recommended actions."""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.sqlite import JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import Base


class KnowledgeRule(Base):
    """A maintenance knowledge rule mapping failure modes → actions."""

    __tablename__ = "knowledge_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    rule_code: Mapped[str] = mapped_column(
        String(50), unique=True, comment='e.g. "WR-GBOX-001"'
    )
    failure_mode: Mapped[str | None] = mapped_column(String(500))
    asset_type_id: Mapped[int | None] = mapped_column(
        ForeignKey("asset_types.id"),
        comment="Nullable for rules that apply generically across asset types",
    )
    symptom_tags: Mapped[list | None] = mapped_column(
        JSON, comment='List of symptom tag strings, e.g. ["vibration_high","overheating"]'
    )
    confidence_score: Mapped[int] = mapped_column(
        Integer, server_default="70", comment="Range 0-100"
    )
    recommended_actions: Mapped[list | None] = mapped_column(
        JSON, comment='List of recommended action text strings'
    )
    resolution_pattern: Mapped[str | None] = mapped_column(
        Text, comment="Description of the typical fix / pattern"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="1")
    created_by: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    asset_type = relationship("AssetType", lazy="select")
