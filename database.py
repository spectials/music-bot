"""Async SQLite storage for screenshot verification."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

import aiosqlite

from utils.image_forensics import ForensicReport, find_perceptual_match


SCHEMA_SQL = """
PRAGMA journal_mode = WAL;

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
    attachment_id INTEGER,
    attachment_url TEXT,
    sha256 TEXT NOT NULL,
    pixel_sha256 TEXT NOT NULL,
    full_pixel_sha256 TEXT,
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
CREATE INDEX IF NOT EXISTS idx_ss_guild_id ON ss_verifications(guild_id, id);
"""

INSERT_SUBMISSION = """
INSERT INTO ss_verifications (
    guild_id, user_id, channel_id, message_id, attachment_id, attachment_url,
    sha256, pixel_sha256, full_pixel_sha256, dhash, ahash, width, height,
    image_format, ela_mean, ela_max_block, detected_software, status,
    rejection_reason, created_at
) VALUES (
    :guild_id, :user_id, :channel_id, :message_id, :attachment_id, :attachment_url,
    :sha256, :pixel_sha256, :full_pixel_sha256, :dhash, :ahash, :width, :height,
    :image_format, :ela_mean, :ela_max_block, :detected_software, :status,
    :rejection_reason, :created_at
)
"""

EXACT_MATCH = """
SELECT id, user_id, status FROM ss_verifications
WHERE status IN ('verified', 'pending')
  AND ((guild_id = ? AND sha256 = ?) OR (guild_id = ? AND full_pixel_sha256 = ?))
LIMIT 1
"""


class Database:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._conn: aiosqlite.Connection | None = None
        # Other handlers must never interleave queries in a shared transaction.
        self._lock = asyncio.Lock()

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database is not connected")
        return self._conn

    async def connect(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self.db_path, timeout=2, isolation_level=None)
        self._conn.row_factory = aiosqlite.Row
        try:
            await self.conn.executescript(SCHEMA_SQL)
            async with self._transaction():
                async with self.conn.execute("PRAGMA table_info(ss_verifications)") as cursor:
                    columns = {row["name"] for row in await cursor.fetchall()}
                # Existing 256px thumbnail hashes cannot establish full pixel equality.
                if "full_pixel_sha256" not in columns:
                    await self.conn.execute("ALTER TABLE ss_verifications ADD COLUMN full_pixel_sha256 TEXT")
                if "attachment_id" not in columns:
                    await self.conn.execute("ALTER TABLE ss_verifications ADD COLUMN attachment_id INTEGER")
                await self.conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_ss_full_pixels ON ss_verifications(guild_id, full_pixel_sha256)"
                )
                await self.conn.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS idx_ss_attachment ON ss_verifications(guild_id, attachment_id)"
                )
        except BaseException:
            await self.close()
            raise

    async def close(self) -> None:
        async with self._lock:
            if self._conn is not None:
                await self._conn.close()
                self._conn = None

    @asynccontextmanager
    async def _transaction(self) -> AsyncIterator[None]:
        """Take the SQLite writer lock before checking for duplicates, even across processes."""
        async with self._lock:
            try:
                await self.conn.execute("BEGIN IMMEDIATE")
                yield
                await self.conn.commit()
            except BaseException:
                await self.conn.rollback()
                raise

    async def execute(self, query: str, params: tuple[Any, ...] = ()) -> int:
        async with self._lock, self.conn.execute(query, params) as cursor:
            return cursor.lastrowid or 0

    async def _fetchone(self, query: str, params: tuple[Any, ...]) -> dict[str, Any] | None:
        async with self.conn.execute(query, params) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row is not None else None

    async def fetchone(self, query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        async with self._lock:
            return await self._fetchone(query, params)

    async def fetchall(self, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        async with self._lock, self.conn.execute(query, params) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def get_ss_config(
        self, guild_id: int, default_required: int = 4, default_keyword: str = "z7esports.in"
    ) -> dict[str, Any]:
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

    async def find_exact_match(
        self, guild_id: int, sha256: str, full_pixel_sha256: str | None
    ) -> dict[str, Any] | None:
        return await self.fetchone(EXACT_MATCH, (guild_id, sha256, guild_id, full_pixel_sha256 or None))

    async def record_submission(self, values: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """Return the saved submission and whether this was the first delivery."""
        guild_id = values["guild_id"]
        async with self._transaction():
            if values["attachment_id"] is not None:
                previous = await self._fetchone(
                    "SELECT * FROM ss_verifications WHERE guild_id = ? AND attachment_id = ?",
                    (guild_id, values["attachment_id"]),
                )
                if previous is not None:
                    return previous, False

            exact = await self._fetchone(
                EXACT_MATCH,
                (guild_id, values["sha256"], guild_id, values["full_pixel_sha256"] or None),
            )
            if exact:
                values = {
                    **values,
                    "status": "rejected",
                    "rejection_reason": "An identical screenshot was already submitted in this server.",
                }

            async with self.conn.execute(INSERT_SUBMISSION, values) as cursor:
                row = await self._fetchone("SELECT * FROM ss_verifications WHERE id = ?", (cursor.lastrowid,))
            assert row is not None
            return row, True

    async def review_submission(
        self, guild_id: int, submission_id: int, reviewer_id: int, approve: bool
    ) -> dict[str, Any] | None:
        """Only one moderator can resolve a pending submission in its own guild."""
        async with self._transaction():
            async with self.conn.execute(
                """
                UPDATE ss_verifications SET status = ?, reviewed_by = ?, rejection_reason = ?
                WHERE guild_id = ? AND id = ? AND status = 'pending'
                """,
                (
                    "verified" if approve else "rejected",
                    reviewer_id,
                    None if approve else "Rejected by staff.",
                    guild_id,
                    submission_id,
                ),
            ) as cursor:
                if not cursor.rowcount:
                    return None
            return await self._fetchone("SELECT * FROM ss_verifications WHERE id = ?", (submission_id,))

    async def find_similar(
        self,
        guild_id: int,
        report: ForensicReport,
        max_distance: int,
        *,
        exclude_id: int | None = None,
    ) -> tuple[dict[str, Any] | None, int]:
        """Return an advisory thumbnail or perceptual match in bounded batches."""
        skip = exclude_id or 0
        if report.pixel_sha256:
            thumbnail = await self.fetchone(
                """
                SELECT id, user_id, dhash, ahash FROM ss_verifications
                WHERE guild_id = ? AND pixel_sha256 = ? AND id != ? AND status IN ('verified', 'pending')
                LIMIT 1
                """,
                (guild_id, report.pixel_sha256, skip),
            )
            if thumbnail:
                thumbnail["thumbnail_match"] = True
                return thumbnail, 0

        best_row, best_distance = None, 999
        last_id = 0
        while True:
            rows = await self.fetchall(
                """
                SELECT id, user_id, dhash, ahash FROM ss_verifications
                WHERE guild_id = ? AND id > ? AND id != ? AND status IN ('verified', 'pending')
                ORDER BY id LIMIT 512
                """,
                (guild_id, last_id, skip),
            )
            if not rows:
                break
            last_id = rows[-1]["id"]
            near, distance = await asyncio.to_thread(find_perceptual_match, report, rows, max_distance)
            if near and distance < best_distance:
                best_row, best_distance = near, distance
                if distance == 0:
                    break
        return best_row, best_distance
