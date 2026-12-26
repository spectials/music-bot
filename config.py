"""Configuration management with zero-dependency .env loading."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def load_dotenv_file(env_path: Path | None = None) -> None:
    """Load key=value pairs from .env without requiring python-dotenv."""
    target = env_path or (BASE_DIR / ".env")
    if not target.is_file():
        return
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class BotConfig:
    """Runtime configuration loaded from environment variables."""

    token: str
    default_prefix: str
    owner_ids: tuple[int, ...]
    dev_guild_id: int | None
    database_path: Path
    music_default_volume: int
    music_max_queue: int
    ffmpeg_path: str
    ss_default_required_count: int
    ss_default_target_keyword: str
    ss_ela_suspicious_threshold: float
    ss_phash_max_distance: int

    @classmethod
    def from_env(cls, env_path: Path | None = None) -> "BotConfig":
        load_dotenv_file(env_path)
        raw_owners = os.getenv("OWNER_IDS", "")
        owner_ids = tuple(
            int(part.strip())
            for part in raw_owners.split(",")
            if part.strip().isdigit()
        )
        raw_dev_guild = os.getenv("DEV_GUILD_ID", "").strip()
        dev_guild_id = int(raw_dev_guild) if raw_dev_guild.isdigit() else None

        db_raw = os.getenv("DATABASE_PATH", "data/nexus.db").strip()
        db_path = Path(db_raw)
        if not db_path.is_absolute():
            db_path = BASE_DIR / db_path

        return cls(
            token=os.getenv("DISCORD_TOKEN", "").strip(),
            default_prefix=os.getenv("DEFAULT_PREFIX", "!").strip() or "!",
            owner_ids=owner_ids,
            dev_guild_id=dev_guild_id,
            database_path=db_path,
            music_default_volume=max(1, min(200, int(os.getenv("MUSIC_DEFAULT_VOLUME", "75")))),
            music_max_queue=max(10, int(os.getenv("MUSIC_MAX_QUEUE", "250"))),
            ffmpeg_path=os.getenv("FFMPEG_PATH", "ffmpeg").strip() or "ffmpeg",
            ss_default_required_count=max(1, int(os.getenv("SS_DEFAULT_REQUIRED_COUNT", "4"))),
            ss_default_target_keyword=os.getenv("SS_DEFAULT_TARGET_KEYWORD", "z7esports.in").strip(),
            ss_ela_suspicious_threshold=float(os.getenv("SS_ELA_SUSPICIOUS_THRESHOLD", "18.5")),
            ss_phash_max_distance=int(os.getenv("SS_PHASH_MAX_DISTANCE", "6")),
        )
