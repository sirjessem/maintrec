"""Site model – a physical location hosting assets."""

from datetime import datetime, timezone

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import Base


class Site(Base):
    """A site (e.g. wind farm, solar park, battery installation)."""

    __tablename__ = "sites"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    location: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    assets = relationship("Asset", back_populates="site", lazy="select")

    @property
    def asset_count(self) -> int:
        """Number of assets registered at this site."""
        return len(self.assets)
