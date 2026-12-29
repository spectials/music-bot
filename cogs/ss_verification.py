"""Screenshot submissions, staff review, progress and role rewards."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands

from utils.checks import can_review, is_admin_or_owner, is_mod
from utils.embeds import COLOR_GOLD, error_embed, info_embed, make_embed, success_embed, warning_embed
from utils.image_forensics import ForensicReport, analyze_screenshot
from utils.proof import read_proof

log = logging.getLogger(__name__)
MAX_BYTES = 15 * 1024 * 1024
DOWNLOAD_TIMEOUT = 10
ANALYSIS_TIMEOUT = 20
DISCORD_TIMEOUT = 8
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".heic", ".bmp")
Row = dict[str, Any]


class UploadError(Exception):
    """A file problem or temporary failure with a safe message for the uploader."""


@dataclass
class Inspection:
    report: ForensicReport
    proof_issue: str | None

    @property
    def reasons(self) -> list[str]:
        if self.report.hard_reject_reasons:
            return self.report.hard_reject_reasons
        reasons = list(self.report.suspicious_reasons)
        if self.proof_issue:
            reasons.append(self.proof_issue)
        return reasons

    @property
    def status(self) -> str:
        if self.report.hard_reject_reasons:
            return "rejected"
        return "pending" if self.reasons else "verified"


def inspect_image(raw: bytes, target: str, threshold: float) -> Inspection:
    report = analyze_screenshot(raw, ela_suspicious_threshold=threshold)
    if report.hard_reject_reasons:
        return Inspection(report, None)
    try:
        issue = read_proof(raw, target)
    except Exception:
        log.exception("Could not read visible proof")
        issue = "The text reader failed. A moderator needs to check the profile and Following button."
    return Inspection(report, issue)


def result_line(index: int, record: Row) -> str:
    label = f"Image {index} (#{record['id']})"
    if record["status"] == "verified":
        return f"✅ {label} — Verified"
    reason = record["rejection_reason"] or "A moderator needs to check this image."
    if record["status"] == "pending":
        if record["detected_software"]:
            reason = "The file lists editing software. Staff will check the screenshot."
        return f"🕓 {label} — Staff review. {reason}"
    return f"❌ {label} — {reason}"


def staff_embed(record: Row) -> discord.Embed:
    guide = {
        "verified": success_embed,
        "pending": warning_embed,
        "rejected": error_embed,
    }
    status = record["status"]
    reason = record["rejection_reason"] or "Visible proof and duplicate checks passed."
    embed = guide[status](
        f"Screenshot {status}",
        f"<@{record['user_id']}> • {record['width']} × {record['height']} {record['image_format']}\n"
        + discord.utils.escape_markdown(reason[:800]),
    )
    embed.set_footer(text=f"Submission ID: #{record['id']}")
    if record["attachment_url"]:
        embed.set_image(url=record["attachment_url"])
    if record["message_id"] and record["channel_id"]:
        url = f"https://discord.com/channels/{record['guild_id']}/{record['channel_id']}/{record['message_id']}"
        embed.add_field(name="Original", value=f"[Open submission]({url})")
    return embed


class SSStaffReviewView(discord.ui.View):
    """Keep the original button IDs and footer format across deployments."""

    def __init__(self, cog: SSVerificationCog) -> None:
        super().__init__(timeout=None)
        self.cog = cog

    async def _resolve_action(self, interaction: discord.Interaction, approve: bool) -> None:
        guild = interaction.guild
        if not guild or not can_review(self.cog.bot, interaction.user):
            await interaction.response.send_message("Only moderators can review submissions.", ephemeral=True)
            return
        message = interaction.message
        footer = message.embeds[0].footer.text if message and message.embeds else None
        match = re.fullmatch(r"Submission ID: #(\d+)", footer or "")
        if not match:
            await interaction.response.send_message("Use /ss-review to reopen this submission.", ephemeral=True)
            return

        await interaction.response.defer()
        sub_id = int(match.group(1))
        row = await self.cog.bot.db.review_submission(guild.id, sub_id, interaction.user.id, approve)
        if row is None:
            await interaction.followup.send("This submission is no longer pending.", ephemeral=True)
            return

        result = "Approved" if approve else "Rejected"
        progress = ""
        if approve:
            try:
                member = guild.get_member(row["user_id"])
                if member is None:
                    member = await asyncio.wait_for(guild.fetch_member(row["user_id"]), DISCORD_TIMEOUT)
                cfg = await self.cog.get_config(guild.id)
                progress = await self.cog.progress(guild, member, cfg)
            except Exception:
                log.exception("Could not apply reward after approving #%s", sub_id)
                progress = "Approval saved. Use /ss-status to retry the reward."

        embed = message.embeds[0].copy()
        embed.title = f"{result} by {interaction.user.display_name}"
        embed.color = discord.Color.green() if approve else discord.Color.red()
        try:
            await asyncio.wait_for(interaction.edit_original_response(embed=embed, view=None), DISCORD_TIMEOUT)
        except (discord.HTTPException, asyncio.TimeoutError):
            log.warning("Could not update staff message for #%s", sub_id)
        await interaction.followup.send(f"{result} #{sub_id}. {progress}", ephemeral=True)
        channel = guild.get_channel(row["channel_id"]) if row["channel_id"] else None
        if channel:
            note = f"<@{row['user_id']}>, staff {result.lower()} screenshot #{sub_id}."
            if not approve:
                note += " Please upload a clear screenshot of the profile and Following button."
            try:
                await channel.send(f"{note} {progress}")
            except discord.HTTPException:
                log.warning("Could not send review result for #%s", sub_id)

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item) -> None:
        log.error("Review failed", exc_info=error)
        send = interaction.followup.send if interaction.response.is_done() else interaction.response.send_message
        await send("Check /ss-status and use /ss-review to retry any pending decision.", ephemeral=True)

    @discord.ui.button(label="Approve", style=discord.ButtonStyle.success, custom_id="z7nexus:ss:approve")
    async def approve_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._resolve_action(interaction, True)

    @discord.ui.button(label="Reject", style=discord.ButtonStyle.danger, custom_id="z7nexus:ss:reject")
    async def reject_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._resolve_action(interaction, False)


class SSVerificationCog(commands.Cog, name="SS Verification"):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        # Limit decoded images in memory even when several members submit at once.
        self.slots = asyncio.Semaphore(2)

    async def cog_load(self) -> None:
        self.bot.add_view(SSStaffReviewView(self))

    async def cog_check(self, ctx: commands.Context) -> bool:
        return ctx.guild is not None

    async def get_config(self, guild_id: int) -> Row:
        return await self.bot.db.get_ss_config(
            guild_id, self.bot.config.ss_default_required_count, self.bot.config.ss_default_target_keyword
        )

    async def progress(self, guild: discord.Guild, member: discord.Member, cfg: Row) -> str:
        count = await self.bot.db.count_user_verified_ss(guild.id, member.id)
        required = cfg["required_count"]
        summary = f"Verified **{count}/{required}**."
        if count < required or not cfg["reward_role_id"]:
            return summary
        role = guild.get_role(cfg["reward_role_id"])
        if role is not None and role in member.roles:
            return f"{summary} You have the reward role."
        if role and guild.me and role < guild.me.top_role and guild.me.guild_permissions.manage_roles:
            try:
                await asyncio.wait_for(
                    member.add_roles(role, reason=f"Completed {count}/{required} SS verifications"),
                    DISCORD_TIMEOUT,
                )
                return f"{summary} 🎉 You received {role.mention}!"
            except (discord.HTTPException, asyncio.TimeoutError):
                log.warning("Could not grant role in guild %s to %s", guild.id, member.id, exc_info=True)
        return f"{summary} Role pending. Ask staff to check role permissions, then retry with /ss-status."

    async def inspect_upload(self, image: discord.Attachment, target: str) -> Inspection:
        if image.size > MAX_BYTES:
            raise UploadError("The file exceeds 15 MB. Upload a smaller screenshot.")
        if not (image.content_type or "").lower().startswith("image/") and not image.filename.lower().endswith(IMAGE_EXTENSIONS):
            raise UploadError("Please upload an image such as a PNG or JPEG.")
        try:
            await asyncio.wait_for(self.slots.acquire(), timeout=12)
        except asyncio.TimeoutError:
            raise UploadError("The verifier is busy. Please retry this image.") from None

        try:
            try:
                raw = await asyncio.wait_for(image.read(), DOWNLOAD_TIMEOUT)
            except (discord.HTTPException, OSError, asyncio.TimeoutError) as error:
                log.warning("Attachment %s download failed (%s)", image.id, type(error).__name__)
                raise UploadError("Download failed. Please upload this image again.") from error
            if len(raw) > MAX_BYTES:
                raise UploadError("The file exceeds 15 MB. Upload a smaller screenshot.")
            worker = asyncio.to_thread(inspect_image, raw, target, self.bot.config.ss_ela_suspicious_threshold)
            try:
                return await asyncio.wait_for(worker, ANALYSIS_TIMEOUT)
            except asyncio.TimeoutError:
                raise UploadError("The check timed out. Please retry this image.") from None
        finally:
            self.slots.release()

    async def record(
        self,
        guild: discord.Guild,
        member: discord.Member,
        channel_id: int,
        message_id: int | None,
        image: discord.Attachment,
        inspection: Inspection,
    ) -> tuple[Row, bool]:
        report = inspection.report
        return await self.bot.db.record_submission({
            "guild_id": guild.id,
            "user_id": member.id,
            "message_id": message_id,
            "channel_id": channel_id,
            "attachment_id": image.id,
            "attachment_url": image.url,
            "sha256": report.sha256,
            "pixel_sha256": report.pixel_sha256,
            "full_pixel_sha256": report.full_pixel_sha256,
            "dhash": report.dhash,
            "ahash": report.ahash,
            "width": report.width,
            "height": report.height,
            "image_format": report.image_format,
            "ela_mean": report.ela_mean,
            "ela_max_block": report.ela_max_block,
            "detected_software": report.detected_software,
            "status": inspection.status,
            "rejection_reason": " ".join(inspection.reasons) or None,
            "created_at": int(time.time()),
        })
