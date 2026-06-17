"""MaintRec ORM models – imports here register all tables with Base.metadata."""

from config.db import Base

from models.site import Site
from models.manufacturer import Manufacturer
from models.asset_type import AssetType
from models.asset import Asset
from models.case_model import Case, generate_case_number
from models.symptom import Symptom
from models.resolution import Resolution
from models.knowledge_rule import KnowledgeRule

__all__ = [
    "Base",
    "Site",
    "Manufacturer",
    "AssetType",
    "Asset",
    "Case",
    "generate_case_number",
    "Symptom",
    "Resolution",
    "KnowledgeRule",
]
