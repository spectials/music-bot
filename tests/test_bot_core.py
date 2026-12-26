"""Comprehensive unit & integration tests for Z7 Nexus Bot."""

from __future__ import annotations

import asyncio
import io
import random
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from PIL import Image, ImageDraw, PngImagePlugin

from cogs.giveaways import pick_weighted_winners
from cogs.music import GuildPlayer, Track, build_ffmpeg_filter_chain, parse_timestamp
from cogs.ss_verification import SSVerificationCog
from config import BotConfig
from database import Database
from main import COGS, Z7NexusBot
from utils.embeds import format_duration, parse_duration
from utils.image_forensics import analyze_screenshot, find_perceptual_match


def _make_portrait_screenshot(seed: int, *, add_text_pattern: bool = True, fmt: str = "PNG", png_software: str | None = None) -> bytes:
    """Generate a realistic non-uniform portrait phone screenshot in memory."""
    rng = random.Random(seed)
    w, h = 540, 1170
    img = Image.new("RGB", (w, h), (18, 22, 28))
    draw = ImageDraw.Draw(img)
    # Draw varied UI blocks so each seed has a distinct perceptual signature
    for _ in range(18):
        x0 = rng.randint(10, w - 120)
        y0 = rng.randint(20, h - 140)
        x1 = x0 + rng.randint(40, 110)
        y1 = y0 + rng.randint(30, 120)
        col = (rng.randint(30, 240), rng.randint(30, 240), rng.randint(30, 240))
        draw.rectangle([x0, y0, x1, y1], fill=col)
    if add_text_pattern:
        for i in range(6):
            y = 120 + i * 35
            draw.line([(40, y), (w - 40 - rng.randint(0, 150), y)], fill=(230, 230, 240), width=4)

    buf = io.BytesIO()
    if fmt.upper() == "PNG":
        meta = PngImagePlugin.PngInfo()
        if png_software:
            meta.add_text("Software", png_software)
        img.save(buf, format="PNG", pnginfo=meta)
    else:
        img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def test_duration_helpers() -> None:
    assert parse_duration("30s") == 30
    assert parse_duration("10m") == 600
    assert parse_duration("1h30m") == 5400
    assert parse_duration("2d") == 172800
    assert parse_duration("bad") is None
    assert format_duration(5405) == "1h 30m 5s"


def test_music_filter_chain_and_timestamp() -> None:
    assert build_ffmpeg_filter_chain("clear") == ""
    bass = build_ffmpeg_filter_chain("bassboost")
    assert "equalizer=" in bass
    assert "alimiter=" in bass
    combo = build_ffmpeg_filter_chain("nightcore", speed=1.25, pitch=1.1)
    assert "asetrate=48000*1.100" in combo
    assert "atempo=" in combo
    assert parse_timestamp("1:30") == 90
    assert parse_timestamp("1:02:03") == 3723

    player = GuildPlayer(guild_id=1)
    player.current = Track(title="Song", webpage_url="https://example.com", duration=200, requester_id=1)
    player.seek_offset = 45.0
    player.play_started_at = time.monotonic() - 10.0
    pos = player.current_position()
    assert 54 <= pos <= 56


def test_giveaway_weighted_winners() -> None:
    entries = [
        {"user_id": 1, "weight": 1},
        {"user_id": 2, "weight": 5},
        {"user_id": 3, "weight": 2},
    ]
    winners = pick_weighted_winners(entries, 2)
    assert len(winners) == 2
    assert len(set(winners)) == 2

    rerolled = pick_weighted_winners(entries, 2, exclude_ids={1, 2})
    assert rerolled == [3]


def test_forensics_clean_edited_and_stolen_recompress() -> None:
    clean_bytes = _make_portrait_screenshot(seed=101, fmt="PNG")
    rep_clean = analyze_screenshot(clean_bytes)
    assert rep_clean.valid_image is True
    assert rep_clean.risk_level == "clean"
    assert rep_clean.detected_software is None

    # Metadata editing software detection
    edited_bytes = _make_portrait_screenshot(seed=102, fmt="PNG", png_software="Adobe Photoshop CC")
    rep_edited = analyze_screenshot(edited_bytes)
    assert rep_edited.risk_level == "rejected"
    assert rep_edited.detected_software is not None

    # Recompress the clean image as JPEG & slightly resize (simulating stolen/re-uploaded screenshot)
    with Image.open(io.BytesIO(clean_bytes)) as im:
        resized = im.resize((480, 1040), Image.Resampling.LANCZOS)
        jbuf = io.BytesIO()
        resized.save(jbuf, format="JPEG", quality=75)
        stolen_bytes = jbuf.getvalue()

    rep_stolen = analyze_screenshot(stolen_bytes)
    assert rep_stolen.sha256 != rep_clean.sha256
    match, dist = find_perceptual_match(
        rep_stolen,
        [{"id": 1, "user_id": 999, "dhash": rep_clean.dhash, "ahash": rep_clean.ahash}],
        max_distance=6,
    )
    assert match is not None
    assert dist <= 6


