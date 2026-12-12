"""Settings read from environment variables (see .env.example)."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    mongo_uri: str
    mongo_db: str


def load_settings() -> Settings:
    return Settings(
        mongo_uri=os.environ["MONGO_URI"],
        mongo_db=os.environ["MONGO_DB"],
    )
