"""Persistence regressions for retries, concurrent submissions and old installations."""

import asyncio
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from database import Database, SCHEMA_SQL


def submission(**changes):
    return {
        "guild_id": 10, "user_id": 50, "message_id": 8, "channel_id": 3,
        "attachment_id": 2, "attachment_url": None,
        "sha256": "file", "pixel_sha256": "thumbnail", "full_pixel_sha256": "pixels",
        "dhash": "0123456789abcdef", "ahash": "fedcba9876543210",
        "width": 1080, "height": 2000, "image_format": "PNG",
        "ela_mean": 0, "ela_max_block": 0, "detected_software": None,
        "status": "verified", "rejection_reason": None, "created_at": 1000,
        **changes,
    }


def test_legacy_progress_and_thumbnail_are_preserved(tmp_path: Path):
    path = tmp_path / "legacy.db"
    legacy = SCHEMA_SQL.replace("    attachment_id INTEGER,", "").replace("    full_pixel_sha256 TEXT,", "")
    con = sqlite3.connect(path)
    con.executescript(legacy)
    con.execute("CREATE TABLE tickets (id INTEGER)")
    con.execute("INSERT INTO tickets VALUES (1)")
    con.execute("INSERT INTO ss_config (guild_id, required_count) VALUES (10, 7)")
    old = submission()
    del old["full_pixel_sha256"], old["attachment_id"]
    con.execute(f"INSERT INTO ss_verifications ({','.join(old)}) VALUES ({','.join('?' for _ in old)})", tuple(old.values()))
    con.commit()
    con.close()

    async def run():
        db = Database(path)
        await db.connect()
        await db.close()
        await db.connect()
        try:
            assert await db.fetchone("SELECT * FROM tickets") == {"id": 1}
            assert (await db.get_ss_config(10))["required_count"] == 7
            assert await db.count_user_verified_ss(10, 50) == 1
            assert (await db.find_exact_match(10, "file", "pixels"))["id"] == 1
            assert await db.find_exact_match(10, "new-file", "pixels") is None
            new, inserted = await db.record_submission(submission(sha256="new-file"))
            assert inserted and new["status"] == "verified"
            near, _ = await db.find_similar(10, SimpleNamespace(**new), 6, exclude_id=new["id"])
            assert near["id"] == 1 and near["thumbnail_match"]
            assert await db.count_user_verified_ss(10, 50) == 2
        finally:
            await db.close()

    asyncio.run(run())


def test_concurrent_duplicate_and_delivery_retry(tmp_path: Path):
    async def run():
        db = Database(tmp_path / "concurrent.db")
        other = Database(db.db_path)
        await db.connect()
        await other.connect()
        try:
            tables = await db.fetchall("SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'")
            assert {row["name"] for row in tables} == {"ss_config", "ss_verifications"}
            results = await asyncio.gather(
                db.record_submission(submission()),
                other.record_submission(submission()),
                db.record_submission(submission(attachment_id=4, sha256="same-pixels", user_id=51)),
            )
            assert results[0][0] == results[1][0]
            assert sum(created for _, created in results) == 2
            rows = await db.fetchall("SELECT * FROM ss_verifications ORDER BY id")
            assert [row["status"] for row in rows] == ["verified", "rejected"]
            assert "identical" in rows[1]["rejection_reason"]
            assert "<@" not in rows[1]["rejection_reason"]
            different_guild, _ = await db.record_submission(submission(guild_id=11))
            assert different_guild["status"] == "verified"
            with pytest.raises(sqlite3.IntegrityError):
                await db.record_submission(submission(attachment_id=5, user_id=None))
            assert not db.conn.in_transaction
            retried, created = await db.record_submission(submission(attachment_id=5))
            assert created and retried["status"] == "rejected"
        finally:
            await db.close()
            await other.close()

    asyncio.run(run())


def test_review_only_once_in_matching_guild(tmp_path: Path):
    async def run():
        db = Database(tmp_path / "pending.db")
        await db.connect()
        try:
            first, _ = await db.record_submission(submission(status="pending", rejection_reason="unclear"))
            assert await db.review_submission(11, first["id"], 12, True) is None
            duplicate, _ = await db.record_submission(submission(attachment_id=3))
            assert duplicate["status"] == "rejected"
            assert await db.review_submission(10, duplicate["id"], 20, True) is None
            reviews = await asyncio.gather(
                db.review_submission(10, first["id"], 20, True),
                db.review_submission(10, first["id"], 21, True),
            )
            assert sum(row is not None for row in reviews) == 1
            assert await db.review_submission(10, first["id"], 22, False) is None
            replay, created = await db.record_submission(submission(status="pending"))
            assert not created and replay["status"] == "verified" and replay["rejection_reason"] is None
            assert await db.count_user_verified_ss(10, 50) == 1
        finally:
            await db.close()

    asyncio.run(run())


def test_similarity_is_advisory_across_batches(tmp_path: Path):
    async def run():
        db = Database(tmp_path / "history.db")
        await db.connect()
        try:
            await db.execute(
                """
                WITH RECURSIVE sample(id) AS (VALUES(1) UNION ALL SELECT id+1 FROM sample WHERE id<512)
                INSERT INTO ss_verifications (
                    guild_id, user_id, sha256, pixel_sha256, dhash, ahash,
                    width, height, image_format, ela_mean, ela_max_block, created_at
                )
                SELECT 10, 50, id, id, '0000000000000000', '0000000000000000', 1, 1, 'PNG', 0, 0, 0
                FROM sample
                """
            )
            last, _ = await db.record_submission(submission())
            report = SimpleNamespace(**submission(pixel_sha256="different"))
            match, distance = await db.find_similar(10, report, 6)
            assert match["id"] == last["id"] and distance == 0
            assert (await db.find_similar(10, report, 6, exclude_id=last["id"]))[0] is None
        finally:
            await db.close()

    asyncio.run(run())