def test_ss_verification_four_screenshot_flow(tmp_path: Path) -> None:
    async def _run() -> None:
        db = Database(tmp_path / "test.db")
        await db.connect()
        try:
            cfg = BotConfig(
                token="dummy",
                default_prefix="!",
                owner_ids=(),
                dev_guild_id=None,
                database_path=tmp_path / "test.db",
                music_default_volume=75,
                music_max_queue=250,
                ffmpeg_path="ffmpeg",
                ss_default_required_count=4,
                ss_default_target_keyword="z7esports.in",
                ss_ela_suspicious_threshold=25.0,
                ss_phash_max_distance=6,
            )
            bot = SimpleNamespace(db=db, config=cfg, add_view=lambda v: None)
            cog = SSVerificationCog(bot)  # type: ignore[arg-type]

            reward_role = MagicMock(spec=discord.Role)
            reward_role.id = 777
            reward_role.__lt__ = lambda self, other: True

            bot_top_role = MagicMock(spec=discord.Role)
            guild = MagicMock(spec=discord.Guild)
            guild.id = 12345
            guild.me = SimpleNamespace(top_role=bot_top_role)
            guild.get_role = lambda rid: reward_role if rid == 777 else None

            await db.execute(
                "INSERT INTO ss_config (guild_id, channel_id, reward_role_id, required_count) VALUES (?, ?, ?, ?)",
                (guild.id, 555, 777, 4),
            )

            user1 = MagicMock(spec=discord.Member)
            user1.id = 1001
            user1.roles = []
            user1.add_roles = AsyncMock()

            user2 = MagicMock(spec=discord.Member)
            user2.id = 2002
            user2.roles = []
            user2.add_roles = AsyncMock()

            # User 1 submits 3 unique clean screenshots -> no role yet
            ss_list = [_make_portrait_screenshot(seed=200 + i) for i in range(4)]
            for idx in range(3):
                res = await cog.evaluate_and_record(guild, user1, ss_list[idx])
                assert res["outcome"] == "verified"
                assert res["count"] == idx + 1
                assert res["role_granted"] is False
            user1.add_roles.assert_not_called()

            # Duplicate of screenshot #0 by user 1 -> rejected
            dup = await cog.evaluate_and_record(guild, user1, ss_list[0])
            assert dup["outcome"] == "rejected"
            assert any("duplicate" in r.lower() for r in dup["reasons"])

            # User 2 tries to steal user 1's screenshot #0 -> rejected as stolen
            stolen = await cog.evaluate_and_record(guild, user2, ss_list[0])
            assert stolen["outcome"] == "rejected"
            assert any("stolen" in r.lower() for r in stolen["reasons"])

            # User 1 submits 4th unique screenshot -> role granted!
            res4 = await cog.evaluate_and_record(guild, user1, ss_list[3])
            assert res4["outcome"] == "verified"
            assert res4["count"] == 4
            assert res4["role_granted"] is True
            user1.add_roles.assert_awaited_once_with(reward_role, reason="Completed 4/4 SS verifications")
        finally:
            await db.close()

    asyncio.run(_run())


def test_all_cogs_load_cleanly(tmp_path: Path) -> None:
    async def _run() -> None:
        cfg = BotConfig(
            token="dummy",
            default_prefix="!",
            owner_ids=(),
            dev_guild_id=None,
            database_path=tmp_path / "cogs.db",
            music_default_volume=75,
            music_max_queue=250,
            ffmpeg_path="ffmpeg",
            ss_default_required_count=4,
            ss_default_target_keyword="z7esports.in",
            ss_ela_suspicious_threshold=18.5,
            ss_phash_max_distance=6,
        )
        bot = Z7NexusBot(cfg)
        await bot.db.connect()
        try:
            for ext in COGS:
                await bot.load_extension(ext)
            assert len(bot.cogs) == len(COGS)
            # Ensure key hybrid & prefix commands exist and global slash commands stay <= 100
            cmd_names = {c.name for c in bot.commands}
            for expected in ("ban", "giveaway", "gstart", "gdrop", "ticket", "tclaim", "tclose", "play", "filter", "ss-setup", "help"):
                assert expected in cmd_names
            assert len(bot.tree.get_commands()) <= 100
        finally:
            for ext in list(bot.extensions):
                await bot.unload_extension(ext)
            await bot.db.close()

    asyncio.run(_run())
