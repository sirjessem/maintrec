"""MaintRec application settings using Pydantic BaseSettings."""

import os
import uuid

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application-wide settings loaded from env vars or defaults."""

    # Project root – resolves DB_PATH relative to /home/sirjessem/maintrec/
    PROJECT_ROOT: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    # Database
    DB_PATH: str = "maintrec.db"  # resolved relative to PROJECT_ROOT in db.py

    # App info
    APP_NAME: str = "MaintRec"
    HOST: str = "0.0.0.0"
    PORT: int = 8100

    # Security
    SECRET_KEY: str = uuid.uuid4().hex

    model_config = {
        "env_prefix": "MAINTREC_",
        "env_file": ".env",
        "extra": "ignore",
    }


settings = Settings()
