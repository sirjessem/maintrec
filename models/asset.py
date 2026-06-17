"""Asset model – an individual piece of equipment at a site."""

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.sqlite import JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import Base


class Asset(Base):
    """A single asset (turbine, inverter, battery rack, etc.) registered at a site."""

    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id"))
    asset_type_id: Mapped[int] = mapped_column(ForeignKey("asset_types.id"))
    manufacturer_id: Mapped[int | None] = mapped_column(ForeignKey("manufacturers.id"))
    serial_number: Mapped[str | None] = mapped_column(String(100))
    tag_name: Mapped[str | None] = mapped_column(String(100), comment='e.g. "WT-01"')
    attributes: Mapped[dict | None] = mapped_column(
        JSON, comment='Flexible fields like rated_power_kw, installed_date'
    )
    status: Mapped[str] = mapped_column(
        String(50), server_default="active",
        comment='"active"|"decommissioned"|"under_repair"',
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    site = relationship("Site", back_populates="assets")
    asset_type = relationship("AssetType", back_populates="assets")
    manufacturer = relationship("Manufacturer", back_populates="assets")
    cases = relationship(
        "Case",
        back_populates="asset",
        cascade="all, delete-orphan",
        lazy="select",
    )
