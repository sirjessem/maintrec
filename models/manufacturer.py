"""Manufacturer model – equipment makers (e.g. Vestas, Siemens)."""

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import Base


class Manufacturer(Base):
    """An equipment manufacturer."""

    __tablename__ = "manufacturers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)

    # Relationships
    asset_types = relationship("AssetType", back_populates="manufacturer", lazy="select")
    assets = relationship("Asset", back_populates="manufacturer", lazy="select")
