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

log = logging.getLogger(__name__)

try:
    from utils.proof import read_proof
except ModuleNotFoundError as exc:
    if exc.name != "utils.proof":
        raise
    read_proof = None
    log.warning("Missing utils/proof.py. Routing screenshots to staff review until the full bot is deployed.")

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
    if read_proof is None:
        return Inspection(report, "Automatic text reading is unavailable. Staff will check the profile.")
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

    async def submit(
        self,
        guild: discord.Guild,
        member: discord.Member,
        channel_id: int,
        message_id: int | None,
        images: list[discord.Attachment],
        cfg: Row,
    ) -> tuple[discord.Embed, list[tuple[Row, ForensicReport]]]:
        lines = []
        logs = []
        for index, image in enumerate(images[:4], start=1):
            try:
                inspection = await self.inspect_upload(image, cfg["target_keyword"])
                if not inspection.report.valid_image:
                    lines.append(f"❌ Image {index} — {' '.join(inspection.reasons)}")
                    continue
                row, created = await self.record(guild, member, channel_id, message_id, image, inspection)
                lines.append(result_line(index, row))
                if created:
                    logs.append((row, inspection.report))
            except UploadError as error:
                lines.append(f"⚠️ Image {index} — {error}")
            except Exception:
                log.exception("Processing failed for attachment %s in guild %s", image.id, guild.id)
                lines.append(f"⚠️ Image {index} — Check /ss-status and retry this upload if needed.")
        if len(images) > 4:
            lines.append("Please send any remaining files in a separate message (four per upload).")
        try:
            progress = await self.progress(guild, member, cfg)
        except Exception:
            log.exception("Could not read progress in guild %s for %s", guild.id, member.id)
            progress = "Progress unavailable. Retry with /ss-status."
        return info_embed("Verification result", "\n".join(lines) + "\n\n" + progress), logs

    async def similarity_note(self, guild_id: int, report: ForensicReport, exclude_id: int | None = None) -> str:
        near, distance = await self.bot.db.find_similar(
            guild_id, report, self.bot.config.ss_phash_max_distance, exclude_id=exclude_id
        )
        if not near:
            return "No similar screenshot found."
        detail = "matching thumbnail" if near.get("thumbnail_match") else f"distance {distance}"
        return f"Similar to #{near['id']} ({detail}). Similarity alone does not affect the decision."

    async def send_logs(self, guild: discord.Guild, cfg: Row, logs: list[tuple[Row, ForensicReport]]) -> None:
        if not cfg["log_channel_id"]:
            return
        channel = guild.get_channel(cfg["log_channel_id"])
        if not channel:
            log.warning("Review channel unavailable in guild %s. Staff can use /ss-review.", guild.id)
            return
        for row, report in logs:
            try:
                embed = staff_embed(row)
                embed.add_field(name="Target", value=f"@{cfg['target_keyword']}")
                try:
                    note = await asyncio.wait_for(self.similarity_note(guild.id, report, row["id"]), 4)
                except Exception:
                    log.warning("Similarity check failed for #%s", row["id"], exc_info=True)
                    note = "Similarity check unavailable."
                diagnostics = "\n".join([note, *report.metadata_flags])
                embed.add_field(name="Diagnostics", value=diagnostics[:1000], inline=False)
                view = SSStaffReviewView(self) if row["status"] == "pending" else None
                await asyncio.wait_for(channel.send(embed=embed, view=view), DISCORD_TIMEOUT)
            except Exception:
                log.exception("Could not send staff log #%s. Staff can use /ss-review.", row["id"])

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        guild = message.guild
        if not guild or message.author.bot or not message.attachments:
            return
        cfg = await self.bot.db.fetchone(
            "SELECT * FROM ss_config WHERE guild_id = ? AND channel_id = ? AND enabled = 1",
            (guild.id, message.channel.id),
        )
        if not cfg:
            return
        # A prefix command also dispatches this event. In particular, ss-check must never award credit.
        if message.content and (await self.bot.get_context(message)).valid:
            return
        member = message.author if isinstance(message.author, discord.Member) else guild.get_member(message.author.id)
        if not member:
            await message.reply("I couldn't find your server membership. Please retry with /ss-verify.")
            return

        status = None
        try:
            status = await asyncio.wait_for(
                message.reply(embed=info_embed("Verifying", "Checking your screenshots…"), mention_author=False),
                DISCORD_TIMEOUT,
            )
        except Exception:
            log.warning("Could not post verification status for %s", message.id, exc_info=True)
        logs = []
        try:
            result, logs = await self.submit(guild, member, message.channel.id, message.id, message.attachments, cfg)
        except Exception:
            log.exception("Verification failed for message %s", message.id)
            result = error_embed("Verification interrupted", "Check /ss-status and retry missing screenshots.")

        try:
            if status:
                await asyncio.wait_for(status.edit(embed=result), DISCORD_TIMEOUT)
            else:
                await asyncio.wait_for(message.reply(embed=result, mention_author=False), DISCORD_TIMEOUT)
        except Exception:
            log.warning("Could not update verification reply for %s. Sending a new message.", message.id, exc_info=True)
            try:
                await asyncio.wait_for(message.channel.send(member.mention, embed=result), DISCORD_TIMEOUT)
            except Exception:
                log.exception("Unable to deliver result for %s", message.id)
        await self.send_logs(guild, cfg, logs)

    @commands.hybrid_command(name="ss-verify", description="Submit an Instagram screenshot for verification.")
    async def ss_verify(self, ctx: commands.Context, image: discord.Attachment) -> None:
        await ctx.defer()
        cfg = await self.get_config(ctx.guild.id)
        if not cfg["enabled"] or not cfg["channel_id"]:
            await ctx.send("Ask an administrator to run /ss-setup first.")
            return
        message_id = None if ctx.interaction else ctx.message.id
        result, logs = await self.submit(ctx.guild, ctx.author, ctx.channel.id, message_id, [image], cfg)
        await ctx.send(embed=result)
        await self.send_logs(ctx.guild, cfg, logs)

    @commands.hybrid_command(name="ss-status", description="See screenshot progress and any pending reviews.")
    async def ss_status(self, ctx: commands.Context, member: discord.Member | None = None) -> None:
        await ctx.defer()
        target = member or ctx.author
        cfg = await self.get_config(ctx.guild.id)
        counts = await self.bot.db.fetchall(
            "SELECT status, COUNT(*) AS total FROM ss_verifications WHERE guild_id = ? AND user_id = ? GROUP BY status",
            (ctx.guild.id, target.id),
        )
        totals = {row["status"]: row["total"] for row in counts}
        if target.id == ctx.author.id:
            summary = await self.progress(ctx.guild, target, cfg)
        else:
            summary = f"Verified **{totals.get('verified', 0)}/{cfg['required_count']}**."
        text = f"{summary}\nPending review **{totals.get('pending', 0)}** • Rejected **{totals.get('rejected', 0)}**"
        await ctx.send(embed=info_embed(f"Screenshot progress • {target.display_name}", text))

    @commands.hybrid_command(name="ss-check", description="Inspect a screenshot and explain its checks without awarding credit.")
    @is_mod()
    async def ss_check(self, ctx: commands.Context, image: discord.Attachment) -> None:
        await ctx.defer(ephemeral=True)
        cfg = await self.get_config(ctx.guild.id)
        try:
            inspection = await self.inspect_upload(image, cfg["target_keyword"])
        except UploadError as error:
            await ctx.send(str(error), ephemeral=True)
            return
        report = inspection.report
        if not report.valid_image:
            await ctx.send(embed=error_embed("Unreadable image", " ".join(inspection.reasons)), ephemeral=True)
            return
        exact = await self.bot.db.find_exact_match(ctx.guild.id, report.sha256, report.full_pixel_sha256)
        note = await self.similarity_note(ctx.guild.id, report)
        decision = "rejected" if exact else inspection.status
        reasons = [f"Identical to #{exact['id']}."] if exact else inspection.reasons
        embed = info_embed(f"Screenshot check • {decision}", "\n".join(reasons)[:1000] or "The profile and Following button match.")
        software = discord.utils.escape_markdown(report.detected_software or "No editor tag found")
        embed.add_field(name="Metadata", value=f"{software[:200]}\n{report.image_format} • {report.width} × {report.height}")
        embed.add_field(name="Diagnostics only", value="\n".join([note, *report.metadata_flags])[:1000], inline=False)
        await ctx.send(embed=embed, ephemeral=True)

    @app_commands.command(name="ss-review", description="Privately review the oldest pending screenshot or a submission ID.")
    @app_commands.guild_only()
    async def ss_review(self, interaction: discord.Interaction, submission_id: int | None = None) -> None:
        if not can_review(self.bot, interaction.user):
            await interaction.response.send_message("Only moderators can review submissions.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        row = await self.bot.db.fetchone(
            """SELECT * FROM ss_verifications WHERE guild_id = ? AND status = 'pending'
               AND (? IS NULL OR id = ?) ORDER BY id LIMIT 1""",
            (interaction.guild_id, submission_id, submission_id),
        )
        if row is None:
            await interaction.followup.send("No matching pending screenshot.", ephemeral=True)
            return
        cfg = await self.get_config(interaction.guild_id)
        embed = staff_embed(row)
        embed.add_field(name="Target", value=f"@{cfg['target_keyword']}")
        await interaction.followup.send(embed=embed, view=SSStaffReviewView(self), ephemeral=True)

    @commands.hybrid_command(name="ss-setup", description="Set the upload channel, target Instagram account and reward role.")
    @is_admin_or_owner()
    @app_commands.describe(
        required_count="How many unique screenshots to verify (1–20)",
        log_channel="Private channel for the review buttons and check results",
        target_keyword="The Instagram username, for example z7esports.in",
    )
    async def ss_setup(
        self,
        ctx: commands.Context,
        channel: discord.TextChannel,
        reward_role: discord.Role,
        required_count: int | None = None,
        log_channel: discord.TextChannel | None = None,
        target_keyword: str | None = None,
    ) -> None:
        me = ctx.guild.me
        if not me.guild_permissions.manage_roles or reward_role >= me.top_role or reward_role.managed or reward_role.is_default():
            await ctx.send("Give me Manage Roles and choose an assignable reward role below my highest role.", ephemeral=True)
            return
        await ctx.defer(ephemeral=True)
        cfg = await self.get_config(ctx.guild.id)
        target = (target_keyword or cfg["target_keyword"]).strip().lstrip("@")
        required = cfg["required_count"] if required_count is None else required_count
        if not re.fullmatch(r"[A-Za-z0-9._]{1,30}", target) or not 1 <= required <= 20:
            await ctx.send("Use an Instagram username and a screenshot count between 1 and 20.", ephemeral=True)
            return
        log_id = log_channel.id if log_channel else cfg["log_channel_id"]
        await self.bot.db.execute(
            """UPDATE ss_config SET channel_id = ?, reward_role_id = ?, log_channel_id = ?, required_count = ?,
               target_keyword = ?, strict_mode = 0, allow_staff_review = 1, enabled = 1 WHERE guild_id = ?""",
            (channel.id, reward_role.id, log_id, required, target, ctx.guild.id),
        )
        review = f"<#{log_id}> and /ss-review" if log_id else "/ss-review"
        text = f"Upload **{required}** screenshots of **@{target}** in {channel.mention} to earn {reward_role.mention}.\nStaff review via {review}."
        await ctx.send(embed=success_embed("Verification configured", text), ephemeral=True)

    @commands.hybrid_command(name="ss-panel", description="Post screenshot instructions in the verification channel.")
    @is_admin_or_owner()
    async def ss_panel(self, ctx: commands.Context, channel: discord.TextChannel | None = None) -> None:
        cfg = await self.get_config(ctx.guild.id)
        if not cfg["channel_id"] or not cfg["reward_role_id"]:
            await ctx.send("Run /ss-setup first.", ephemeral=True)
            return
        destination = channel or ctx.guild.get_channel(cfg["channel_id"])
        if destination is None:
            await ctx.send("Choose a new upload channel with /ss-setup.", ephemeral=True)
            return
        instructions = (
            f"Upload **{cfg['required_count']} different screenshots** in <#{cfg['channel_id']}> to earn <@&{cfg['reward_role_id']}>.\n\n"
            f"Show the **@{cfg['target_keyword']}** profile header and the **Following** button in each screenshot. "
            "Send up to four files per message, each 15 MB or less.\n\n"
            "Identical copies count once. Staff review unclear text and editor tags. Use /ss-status to see your progress."
        )
        await ctx.defer(ephemeral=True)
        await destination.send(embed=make_embed("Screenshot verification", instructions, color=COLOR_GOLD))
        await ctx.send(f"Posted instructions in {destination.mention}.", ephemeral=True)

    @commands.hybrid_command(name="ss-reset", description="Clear a member's progress or remove one screenshot by ID.")
    @is_admin_or_owner()
    async def ss_reset(self, ctx: commands.Context, member: discord.Member, submission_id: int | None = None) -> None:
        await ctx.defer(ephemeral=True)
        await self.bot.db.execute(
            "DELETE FROM ss_verifications WHERE guild_id = ? AND user_id = ? AND (? IS NULL OR id = ?)",
            (ctx.guild.id, member.id, submission_id, submission_id),
        )
        if submission_id is not None:
            await ctx.send(f"Cleared #{submission_id} for {member.mention} if present.", ephemeral=True)
            return
        cfg = await self.get_config(ctx.guild.id)
        role = ctx.guild.get_role(cfg["reward_role_id"]) if cfg["reward_role_id"] else None
        if role and role in member.roles:
            try:
                await member.remove_roles(role, reason="Screenshot verification reset")
            except discord.HTTPException:
                await ctx.send("Progress cleared. Please remove the reward role manually.", ephemeral=True)
                return
        await ctx.send(f"Reset screenshot progress for {member.mention}.", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(SSVerificationCog(bot))
