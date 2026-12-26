"""SS Verification cog: 4-screenshot verification with metadata, duplicate, perceptual hash, and ELA tampering detection."""

from __future__ import annotations

import time
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands

from utils.checks import is_admin_or_owner, is_mod
from utils.embeds import (
    COLOR_GOLD,
    COLOR_INFO,
    COLOR_PRIMARY,
    error_embed,
    info_embed,
    make_embed,
    success_embed,
    warning_embed,
)
from utils.image_forensics import ForensicReport, analyze_screenshot, find_perceptual_match

IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".heic", ".bmp")


def is_image_attachment(att: discord.Attachment) -> bool:
    if att.content_type and att.content_type.lower().startswith("image/"):
        return True
    return att.filename.lower().endswith(IMAGE_EXTENSIONS)


class SSStaffReviewView(discord.ui.View):
    """Persistent Approve / Reject buttons sent to the staff log channel for flagged screenshots."""

    def __init__(self, bot: commands.Bot) -> None:
        super().__init__(timeout=None)
        self.bot = bot

    async def _resolve_action(self, interaction: discord.Interaction, approve: bool) -> None:
        if interaction.guild is None or interaction.message is None:
            return
        if not isinstance(interaction.user, discord.Member) or not (
            interaction.user.guild_permissions.manage_messages
            or interaction.user.guild_permissions.administrator
            or interaction.user.id in getattr(self.bot.config, "owner_ids", ())
        ):
            await interaction.response.send_message("Only moderators/admins can review verification submissions.", ephemeral=True)
            return

        # Extract submission ID from footer: "Submission ID: #<id>"
        footer_text = interaction.message.embeds[0].footer.text if interaction.message.embeds and interaction.message.embeds[0].footer else ""
        sub_id = None
        if "#" in footer_text:
            tail = footer_text.rsplit("#", 1)[-1].strip()
            if tail.isdigit():
                sub_id = int(tail)
        if sub_id is None:
            await interaction.response.send_message("Could not identify submission ID.", ephemeral=True)
            return

        row = await self.bot.db.fetchone("SELECT * FROM ss_verifications WHERE id = ?", (sub_id,))
        if not row:
            await interaction.response.send_message("Verification record not found.", ephemeral=True)
            return

        new_status = "verified" if approve else "rejected"
        await self.bot.db.execute(
            "UPDATE ss_verifications SET status = ?, reviewed_by = ?, rejection_reason = ? WHERE id = ?",
            (new_status, interaction.user.id, None if approve else f"Rejected by {interaction.user}", sub_id),
        )

        cog: SSVerificationCog | None = self.bot.get_cog("SS Verification")  # type: ignore[assignment]
        cfg = await self.bot.db.get_ss_config(interaction.guild.id)
        target_member = interaction.guild.get_member(int(row["user_id"]))
        progress_msg = ""
        if approve and target_member and cog:
            cnt, req, granted = await cog.check_and_grant_role(interaction.guild, target_member, cfg)
            progress_msg = f" Progress: `{cnt}/{req}`" + (" (**Role Granted!**)" if granted else "")

        disabled_view = SSStaffReviewView(self.bot)
        for item in disabled_view.children:
            item.disabled = True  # type: ignore[attr-defined]

        status_label = f"✅ Approved by {interaction.user.mention}.{progress_msg}" if approve else f"❌ Rejected by {interaction.user.mention}."
        await interaction.response.edit_message(view=disabled_view)
        await interaction.followup.send(status_label)

        if target_member:
            ch = interaction.guild.get_channel(int(row["channel_id"])) if row.get("channel_id") else None
            if isinstance(ch, discord.TextChannel):
                embed = (
                    success_embed("Screenshot Approved", f"{target_member.mention}, your flagged screenshot (`#{sub_id}`) was approved by staff.{progress_msg}")
                    if approve
                    else error_embed("Screenshot Rejected", f"{target_member.mention}, your screenshot (`#{sub_id}`) was rejected by staff.")
                )
                try:
                    await ch.send(embed=embed)
                except discord.HTTPException:
                    pass

    @discord.ui.button(label="Approve", style=discord.ButtonStyle.success, emoji="✅", custom_id="z7nexus:ss:approve")
    async def approve_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._resolve_action(interaction, approve=True)

    @discord.ui.button(label="Reject", style=discord.ButtonStyle.danger, emoji="❌", custom_id="z7nexus:ss:reject")
    async def reject_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._resolve_action(interaction, approve=False)


