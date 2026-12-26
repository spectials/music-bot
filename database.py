"""Async SQLite persistence layer for Z7 Nexus Bot."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import aiosqlite


SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS guild_settings (
    guild_id INTEGER PRIMARY KEY,
    prefix TEXT,
    mod_log_channel_id INTEGER,
    welcome_channel_id INTEGER,
    welcome_message TEXT,
    autorole_id INTEGER,
    dj_role_id INTEGER,
    music_247 INTEGER NOT NULL DEFAULT 0,
    music_247_channel_id INTEGER,
    updated_at INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS warnings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    moderator_id INTEGER NOT NULL,
    reason TEXT NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS mod_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    target_id INTEGER NOT NULL,
    moderator_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    reason TEXT NOT NULL,
    duration_seconds INTEGER,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS giveaways (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    channel_id INTEGER NOT NULL,
    message_id INTEGER,
    host_id INTEGER NOT NULL,
    prize TEXT NOT NULL,
    description TEXT,
    winners_count INTEGER NOT NULL DEFAULT 1,
    giveaway_type TEXT NOT NULL DEFAULT 'normal',
    required_role_id INTEGER,
    bypass_role_id INTEGER,
    bonus_role_id INTEGER,
    bonus_entries INTEGER NOT NULL DEFAULT 1,
    min_account_age_days INTEGER NOT NULL DEFAULT 0,
    min_server_days INTEGER NOT NULL DEFAULT 0,
    starts_at INTEGER NOT NULL,
    ends_at INTEGER NOT NULL,
    paused INTEGER NOT NULL DEFAULT 0,
    remaining_on_pause INTEGER,
    ended INTEGER NOT NULL DEFAULT 0,
    cancelled INTEGER NOT NULL DEFAULT 0,
    winners_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS giveaway_entries (
    giveaway_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    weight INTEGER NOT NULL DEFAULT 1,
    entered_at INTEGER NOT NULL,
    PRIMARY KEY (giveaway_id, user_id),
    FOREIGN KEY (giveaway_id) REFERENCES giveaways(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS giveaway_blacklist (
    guild_id INTEGER NOT NULL,
    target_id INTEGER NOT NULL,
    target_type TEXT NOT NULL DEFAULT 'user',
    added_by INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (guild_id, target_id)
);

CREATE TABLE IF NOT EXISTS ticket_guild_config (
    guild_id INTEGER PRIMARY KEY,
    log_channel_id INTEGER,
    transcript_channel_id INTEGER,
    claim_lock INTEGER NOT NULL DEFAULT 1,
    dm_transcript INTEGER NOT NULL DEFAULT 1,
    ticket_counter INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS ticket_panels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    channel_id INTEGER,
    message_id INTEGER,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    color INTEGER NOT NULL DEFAULT 5793266,
    mode TEXT NOT NULL DEFAULT 'buttons',
    banner_url TEXT,
    created_at INTEGER NOT NULL,
    UNIQUE (guild_id, name)
);

CREATE TABLE IF NOT EXISTS ticket_panel_options (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    panel_id INTEGER NOT NULL,
    label TEXT NOT NULL,
    emoji TEXT,
    description TEXT,
    category_id INTEGER,
    support_role_id INTEGER,
    naming_format TEXT NOT NULL DEFAULT 'ticket-{num}-{user}',
    welcome_message TEXT,
    max_open_per_user INTEGER NOT NULL DEFAULT 2,
    ask_reason INTEGER NOT NULL DEFAULT 1,
    button_style TEXT NOT NULL DEFAULT 'primary',
    FOREIGN KEY (panel_id) REFERENCES ticket_panels(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    ticket_number INTEGER NOT NULL,
    channel_id INTEGER NOT NULL UNIQUE,
    panel_id INTEGER,
    option_id INTEGER,
    owner_id INTEGER NOT NULL,
    claimed_by INTEGER,
    status TEXT NOT NULL DEFAULT 'open',
    priority TEXT NOT NULL DEFAULT 'medium',
    reason TEXT,
    created_at INTEGER NOT NULL,
    closed_at INTEGER,
    closed_by INTEGER
);

CREATE TABLE IF NOT EXISTS ticket_blacklist (
    guild_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    reason TEXT,
    added_by INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (guild_id, user_id)
);

CREATE TABLE IF NOT EXISTS ss_config (
    guild_id INTEGER PRIMARY KEY,
    channel_id INTEGER,
    reward_role_id INTEGER,
    log_channel_id INTEGER,
    required_count INTEGER NOT NULL DEFAULT 4,
    target_keyword TEXT NOT NULL DEFAULT 'z7esports.in',
    strict_mode INTEGER NOT NULL DEFAULT 0,
    allow_staff_review INTEGER NOT NULL DEFAULT 1,
    enabled INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS ss_verifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    message_id INTEGER,
    channel_id INTEGER,
    attachment_url TEXT,
    sha256 TEXT NOT NULL,
    pixel_sha256 TEXT NOT NULL,
    dhash TEXT NOT NULL,
    ahash TEXT NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    image_format TEXT NOT NULL,
    ela_mean REAL NOT NULL,
    ela_max_block REAL NOT NULL,
    detected_software TEXT,
    status TEXT NOT NULL DEFAULT 'verified',
    rejection_reason TEXT,
    reviewed_by INTEGER,
    created_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ss_guild_user ON ss_verifications(guild_id, user_id, status);
CREATE INDEX IF NOT EXISTS idx_ss_guild_sha ON ss_verifications(guild_id, sha256);
CREATE INDEX IF NOT EXISTS idx_ss_guild_pxsha ON ss_verifications(guild_id, pixel_sha256);

CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    channel_id INTEGER NOT NULL,
    guild_id INTEGER,
    message TEXT NOT NULL,
    due_at INTEGER NOT NULL,
    completed INTEGER NOT NULL DEFAULT 0
);
"""


