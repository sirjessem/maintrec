"""AssetType model – categories like wind_turbine, solar_inverter, battery_rack."""

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import Base


class AssetType(Base):
    """A type/category of asset within a manufacturer's portfolio."""

    __tablename__ = "asset_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(
        String(100), unique=True, comment='e.g. "wind_turbine","solar_inverter","battery_rack"'
    )
    display_name: Mapped[str | None] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    manufacturer_id: Mapped[int | None] = mapped_column(ForeignKey("manufacturers.id"))

    # Relationships
    manufacturer = relationship("Manufacturer", back_populates="asset_types")
    assets = relationship("Asset", back_populates="asset_type", lazy="select")