class SSVerificationCog(commands.Cog, name="SS Verification"):
    """4-screenshot verification with metadata, duplicate, perceptual hash, and tampering checks."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def cog_load(self) -> None:
        self.bot.add_view(SSStaffReviewView(self.bot))

    async def check_and_grant_role(
        self,
        guild: discord.Guild,
        member: discord.Member,
        cfg: dict[str, Any],
    ) -> tuple[int, int, bool]:
        """Count verified screenshots and grant reward role when quota is reached."""
        count = await self.bot.db.count_user_verified_ss(guild.id, member.id)
        required = int(cfg.get("required_count") or 4)
        role_id = cfg.get("reward_role_id")
        granted = False
        if count >= required and role_id:
            role = guild.get_role(int(role_id))
            if role and role not in member.roles and role < guild.me.top_role:
                try:
                    await member.add_roles(role, reason=f"Completed {count}/{required} SS verifications")
                    granted = True
                except discord.HTTPException:
                    pass
        return count, required, granted

    async def evaluate_and_record(
        self,
        guild: discord.Guild,
        member: discord.Member,
        raw_bytes: bytes,
        *,
        attachment_url: str | None = None,
        channel_id: int | None = None,
        message_id: int | None = None,
    ) -> dict[str, Any]:
        """Run full forensic + DB duplicate/stolen evaluation and persist the submission."""
        cfg = await self.bot.db.get_ss_config(
            guild.id,
            self.bot.config.ss_default_required_count,
            self.bot.config.ss_default_target_keyword,
        )
        report: ForensicReport = analyze_screenshot(
            raw_bytes,
            ela_suspicious_threshold=self.bot.config.ss_ela_suspicious_threshold,
        )

        if not report.valid_image:
            return {
                "outcome": "rejected",
                "reasons": report.hard_reject_reasons,
                "report": report,
                "submission_id": None,
                "count": await self.bot.db.count_user_verified_ss(guild.id, member.id),
                "required": int(cfg.get("required_count") or 4),
                "role_granted": False,
            }

        reasons: list[str] = list(report.hard_reject_reasons)
        outcome = "verified"

        # 1. Exact hash checks (SHA-256 of bytes & normalized RGB pixel SHA-256)
        exact_match = await self.bot.db.fetchone(
            """
            SELECT id, user_id, status FROM ss_verifications
            WHERE guild_id = ? AND status IN ('verified', 'pending')
              AND (sha256 = ? OR pixel_sha256 = ?)
            LIMIT 1
            """,
            (guild.id, report.sha256, report.pixel_sha256),
        )
        if exact_match:
            if int(exact_match["user_id"]) == member.id:
                reasons.append("Exact duplicate: you already submitted this screenshot.")
            else:
                reasons.append(f"Stolen screenshot: identical image already verified by <@{exact_match['user_id']}>.")
            outcome = "rejected"

        # 2. Perceptual hash check (catches cropped, resized, or re-compressed stolen screenshots)
        if outcome != "rejected":
            existing_rows = await self.bot.db.fetchall(
                "SELECT id, user_id, dhash, ahash FROM ss_verifications WHERE guild_id = ? AND status IN ('verified', 'pending')",
                (guild.id,),
            )
            near_row, dist = find_perceptual_match(
                report,
                existing_rows,
                max_distance=self.bot.config.ss_phash_max_distance,
            )
            if near_row is not None:
                if int(near_row["user_id"]) == member.id:
                    reasons.append(f"Near-duplicate screenshot detected (perceptual distance `{dist}`; matches your submission `#{near_row['id']}`).")
                else:
                    reasons.append(f"Stolen / re-uploaded screenshot detected (perceptual distance `{dist}`; matches <@{near_row['user_id']}>'s submission `#{near_row['id']}`).")
                outcome = "rejected"

        # 3. Hard metadata/geometry rejections
        if report.hard_reject_reasons:
            outcome = "rejected"

        # 4. Suspicious ELA / metadata anomalies
        if outcome == "verified" and report.suspicious_reasons:
            reasons.extend(report.suspicious_reasons)
            if cfg.get("strict_mode"):
                outcome = "rejected"
            elif cfg.get("allow_staff_review", 1):
                outcome = "pending"

        sub_id = await self.bot.db.execute(
            """
            INSERT INTO ss_verifications (
                guild_id, user_id, message_id, channel_id, attachment_url,
                sha256, pixel_sha256, dhash, ahash, width, height, image_format,
                ela_mean, ela_max_block, detected_software, status, rejection_reason, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                guild.id,
                member.id,
                message_id,
                channel_id,
                attachment_url,
                report.sha256,
                report.pixel_sha256,
                report.dhash,
                report.ahash,
                report.width,
                report.height,
                report.image_format,
                report.ela_mean,
                report.ela_max_block,
                report.detected_software,
                outcome,
                "; ".join(reasons) if reasons else None,
                int(time.time()),
            ),
        )

        count, required, role_granted = await self.check_and_grant_role(guild, member, cfg)
        return {
            "outcome": outcome,
            "reasons": reasons,
            "report": report,
            "submission_id": sub_id,
            "count": count,
            "required": required,
            "role_granted": role_granted,
            "cfg": cfg,
        }

    async def _send_staff_log(self, guild: discord.Guild, member: discord.Member, result: dict[str, Any], attachment_url: str | None) -> None:
        cfg = result.get("cfg") or await self.bot.db.get_ss_config(guild.id)
        log_ch_id = cfg.get("log_channel_id")
        if not log_ch_id:
            return
        log_ch = guild.get_channel(int(log_ch_id))
        if not isinstance(log_ch, discord.TextChannel):
            return

        outcome = result["outcome"]
        rep: ForensicReport = result["report"]
        sub_id = result["submission_id"]
        reasons = "\n• ".join(result["reasons"]) if result["reasons"] else "Passed all automated checks."

        title_map = {
            "verified": "✅ SS Verified",
            "pending": "⚠️ SS Flagged for Staff Review",
            "rejected": "🚨 SS Rejected",
        }
        color_map = {
            "verified": discord.Color.green(),
            "pending": discord.Color.orange(),
            "rejected": discord.Color.red(),
        }
        embed = make_embed(
            title_map.get(outcome, "SS Verification Log"),
            f"**User:** {member.mention} (`{member.id}`)\n**Progress:** `{result['count']}/{result['required']}`\n**Findings:**\n• {reasons}",
            color=color_map.get(outcome, COLOR_INFO),
            footer=f"Submission ID: #{sub_id}" if sub_id else "No DB record",
        )
        embed.add_field(
            name="Forensics",
            value=(
                f"Format: `{rep.image_format}` (`{rep.width}x{rep.height}`)\n"
                f"ELA Mean/Peak: `{rep.ela_mean}` / `{rep.ela_max_block}` (spike `{rep.ela_anomaly_ratio}x`)\n"
                f"Software Tag: `{rep.detected_software or 'None'}`\n"
                f"dHash: `{rep.dhash}`"
            ),
            inline=False,
        )
        if attachment_url:
            embed.set_thumbnail(url=attachment_url)
        view = SSStaffReviewView(self.bot) if outcome == "pending" and sub_id else None
        try:
            await log_ch.send(embed=embed, view=view)
        except discord.HTTPException:
            pass

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        if not message.attachments:
            return

        cfg = await self.bot.db.fetchone("SELECT * FROM ss_config WHERE guild_id = ?", (message.guild.id,))
        if not cfg or not cfg.get("enabled") or not cfg.get("channel_id"):
            return
        if message.channel.id != int(cfg["channel_id"]):
            return

        images = [att for att in message.attachments if is_image_attachment(att)][:4]
        if not images:
            return

        member = message.author if isinstance(message.author, discord.Member) else message.guild.get_member(message.author.id)
        if member is None:
            return

        links = " ".join(f"[image{idx}]({att.url})" for idx, att in enumerate(images, start=1))
        verifying_embed = make_embed(
            "Verifying",
            f"verifying your {links}",
            color=COLOR_INFO,
        )
        status_msg: discord.Message | None = None
        try:
            status_msg = await message.reply(embed=verifying_embed, mention_author=True)
        except discord.HTTPException:
            pass

        result_lines: list[str] = []
        last_count = 0
        required = int(cfg.get("required_count") or 4)
        role_granted = False
        any_verified = False
        any_rejected = False
        any_pending = False

        for idx, att in enumerate(images, start=1):
            label = f"[image{idx}]({att.url})"
            if att.size > 15 * 1024 * 1024:
                result_lines.append(f"❌ {label} — Rejected (file exceeds 15 MB)")
                any_rejected = True
                continue
            raw = await att.read()
            result = await self.evaluate_and_record(
                message.guild,
                member,
                raw,
                attachment_url=att.url,
                channel_id=message.channel.id,
                message_id=message.id,
            )
            await self._send_staff_log(message.guild, member, result, att.url)
            last_count = result["count"]
            required = result["required"]
            if result["role_granted"]:
                role_granted = True

            outcome = result["outcome"]
            if outcome == "verified":
                any_verified = True
                result_lines.append(f"✅ {label} — Verified")
            elif outcome == "pending":
                any_pending = True
                result_lines.append(f"⚠️ {label} — Sent for staff review")
            else:
                any_rejected = True
                result_lines.append(f"❌ {label} — Rejected")

        role_id = cfg.get("reward_role_id")
        if role_granted and role_id:
            footer_line = f"\n\n🎉 **Role granted!** You received <@&{role_id}> (`{last_count}/{required}`)."
        elif last_count >= required:
            footer_line = f"\n\n✅ You have completed all `{required}/{required}` screenshots!"
        else:
            remaining = max(0, required - last_count)
            footer_line = f"\n\nProgress: `{last_count}/{required}` — send **{remaining}** more screenshot(s) to get the role."

        if any_verified and not any_rejected and not any_pending:
            color = discord.Color.green()
            title = "Verified"
        elif any_pending and not any_rejected:
            color = discord.Color.orange()
            title = "Review Pending"
        elif any_rejected and not any_verified and not any_pending:
            color = discord.Color.red()
            title = "Rejected"
        else:
            color = COLOR_PRIMARY
            title = "Verification Result"

        final_embed = make_embed(
            title,
            "\n".join(result_lines) + footer_line,
            color=color,
        )
        if status_msg is not None:
            try:
                await status_msg.edit(embed=final_embed)
            except discord.HTTPException:
                pass
        else:
            try:
                await message.reply(embed=final_embed, mention_author=True)
            except discord.HTTPException:
                pass

    async def _reply_outcome(
        self,
        target: discord.Message | commands.Context,
        member: discord.Member,
        result: dict[str, Any],
        cfg: dict[str, Any],
    ) -> None:
        outcome = result["outcome"]
        cnt, req = result["count"], result["required"]
        role_id = cfg.get("reward_role_id")

        if outcome == "verified":
            extra = ""
            if result["role_granted"] and role_id:
                extra = f"\n\n🎉 **Milestone Reached!** You have been awarded <@&{role_id}>!"
            elif cnt >= req and role_id:
                extra = f"\n\n✅ You have completed all `{req}` required screenshots!"
            else:
                extra = f"\n📸 Send **{req - cnt}** more unique screenshot(s) to earn the verified role."
            embed = success_embed(
                f"Screenshot Verified ({cnt}/{req})",
                f"{member.mention}, your screenshot passed metadata & duplicate checks (`#{result['submission_id']}`).{extra}",
            )
        elif outcome == "pending":
            reasons = "\n• ".join(result["reasons"])
            embed = warning_embed(
                "Flagged for Staff Review",
                f"{member.mention}, your screenshot (`#{result['submission_id']}`) triggered an anomaly warning and is waiting for staff review:\n• {reasons}",
            )
        else:
            reasons = "\n• ".join(result["reasons"])
            embed = error_embed(
                f"Verification Rejected ({cnt}/{req})",
                f"{member.mention}, this screenshot was **rejected**:\n• {reasons}",
            )

        if isinstance(target, discord.Message):
            try:
                await target.reply(embed=embed, mention_author=True)
            except discord.HTTPException:
                pass
        else:
            await target.send(embed=embed)

    # ---- Hybrid Commands ----

    @commands.hybrid_command(name="ss-setup", description="Configure the 4-screenshot verification system.")
    @is_admin_or_owner()
    @app_commands.describe(
        channel="Channel where users upload screenshots",
        reward_role="Role given after completing required screenshots",
        required_count="Number of unique screenshots required (default 4)",
        log_channel="Staff log & review channel",
        target_keyword="Target account/keyword shown in instructions (default z7esports.in)",
        strict_mode="Auto-reject suspicious ELA/metadata screenshots instead of holding for staff",
    )
    async def ss_setup(
        self,
        ctx: commands.Context,
        channel: discord.TextChannel,
        reward_role: discord.Role,
        required_count: int = 4,
        log_channel: discord.TextChannel | None = None,
        target_keyword: str = "z7esports.in",
        strict_mode: bool = False,
    ) -> None:
        if reward_role >= ctx.guild.me.top_role:
            await ctx.send(embed=error_embed("Role Hierarchy Error", "Move my role above the reward role so I can assign it."), ephemeral=True)
            return
        req = max(1, min(20, required_count))
        await self.bot.db.execute(
            """
            INSERT INTO ss_config (guild_id, channel_id, reward_role_id, log_channel_id, required_count, target_keyword, strict_mode, enabled)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            ON CONFLICT(guild_id) DO UPDATE SET
                channel_id = excluded.channel_id,
                reward_role_id = excluded.reward_role_id,
                log_channel_id = COALESCE(excluded.log_channel_id, log_channel_id),
                required_count = excluded.required_count,
                target_keyword = excluded.target_keyword,
                strict_mode = excluded.strict_mode,
                enabled = 1
            """,
            (ctx.guild.id, channel.id, reward_role.id, log_channel.id if log_channel else None, req, target_keyword.strip(), int(strict_mode)),
        )
        await ctx.send(
            embed=success_embed(
                "SS Verification Configured",
                f"**Channel:** {channel.mention}\n"
                f"**Reward Role:** {reward_role.mention}\n"
                f"**Required Screenshots:** `{req}`\n"
                f"**Target:** `{target_keyword}`\n"
                f"**Staff Log:** {log_channel.mention if log_channel else 'Not set'}\n"
                f"**Strict Mode:** `{strict_mode}`",
            )
        )

    @commands.hybrid_command(name="ss-panel", description="Post the SS Verification instruction embed in the verification channel.")
    @is_admin_or_owner()
    async def ss_panel(self, ctx: commands.Context, channel: discord.TextChannel | None = None) -> None:
        cfg = await self.bot.db.get_ss_config(ctx.guild.id)
        target = channel or (ctx.guild.get_channel(int(cfg["channel_id"])) if cfg.get("channel_id") else ctx.channel)
        if not isinstance(target, discord.TextChannel):
            target = ctx.channel
        req = int(cfg.get("required_count") or 4)
        kw = cfg.get("target_keyword") or "z7esports.in"
        role_txt = f"<@&{cfg['reward_role_id']}>" if cfg.get("reward_role_id") else "Verified Role"

        embed = make_embed(
            "📸 Screenshot Verification",
            f"Upload **{req} unique screenshots** showing you following **`{kw}`** on Instagram to unlock {role_txt}!\n\n"
            "**Automated Checks Active:**\n"
            "• ✅ Metadata & editing software scan (Photoshop/PicsArt/Canva blocked)\n"
            "• ✅ Exact & perceptual hash anti-duplicate / anti-theft check\n"
            "• ✅ Error Level Analysis (ELA) tampering check\n"
            "• ✅ Automatic role reward at `" + f"{req}/{req}" + "` verified screenshots\n\n"
            "Use `/ss-status` anytime to check your progress.",
            color=COLOR_GOLD,
            footer="Uploading edited or someone else's screenshot will be logged to staff.",
        )
        await target.send(embed=embed)
        await ctx.send(embed=success_embed("Panel Sent", f"Posted verification instructions in {target.mention}."), ephemeral=True)

    @commands.hybrid_command(name="ss-verify", description="Submit a screenshot directly via command for verification.")
    async def ss_verify(self, ctx: commands.Context, image: discord.Attachment) -> None:
        if not is_image_attachment(image):
            await ctx.send(embed=error_embed("Invalid File", "Please attach a valid image screenshot."), ephemeral=True)
            return
        if ctx.interaction:
            await ctx.interaction.response.defer()
        raw = await image.read()
        cfg = await self.bot.db.get_ss_config(ctx.guild.id)
        result = await self.evaluate_and_record(
            ctx.guild,
            ctx.author,  # type: ignore[arg-type]
            raw,
            attachment_url=image.url,
            channel_id=ctx.channel.id,
        )
        await self._send_staff_log(ctx.guild, ctx.author, result, image.url)  # type: ignore[arg-type]
        await self._reply_outcome(ctx, ctx.author, result, cfg)  # type: ignore[arg-type]

    @commands.hybrid_command(name="ss-status", description="Check screenshot verification progress for yourself or a member.")
    async def ss_status(self, ctx: commands.Context, member: discord.Member | None = None) -> None:
        target = member or ctx.author
        cfg = await self.bot.db.get_ss_config(ctx.guild.id)
        req = int(cfg.get("required_count") or 4)
        rows = await self.bot.db.fetchall(
            "SELECT id, status, created_at FROM ss_verifications WHERE guild_id = ? AND user_id = ? ORDER BY id DESC",
            (ctx.guild.id, target.id),
        )
        verified = [r for r in rows if r["status"] == "verified"]
        pending = [r for r in rows if r["status"] == "pending"]
        rejected = [r for r in rows if r["status"] == "rejected"]
        bar = "🟩" * min(req, len(verified)) + "⬜" * max(0, req - len(verified))
        embed = make_embed(
            f"📸 SS Verification Status — {target.display_name}",
            f"{bar} **`{len(verified)}/{req}` Verified**\n\n"
            f"• **Verified:** `{len(verified)}`\n"
            f"• **Pending Staff Review:** `{len(pending)}`\n"
            f"• **Rejected:** `{len(rejected)}`",
            color=COLOR_PRIMARY,
        )
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="ss-check", description="Inspect an image's metadata, hashes, and ELA score without saving.")
    @is_mod()
    async def ss_check(self, ctx: commands.Context, image: discord.Attachment) -> None:
        if not is_image_attachment(image):
            await ctx.send(embed=error_embed("Invalid Image", "Attach a valid image."), ephemeral=True)
            return
        if ctx.interaction:
            await ctx.interaction.response.defer()
        raw = await image.read()
        rep = analyze_screenshot(raw, ela_suspicious_threshold=self.bot.config.ss_ela_suspicious_threshold)
        existing_rows = await self.bot.db.fetchall(
            "SELECT id, user_id, dhash, ahash, sha256, pixel_sha256 FROM ss_verifications WHERE guild_id = ? AND status IN ('verified', 'pending')",
            (ctx.guild.id,),
        )
        exact = next((r for r in existing_rows if r["sha256"] == rep.sha256 or r["pixel_sha256"] == rep.pixel_sha256), None)
        near, dist = find_perceptual_match(rep, existing_rows, max_distance=self.bot.config.ss_phash_max_distance)

        exact_txt = f"<@{exact['user_id']}> (`#{exact['id']}`)" if exact else "None"
        near_txt = f"<@{near['user_id']}> (`#{near['id']}`, dist={dist})" if near else "None"
        meta_lines = [f"`{k}`: {v}" for k, v in list(rep.metadata_summary.items())[:10]] or ["No EXIF/PNG text tags (likely stripped or plain PNG)."]
        embed = make_embed(
            f"🔍 Forensic Report ({rep.risk_level.upper()})",
            f"**Dimensions:** `{rep.width}x{rep.height}` (`{rep.image_format}`)\n"
            f"**SHA-256:** `{rep.sha256[:16]}...`\n"
            f"**dHash / aHash:** `{rep.dhash}` / `{rep.ahash}`\n"
            f"**ELA Mean / Peak / Spike:** `{rep.ela_mean}` / `{rep.ela_max_block}` / `{rep.ela_anomaly_ratio}x`\n"
            f"**Editor Tag:** `{rep.detected_software or 'None'}`\n"
            f"**Exact DB Match:** {exact_txt}\n"
            f"**Perceptual Match:** {near_txt}",
            color=COLOR_INFO,
        )
        embed.add_field(name="Metadata Sample", value="\n".join(meta_lines)[:1000], inline=False)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="ss-reset", description="Reset a member's verified screenshots (or remove one submission ID).")
    @is_admin_or_owner()
    async def ss_reset(self, ctx: commands.Context, member: discord.Member, submission_id: int | None = None) -> None:
        if submission_id is not None:
            await self.bot.db.execute(
                "DELETE FROM ss_verifications WHERE id = ? AND guild_id = ? AND user_id = ?",
                (submission_id, ctx.guild.id, member.id),
            )
            await ctx.send(embed=success_embed("Submission Removed", f"Removed submission `#{submission_id}` for {member.mention}."))
            return
        await self.bot.db.execute(
            "DELETE FROM ss_verifications WHERE guild_id = ? AND user_id = ?",
            (ctx.guild.id, member.id),
        )
        cfg = await self.bot.db.get_ss_config(ctx.guild.id)
        if cfg.get("reward_role_id"):
            role = ctx.guild.get_role(int(cfg["reward_role_id"]))
            if role and role in member.roles and role < ctx.guild.me.top_role:
                try:
                    await member.remove_roles(role, reason=f"SS verification reset by {ctx.author}")
                except discord.HTTPException:
                    pass
        await ctx.send(embed=success_embed("Progress Reset", f"Cleared all SS verification records for {member.mention}."))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(SSVerificationCog(bot))