class Database:
    """Async SQLite database wrapper."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self.db_path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA_SQL)
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database is not connected")
        return self._conn

    async def execute(self, query: str, params: tuple[Any, ...] = ()) -> int:
        async with self.conn.execute(query, params) as cursor:
            await self.conn.commit()
            return cursor.lastrowid or 0

    async def fetchone(self, query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        async with self.conn.execute(query, params) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row is not None else None

    async def fetchall(self, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        async with self.conn.execute(query, params) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    # ---- Guild settings helpers ----
    async def ensure_guild(self, guild_id: int) -> dict[str, Any]:
        row = await self.fetchone("SELECT * FROM guild_settings WHERE guild_id = ?", (guild_id,))
        if row is not None:
            return row
        await self.execute(
            "INSERT OR IGNORE INTO guild_settings (guild_id, updated_at) VALUES (?, ?)",
            (guild_id, int(time.time())),
        )
        return await self.fetchone("SELECT * FROM guild_settings WHERE guild_id = ?", (guild_id,)) or {}

    async def get_prefix(self, guild_id: int | None, default_prefix: str) -> str:
        if guild_id is None:
            return default_prefix
        row = await self.fetchone("SELECT prefix FROM guild_settings WHERE guild_id = ?", (guild_id,))
        if row and row.get("prefix"):
            return str(row["prefix"])
        return default_prefix

    async def set_prefix(self, guild_id: int, prefix: str) -> None:
        await self.ensure_guild(guild_id)
        await self.execute(
            "UPDATE guild_settings SET prefix = ?, updated_at = ? WHERE guild_id = ?",
            (prefix, int(time.time()), guild_id),
        )

    # ---- SS Verification helpers ----
    async def get_ss_config(self, guild_id: int, default_required: int = 4, default_keyword: str = "z7esports.in") -> dict[str, Any]:
        row = await self.fetchone("SELECT * FROM ss_config WHERE guild_id = ?", (guild_id,))
        if row is not None:
            return row
        await self.execute(
            "INSERT OR IGNORE INTO ss_config (guild_id, required_count, target_keyword) VALUES (?, ?, ?)",
            (guild_id, default_required, default_keyword),
        )
        return await self.fetchone("SELECT * FROM ss_config WHERE guild_id = ?", (guild_id,)) or {}

    async def count_user_verified_ss(self, guild_id: int, user_id: int) -> int:
        row = await self.fetchone(
            "SELECT COUNT(*) AS cnt FROM ss_verifications WHERE guild_id = ? AND user_id = ? AND status = 'verified'",
            (guild_id, user_id),
        )
        return int(row["cnt"]) if row else 0

    # ---- Ticket counter helper ----
    async def next_ticket_number(self, guild_id: int) -> int:
        await self.execute(
            "INSERT OR IGNORE INTO ticket_guild_config (guild_id) VALUES (?)",
            (guild_id,),
        )
        await self.execute(
            "UPDATE ticket_guild_config SET ticket_counter = ticket_counter + 1 WHERE guild_id = ?",
            (guild_id,),
        )
        row = await self.fetchone(
            "SELECT ticket_counter FROM ticket_guild_config WHERE guild_id = ?",
            (guild_id,),
        )
        return int(row["ticket_counter"]) if row else 1

    # ---- JSON helper ----
    @staticmethod
    def parse_json_list(raw: str | None) -> list[Any]:
        if not raw:
            return []
        try:
            data = json.loads(raw)
            return data if isinstance(data, list) else []
        except json.JSONDecodeError:
            return []
