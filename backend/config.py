"""Configuration for the local, single-learner prototype."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.getenv("COEUS_DATA_DIR", ROOT / "data")))
    mastery_threshold: float = field(
        default_factory=lambda: float(os.getenv("COEUS_MASTERY_THRESHOLD", "0.8"))
    )
    review_days: tuple[int, ...] = field(
        default_factory=lambda: tuple(
            int(day) for day in os.getenv("COEUS_REVIEW_DAYS", "1,3,7,14,30,60").split(",")
        )
    )
    external_research: bool = field(
        default_factory=lambda: os.getenv("COEUS_EXTERNAL_RESEARCH", "true").lower() == "true"
    )
    max_upload_bytes: int = 20 * 1024 * 1024
    log_level: str = field(default_factory=lambda: os.getenv("COEUS_LOG_LEVEL", "INFO"))
    automatic_generation_recovery: bool = True
    generation_retry_limit: int = 6
    generation_retry_window_seconds: int = 24 * 60 * 60

    def __post_init__(self):
        if self.generation_retry_limit < 1 or self.generation_retry_window_seconds < 1:
            raise ValueError("Generation recovery limits must be positive.")
        if not 0 < self.mastery_threshold <= 1:
            raise ValueError("Mastery threshold must be in (0, 1].")
        if not self.review_days or any(day < 1 for day in self.review_days):
            raise ValueError("Review intervals must be positive days.")
