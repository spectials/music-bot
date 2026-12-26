"""Complete giveaway system cog with persistent buttons, requirements, drops, reroll, pause, and edit."""

from __future__ import annotations

import json
import random
import time
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands, tasks

from utils.checks import is_admin_or_owner
from utils.embeds import (
    COLOR_GOLD,
    COLOR_PRIMARY,
    error_embed,
    format_duration,
    info_embed,
    make_embed,
    parse_duration,
    success_embed,
    warning_embed,
)


def pick_weighted_winners(entries: list[dict[str, Any]], count: int, exclude_ids: set[int] | None = None) -> list[int]:
    """Select up to `count` unique winners using weighted random draws without replacement."""
    pool = [e for e in entries if not exclude_ids or int(e["user_id"]) not in exclude_ids]
    winners: list[int] = []
    remaining = list(pool)
    while remaining and len(winners) < count:
        weights = [max(1, int(e.get("weight", 1))) for e in remaining]
        chosen = random.choices(remaining, weights=weights, k=1)[0]
        uid = int(chosen["user_id"])
        winners.append(uid)
        remaining = [e for e in remaining if int(e["user_id"]) != uid]
    return winners


class GiveawayJoinView(discord.ui.View):
    """Persistent Join Giveaway button view."""

    def __init__(self, bot: commands.Bot) -> None:
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(label="Join Giveaway", style=discord.ButtonStyle.primary, emoji="🎉", custom_id="z7nexus:gw:join")
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.guild is None or interaction.message is None:
            return
        cog: GiveawayCog | None = self.bot.get_cog("Giveaways")  # type: ignore[assignment]
        if cog is None:
            await interaction.response.send_message("Giveaway module unavailable.", ephemeral=True)
            return
        await cog.handle_join_interaction(interaction)

    @discord.ui.button(label="Entries", style=discord.ButtonStyle.secondary, emoji="👥", custom_id="z7nexus:gw:entries")
    async def entries_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.message is None:
            return
        gw = await self.bot.db.fetchone(
            "SELECT * FROM giveaways WHERE message_id = ?",
            (interaction.message.id,),
        )
        if not gw:
            await interaction.response.send_message("Giveaway record not found.", ephemeral=True)
            return
        rows = await self.bot.db.fetchall(
            "SELECT user_id, weight FROM giveaway_entries WHERE giveaway_id = ? ORDER BY entered_at ASC",
            (gw["id"],),
        )
        total_tickets = sum(int(r["weight"]) for r in rows)
        sample = ", ".join(f"<@{r['user_id']}>" for r in rows[:25]) or "No participants yet."
        if len(rows) > 25:
            sample += f" ... and **{len(rows) - 25}** more."
        await interaction.response.send_message(
            embed=info_embed(
                f"Giveaway #{gw['id']} Participants",
                f"**Unique Users:** {len(rows)}\n**Total Weighted Entries:** {total_tickets}\n\n{sample}",
            ),
            ephemeral=True,
        )


class GiveawayCreateModal(discord.ui.Modal, title="Create Giveaway"):
    prize = discord.ui.TextInput(label="Prize", placeholder="e.g. Nitro Classic / 500 INR", max_length=150)
    duration = discord.ui.TextInput(label="Duration", placeholder="e.g. 10m, 2h, 1d", max_length=20)
    winners = discord.ui.TextInput(label="Winner Count", default="1", max_length=3)
    description = discord.ui.TextInput(
        label="Description (Optional)",
        style=discord.TextStyle.paragraph,
        required=False,
        max_length=500,
    )

    def __init__(self, cog: "GiveawayCog", channel: discord.TextChannel) -> None:
        super().__init__()
        self.cog = cog
        self.target_channel = channel

    async def on_submit(self, interaction: discord.Interaction) -> None:
        secs = parse_duration(self.duration.value)
        if not secs:
            await interaction.response.send_message(embed=error_embed("Invalid Duration", "Use formats like `10m`, `2h`, `1d`."), ephemeral=True)
            return
        try:
            win_count = max(1, min(50, int(self.winners.value)))
        except ValueError:
            await interaction.response.send_message(embed=error_embed("Invalid Winner Count", "Must be a positive number."), ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        gw_id = await self.cog.create_giveaway(
            guild=interaction.guild,  # type: ignore[arg-type]
            channel=self.target_channel,
            host=interaction.user,
            prize=self.prize.value.strip(),
            duration_seconds=secs,
            winners_count=win_count,
            description=self.description.value.strip() or None,
        )
        await interaction.followup.send(
            embed=success_embed("Giveaway Launched", f"Giveaway `#{gw_id}` posted in {self.target_channel.mention}!"),
            ephemeral=True,
        )


class GiveawayCog(commands.Cog, name="Giveaways"):
    """Full giveaway system: create, start, drop, end, reroll, cancel, pause, resume, edit, blacklist."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._watcher.start()

    async def cog_load(self) -> None:
        self.bot.add_view(GiveawayJoinView(self.bot))

    async def cog_unload(self) -> None:
        self._watcher.cancel()

    @tasks.loop(seconds=5)
    async def _watcher(self) -> None:
        now = int(time.time())
        due = await self.bot.db.fetchall(
            "SELECT * FROM giveaways WHERE ended = 0 AND cancelled = 0 AND paused = 0 AND ends_at <= ?",
            (now,),
        )
        for gw in due:
            try:
                await self.finish_giveaway(int(gw["id"]))
            except Exception as exc:
                self.bot.logger.exception("Failed finishing giveaway #%s: %s", gw["id"], exc)

    @_watcher.before_loop
    async def _before_watcher(self) -> None:
        await self.bot.wait_until_ready()

    def _build_giveaway_embed(self, gw: dict[str, Any], entry_count: int = 0) -> discord.Embed:
        ended = bool(gw["ended"])
        cancelled = bool(gw["cancelled"])
        paused = bool(gw["paused"])
        winners = self.bot.db.parse_json_list(gw.get("winners_json"))

        if cancelled:
            color = discord.Color.dark_grey()
            status_line = "🚫 **Status:** Cancelled"
        elif ended:
            color = COLOR_GOLD
            winners_fmt = ", ".join(f"<@{w}>" for w in winners) if winners else "No valid entries."
            status_line = f"🏆 **Winners:** {winners_fmt}"
        elif paused:
            color = discord.Color.orange()
            rem = gw.get("remaining_on_pause") or 0
            status_line = f"⏸️ **Status:** Paused ({format_duration(int(rem))} remaining)"
        elif gw.get("giveaway_type") == "drop":
            color = COLOR_PRIMARY
            status_line = f"⚡ **Instant Drop:** First **{gw['winners_count']}** to click wins!\n⏰ **Expires:** <t:{gw['ends_at']}:R>"
        else:
            color = COLOR_PRIMARY
            status_line = f"⏰ **Ends:** <t:{gw['ends_at']}:R> (<t:{gw['ends_at']}:f>)"

        desc_parts = []
        if gw.get("description"):
            desc_parts.append(str(gw["description"]))
        desc_parts.append(status_line)
        desc_parts.append(f"👑 **Hosted by:** <@{gw['host_id']}>")
        desc_parts.append(f"🎟️ **Winners:** `{gw['winners_count']}` • **Entries:** `{entry_count}`")

        reqs = []
        if gw.get("required_role_id"):
            reqs.append(f"Required Role: <@&{gw['required_role_id']}>")
        if gw.get("bypass_role_id"):
            reqs.append(f"Bypass Role: <@&{gw['bypass_role_id']}>")
        if gw.get("bonus_role_id"):
            reqs.append(f"Bonus Role: <@&{gw['bonus_role_id']}> (`+{gw['bonus_entries']}` entries)")
        if gw.get("min_account_age_days"):
            reqs.append(f"Min Account Age: `{gw['min_account_age_days']}d`")
        if gw.get("min_server_days"):
            reqs.append(f"Min Server Days: `{gw['min_server_days']}d`")
        if reqs:
            desc_parts.append("\n**Requirements & Perks:**\n• " + "\n• ".join(reqs))

        title_prefix = "🎁 GIVEAWAY ENDED" if ended else ("🚫 CANCELLED" if cancelled else "🎉 GIVEAWAY")
        embed = make_embed(
            f"{title_prefix}: {gw['prize']}",
            "\n".join(desc_parts),
            color=color,
            footer=f"Giveaway ID: #{gw['id']}",
        )
        return embed

    async def create_giveaway(
        self,
        *,
        guild: discord.Guild,
        channel: discord.TextChannel,
        host: discord.abc.User,
        prize: str,
        duration_seconds: int,
        winners_count: int = 1,
        giveaway_type: str = "normal",
        description: str | None = None,
        required_role: discord.Role | None = None,
        bypass_role: discord.Role | None = None,
        bonus_role: discord.Role | None = None,
        bonus_entries: int = 2,
        min_account_age_days: int = 0,
        min_server_days: int = 0,
    ) -> int:
        now = int(time.time())
        ends_at = now + duration_seconds
        gw_id = await self.bot.db.execute(
            """
            INSERT INTO giveaways (
                guild_id, channel_id, host_id, prize, description, winners_count, giveaway_type,
                required_role_id, bypass_role_id, bonus_role_id, bonus_entries,
                min_account_age_days, min_server_days, starts_at, ends_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                guild.id,
                channel.id,
                host.id,
                prize,
                description,
                winners_count,
                giveaway_type,
                required_role.id if required_role else None,
                bypass_role.id if bypass_role else None,
                bonus_role.id if bonus_role else None,
                max(1, bonus_entries),
                max(0, min_account_age_days),
                max(0, min_server_days),
                now,
                ends_at,
            ),
        )
        gw = await self.bot.db.fetchone("SELECT * FROM giveaways WHERE id = ?", (gw_id,))
        assert gw is not None
        embed = self._build_giveaway_embed(gw, entry_count=0)
        msg = await channel.send(embed=embed, view=GiveawayJoinView(self.bot))
        await self.bot.db.execute("UPDATE giveaways SET message_id = ? WHERE id = ?", (msg.id, gw_id))
        return gw_id

    async def handle_join_interaction(self, interaction: discord.Interaction) -> None:
        assert interaction.guild is not None and interaction.message is not None
        member = interaction.user if isinstance(interaction.user, discord.Member) else interaction.guild.get_member(interaction.user.id)
        if member is None:
            await interaction.response.send_message("Could not resolve your member profile.", ephemeral=True)
            return

        gw = await self.bot.db.fetchone("SELECT * FROM giveaways WHERE message_id = ?", (interaction.message.id,))
        if not gw:
            await interaction.response.send_message("Giveaway not found.", ephemeral=True)
            return
        if gw["ended"] or gw["cancelled"]:
            await interaction.response.send_message("This giveaway has already ended.", ephemeral=True)
            return
        if gw["paused"]:
            await interaction.response.send_message("This giveaway is currently paused.", ephemeral=True)
            return

        # Check blacklist (user or any role)
        bl_rows = await self.bot.db.fetchall(
            "SELECT target_id, target_type FROM giveaway_blacklist WHERE guild_id = ?",
            (interaction.guild.id,),
        )
        member_role_ids = {r.id for r in member.roles}
        for bl in bl_rows:
            tid = int(bl["target_id"])
            if (bl["target_type"] == "user" and tid == member.id) or (bl["target_type"] == "role" and tid in member_role_ids):
                await interaction.response.send_message(embed=error_embed("Blacklisted", "You are blacklisted from entering giveaways in this server."), ephemeral=True)
                return

        existing = await self.bot.db.fetchone(
            "SELECT * FROM giveaway_entries WHERE giveaway_id = ? AND user_id = ?",
            (gw["id"], member.id),
        )
        if existing:
            # Toggle leave for normal giveaways; disallow leaving drop once claimed.
            if gw["giveaway_type"] == "drop":
                await interaction.response.send_message("You already claimed a spot in this drop!", ephemeral=True)
                return
            await self.bot.db.execute(
                "DELETE FROM giveaway_entries WHERE giveaway_id = ? AND user_id = ?",
                (gw["id"], member.id),
            )
            cnt_row = await self.bot.db.fetchone("SELECT COUNT(*) AS cnt FROM giveaway_entries WHERE giveaway_id = ?", (gw["id"],))
            cnt = int(cnt_row["cnt"]) if cnt_row else 0
            await interaction.response.send_message(embed=info_embed("Entry Withdrawn", f"You left giveaway `#{gw['id']}`."), ephemeral=True)
            try:
                await interaction.message.edit(embed=self._build_giveaway_embed(gw, cnt))
            except discord.HTTPException:
                pass
            return

        # Requirement checks (unless user holds bypass role)
        bypass_role_id = gw.get("bypass_role_id")
        has_bypass = bool(bypass_role_id and int(bypass_role_id) in member_role_ids)
        if not has_bypass:
            req_role_id = gw.get("required_role_id")
            if req_role_id and int(req_role_id) not in member_role_ids:
                await interaction.response.send_message(
                    embed=error_embed("Missing Required Role", f"You must have <@&{req_role_id}> to join this giveaway."),
                    ephemeral=True,
                )
                return
            min_acc = int(gw.get("min_account_age_days") or 0)
            if min_acc > 0:
                acc_days = (discord.utils.utcnow() - member.created_at).days
                if acc_days < min_acc:
                    await interaction.response.send_message(
                        embed=error_embed("Account Too New", f"Your Discord account must be at least **{min_acc} days** old (yours: {acc_days}d)."),
                        ephemeral=True,
                    )
                    return
            min_srv = int(gw.get("min_server_days") or 0)
            if min_srv > 0 and member.joined_at:
                srv_days = (discord.utils.utcnow() - member.joined_at).days
                if srv_days < min_srv:
                    await interaction.response.send_message(
                        embed=error_embed("Not Enough Server Time", f"You must be in this server for at least **{min_srv} days** (yours: {srv_days}d)."),
                        ephemeral=True,
                    )
                    return

        weight = 1
        bonus_role_id = gw.get("bonus_role_id")
        if bonus_role_id and int(bonus_role_id) in member_role_ids:
            weight += int(gw.get("bonus_entries") or 1)

        await self.bot.db.execute(
            "INSERT INTO giveaway_entries (giveaway_id, user_id, weight, entered_at) VALUES (?, ?, ?, ?)",
            (gw["id"], member.id, weight, int(time.time())),
        )
        cnt_row = await self.bot.db.fetchone("SELECT COUNT(*) AS cnt FROM giveaway_entries WHERE giveaway_id = ?", (gw["id"],))
        cnt = int(cnt_row["cnt"]) if cnt_row else 1

        await interaction.response.send_message(
            embed=success_embed("Entry Confirmed!", f"You entered **{gw['prize']}** with `{weight}` ticket(s)!"),
            ephemeral=True,
        )
        try:
            await interaction.message.edit(embed=self._build_giveaway_embed(gw, cnt))
        except discord.HTTPException:
            pass

        if gw["giveaway_type"] == "drop" and cnt >= int(gw["winners_count"]):
            await self.finish_giveaway(int(gw["id"]))

    async def finish_giveaway(self, giveaway_id: int) -> list[int]:
        gw = await self.bot.db.fetchone("SELECT * FROM giveaways WHERE id = ?", (giveaway_id,))
        if not gw or gw["ended"] or gw["cancelled"]:
            return []

        entries = await self.bot.db.fetchall(
            "SELECT user_id, weight FROM giveaway_entries WHERE giveaway_id = ?",
            (giveaway_id,),
        )
        winners = pick_weighted_winners(entries, int(gw["winners_count"]))
        await self.bot.db.execute(
            "UPDATE giveaways SET ended = 1, paused = 0, winners_json = ? WHERE id = ?",
            (json.dumps(winners), giveaway_id),
        )
        updated = await self.bot.db.fetchone("SELECT * FROM giveaways WHERE id = ?", (giveaway_id,))
        assert updated is not None

        guild = self.bot.get_guild(int(gw["guild_id"]))
        channel = guild.get_channel(int(gw["channel_id"])) if guild else None
        if isinstance(channel, discord.TextChannel):
            if gw.get("message_id"):
                try:
                    msg = await channel.fetch_message(int(gw["message_id"]))
                    disabled_view = GiveawayJoinView(self.bot)
                    for item in disabled_view.children:
                        if isinstance(item, discord.ui.Button) and item.custom_id == "z7nexus:gw:join":
                            item.disabled = True
                            item.label = "Giveaway Ended"
                    await msg.edit(embed=self._build_giveaway_embed(updated, len(entries)), view=disabled_view)
                except discord.HTTPException:
                    pass

            if winners:
                mentions = ", ".join(f"<@{w}>" for w in winners)
                await channel.send(
                    content=mentions,
                    embed=make_embed(
                        "🎉 Congratulations!",
                        f"{mentions} won **{gw['prize']}**!\nHost: <@{gw['host_id']}> • Giveaway `#{giveaway_id}`",
                        color=COLOR_GOLD,
                    ),
                )
            else:
                await channel.send(
                    embed=warning_embed("Giveaway Ended", f"No valid participants entered **{gw['prize']}** (`#{giveaway_id}`).")
                )
        return winners

    async def _resolve_gw(self, guild_id: int, giveaway_id: int | None) -> dict[str, Any] | None:
        if giveaway_id is not None:
            return await self.bot.db.fetchone("SELECT * FROM giveaways WHERE id = ? AND guild_id = ?", (giveaway_id, guild_id))
        return await self.bot.db.fetchone(
            "SELECT * FROM giveaways WHERE guild_id = ? ORDER BY id DESC LIMIT 1",
            (guild_id,),
        )

    # ---- Hybrid Command Group + Shortcut Aliases ----

    @commands.hybrid_group(name="giveaway", aliases=["gw"], description="Manage giveaways.")
    async def giveaway(self, ctx: commands.Context) -> None:
        if ctx.invoked_subcommand is None:
            await ctx.send(
                embed=info_embed(
                    "Giveaway Commands",
                    "`gcreate`, `gstart`, `gdrop`, `gend`, `greroll`, `gcancel`, `gpause`, `gresume`, `gedit`, `glist`, `ginfo`, `gblacklist`",
                )
            )

    @giveaway.command(name="create", description="Open an interactive modal to create a giveaway.")
    @is_admin_or_owner()
    async def gw_create_sub(self, ctx: commands.Context, channel: discord.TextChannel | None = None) -> None:
        target = channel or ctx.channel
        if ctx.interaction:
            await ctx.interaction.response.send_modal(GiveawayCreateModal(self, target))
        else:
            await ctx.send(embed=info_embed("Use Quick Start", f"In prefix mode use `{ctx.prefix}gstart <duration> <winners> <prize>` or slash `/giveaway create`."))

    @commands.command(name="gcreate")
    @is_admin_or_owner()
    async def gcreate(self, ctx: commands.Context, channel: discord.TextChannel | None = None) -> None:
        await self.gw_create_sub(ctx, channel)

    @giveaway.command(name="start", description="Start a giveaway with optional role & age requirements.")
    @is_admin_or_owner()
    @app_commands.describe(
        duration="Duration e.g. 10m, 2h, 1d",
        winners="Number of winners",
        prize="Prize name",
        channel="Target channel",
        required_role="Role required to join",
        bypass_role="Role that bypasses requirements",
        bonus_role="Role that gets extra entries",
        bonus_entries="Extra entries for bonus role",
        min_account_days="Minimum Discord account age in days",
        min_server_days="Minimum days in server",
    )
    async def gstart(
        self,
        ctx: commands.Context,
        duration: str,
        winners: int,
        prize: str,
        channel: discord.TextChannel | None = None,
        required_role: discord.Role | None = None,
        bypass_role: discord.Role | None = None,
        bonus_role: discord.Role | None = None,
        bonus_entries: int = 2,
        min_account_days: int = 0,
        min_server_days: int = 0,
    ) -> None:
        secs = parse_duration(duration)
        if not secs:
            await ctx.send(embed=error_embed("Invalid Duration", "Use formats like `30s`, `10m`, `2h`, `1d`."), ephemeral=True)
            return
        if winners < 1 or winners > 50:
            await ctx.send(embed=error_embed("Invalid Winners", "Winner count must be between 1 and 50."), ephemeral=True)
            return
        target = channel or ctx.channel
        gw_id = await self.create_giveaway(
            guild=ctx.guild,
            channel=target,
            host=ctx.author,
            prize=prize,
            duration_seconds=secs,
            winners_count=winners,
            required_role=required_role,
            bypass_role=bypass_role,
            bonus_role=bonus_role,
            bonus_entries=bonus_entries,
            min_account_age_days=min_account_days,
            min_server_days=min_server_days,
        )
        await ctx.send(embed=success_embed("Giveaway Started", f"Giveaway `#{gw_id}` for **{prize}** started in {target.mention}!"), ephemeral=True)

    @commands.command(name="gstart")
    @is_admin_or_owner()
    async def gstart_prefix(self, ctx: commands.Context, duration: str, winners: int, *, prize: str) -> None:
        await self.gstart(ctx, duration, winners, prize)

    @giveaway.command(name="drop", description="Start an instant drop giveaway (first N clickers win).")
    @is_admin_or_owner()
    async def gdrop(
        self,
        ctx: commands.Context,
        winners: int,
        prize: str,
        expires_in: str = "10m",
        channel: discord.TextChannel | None = None,
    ) -> None:
        secs = parse_duration(expires_in) or 600
        target = channel or ctx.channel
        gw_id = await self.create_giveaway(
            guild=ctx.guild,
            channel=target,
            host=ctx.author,
            prize=prize,
            duration_seconds=secs,
            winners_count=max(1, min(25, winners)),
            giveaway_type="drop",
        )
        await ctx.send(embed=success_embed("Drop Launched", f"Drop `#{gw_id}` posted in {target.mention}!"), ephemeral=True)

    @commands.command(name="gdrop")
    @is_admin_or_owner()
    async def gdrop_prefix(self, ctx: commands.Context, winners: int, *, prize: str) -> None:
        await self.gdrop(ctx, winners, prize)

    @giveaway.command(name="end", description="End an active giveaway immediately and draw winners.")
    @is_admin_or_owner()
    async def gend(self, ctx: commands.Context, giveaway_id: int | None = None) -> None:
        gw = await self._resolve_gw(ctx.guild.id, giveaway_id)
        if not gw or gw["ended"] or gw["cancelled"]:
            await ctx.send(embed=error_embed("Not Active", "No active giveaway found with that ID."), ephemeral=True)
            return
        winners = await self.finish_giveaway(int(gw["id"]))
        summary = ", ".join(f"<@{w}>" for w in winners) if winners else "No winners (no entries)."
        await ctx.send(embed=success_embed("Giveaway Ended", f"Giveaway `#{gw['id']}` ended. Winners: {summary}"))

    @commands.command(name="gend")
    @is_admin_or_owner()
    async def gend_prefix(self, ctx: commands.Context, giveaway_id: int | None = None) -> None:
        await self.gend(ctx, giveaway_id)

    @giveaway.command(name="reroll", description="Reroll new winner(s) from an ended giveaway.")
    @is_admin_or_owner()
    async def greroll(self, ctx: commands.Context, giveaway_id: int | None = None, count: int = 1) -> None:
        gw = await self._resolve_gw(ctx.guild.id, giveaway_id)
        if not gw or not gw["ended"]:
            await ctx.send(embed=error_embed("Not Ended", "Only ended giveaways can be rerolled."), ephemeral=True)
            return
        entries = await self.bot.db.fetchall(
            "SELECT user_id, weight FROM giveaway_entries WHERE giveaway_id = ?",
            (gw["id"],),
        )
        prev_winners = set(int(x) for x in self.bot.db.parse_json_list(gw.get("winners_json")))
        new_winners = pick_weighted_winners(entries, max(1, count), exclude_ids=prev_winners)
        if not new_winners:
            new_winners = pick_weighted_winners(entries, max(1, count))
        if not new_winners:
            await ctx.send(embed=error_embed("No Entries", "There are no participants to reroll from."), ephemeral=True)
            return
        all_winners = list(prev_winners | set(new_winners))
        await self.bot.db.execute("UPDATE giveaways SET winners_json = ? WHERE id = ?", (json.dumps(all_winners), gw["id"]))
        mentions = ", ".join(f"<@{w}>" for w in new_winners)
        ch = ctx.guild.get_channel(int(gw["channel_id"])) or ctx.channel
        await ch.send(content=mentions, embed=make_embed("🔁 Giveaway Reroll!", f"New winner(s) for **{gw['prize']}** (`#{gw['id']}`): {mentions}", color=COLOR_GOLD))
        await ctx.send(embed=success_embed("Rerolled", f"Picked {mentions}."), ephemeral=True)

    @commands.command(name="greroll")
    @is_admin_or_owner()
    async def greroll_prefix(self, ctx: commands.Context, giveaway_id: int | None = None, count: int = 1) -> None:
        await self.greroll(ctx, giveaway_id, count)

    @giveaway.command(name="cancel", description="Cancel a giveaway without drawing winners.")
    @is_admin_or_owner()
    async def gcancel(self, ctx: commands.Context, giveaway_id: int | None = None) -> None:
        gw = await self._resolve_gw(ctx.guild.id, giveaway_id)
        if not gw or gw["ended"] or gw["cancelled"]:
            await ctx.send(embed=error_embed("Not Active", "Giveaway is already ended or cancelled."), ephemeral=True)
            return
        await self.bot.db.execute("UPDATE giveaways SET cancelled = 1 WHERE id = ?", (gw["id"],))
        updated = await self.bot.db.fetchone("SELECT * FROM giveaways WHERE id = ?", (gw["id"],))
        ch = ctx.guild.get_channel(int(gw["channel_id"]))
        if isinstance(ch, discord.TextChannel) and gw.get("message_id") and updated:
            try:
                msg = await ch.fetch_message(int(gw["message_id"]))
                await msg.edit(embed=self._build_giveaway_embed(updated, 0), view=None)
            except discord.HTTPException:
                pass
        await ctx.send(embed=success_embed("Giveaway Cancelled", f"Giveaway `#{gw['id']}` (**{gw['prize']}**) cancelled."))

    @commands.command(name="gcancel")
    @is_admin_or_owner()
    async def gcancel_prefix(self, ctx: commands.Context, giveaway_id: int | None = None) -> None:
        await self.gcancel(ctx, giveaway_id)

    @giveaway.command(name="pause", description="Pause an active giveaway.")
    @is_admin_or_owner()
    async def gpause(self, ctx: commands.Context, giveaway_id: int | None = None) -> None:
        gw = await self._resolve_gw(ctx.guild.id, giveaway_id)
        if not gw or gw["ended"] or gw["cancelled"] or gw["paused"]:
            await ctx.send(embed=error_embed("Cannot Pause", "Giveaway is not running."), ephemeral=True)
            return
        rem = max(1, int(gw["ends_at"]) - int(time.time()))
        await self.bot.db.execute("UPDATE giveaways SET paused = 1, remaining_on_pause = ? WHERE id = ?", (rem, gw["id"]))
        updated = await self.bot.db.fetchone("SELECT * FROM giveaways WHERE id = ?", (gw["id"],))
        cnt_row = await self.bot.db.fetchone("SELECT COUNT(*) AS cnt FROM giveaway_entries WHERE giveaway_id = ?", (gw["id"],))
        cnt = int(cnt_row["cnt"]) if cnt_row else 0
        ch = ctx.guild.get_channel(int(gw["channel_id"]))
        if isinstance(ch, discord.TextChannel) and gw.get("message_id") and updated:
            try:
                msg = await ch.fetch_message(int(gw["message_id"]))
                await msg.edit(embed=self._build_giveaway_embed(updated, cnt))
            except discord.HTTPException:
                pass
        await ctx.send(embed=success_embed("Giveaway Paused", f"Paused `#{gw['id']}` with `{format_duration(rem)}` remaining."))

    @commands.command(name="gpause")
    @is_admin_or_owner()
    async def gpause_prefix(self, ctx: commands.Context, giveaway_id: int | None = None) -> None:
        await self.gpause(ctx, giveaway_id)

    @giveaway.command(name="resume", description="Resume a paused giveaway.")
    @is_admin_or_owner()
    async def gresume(self, ctx: commands.Context, giveaway_id: int | None = None) -> None:
        gw = await self._resolve_gw(ctx.guild.id, giveaway_id)
        if not gw or not gw["paused"] or gw["ended"] or gw["cancelled"]:
            await ctx.send(embed=error_embed("Cannot Resume", "Giveaway is not paused."), ephemeral=True)
            return
        rem = max(5, int(gw.get("remaining_on_pause") or 60))
        new_end = int(time.time()) + rem
        await self.bot.db.execute("UPDATE giveaways SET paused = 0, ends_at = ?, remaining_on_pause = NULL WHERE id = ?", (new_end, gw["id"]))
        updated = await self.bot.db.fetchone("SELECT * FROM giveaways WHERE id = ?", (gw["id"],))
        cnt_row = await self.bot.db.fetchone("SELECT COUNT(*) AS cnt FROM giveaway_entries WHERE giveaway_id = ?", (gw["id"],))
        cnt = int(cnt_row["cnt"]) if cnt_row else 0
        ch = ctx.guild.get_channel(int(gw["channel_id"]))
        if isinstance(ch, discord.TextChannel) and gw.get("message_id") and updated:
            try:
                msg = await ch.fetch_message(int(gw["message_id"]))
                await msg.edit(embed=self._build_giveaway_embed(updated, cnt))
            except discord.HTTPException:
                pass
        await ctx.send(embed=success_embed("Giveaway Resumed", f"Resumed `#{gw['id']}`, ending <t:{new_end}:R>."))

    @commands.command(name="gresume")
    @is_admin_or_owner()
    async def gresume_prefix(self, ctx: commands.Context, giveaway_id: int | None = None) -> None:
        await self.gresume(ctx, giveaway_id)

    @giveaway.command(name="edit", description="Edit prize, winner count, or add extra time (+30m) to a giveaway.")
    @is_admin_or_owner()
    async def gedit(
        self,
        ctx: commands.Context,
        giveaway_id: int,
        add_time: str | None = None,
        winners: int | None = None,
        *,
        prize: str | None = None,
    ) -> None:
        gw = await self.bot.db.fetchone("SELECT * FROM giveaways WHERE id = ? AND guild_id = ?", (giveaway_id, ctx.guild.id))
        if not gw or gw["ended"] or gw["cancelled"]:
            await ctx.send(embed=error_embed("Not Active", "Only active giveaways can be edited."), ephemeral=True)
            return
        new_end = int(gw["ends_at"])
        if add_time:
            extra = parse_duration(add_time.lstrip("+"))
            if not extra:
                await ctx.send(embed=error_embed("Invalid Time", "Use format like `+30m` or `1h`."), ephemeral=True)
                return
            new_end += extra
        new_winners = max(1, min(50, winners)) if winners is not None else int(gw["winners_count"])
        new_prize = prize.strip() if prize else gw["prize"]
        await self.bot.db.execute(
            "UPDATE giveaways SET ends_at = ?, winners_count = ?, prize = ? WHERE id = ?",
            (new_end, new_winners, new_prize, giveaway_id),
        )
        updated = await self.bot.db.fetchone("SELECT * FROM giveaways WHERE id = ?", (giveaway_id,))
        cnt_row = await self.bot.db.fetchone("SELECT COUNT(*) AS cnt FROM giveaway_entries WHERE giveaway_id = ?", (giveaway_id,))
        cnt = int(cnt_row["cnt"]) if cnt_row else 0
        ch = ctx.guild.get_channel(int(gw["channel_id"]))
        if isinstance(ch, discord.TextChannel) and gw.get("message_id") and updated:
            try:
                msg = await ch.fetch_message(int(gw["message_id"]))
                await msg.edit(embed=self._build_giveaway_embed(updated, cnt))
            except discord.HTTPException:
                pass
        await ctx.send(embed=success_embed("Giveaway Updated", f"Updated giveaway `#{giveaway_id}`."))

    @commands.command(name="gedit")
    @is_admin_or_owner()
    async def gedit_prefix(
        self,
        ctx: commands.Context,
        giveaway_id: int,
        add_time: str | None = None,
        winners: int | None = None,
        *,
        prize: str | None = None,
    ) -> None:
        await self.gedit(ctx, giveaway_id, add_time, winners, prize=prize)

    @giveaway.command(name="list", description="List all active giveaways in this server.")
    async def glist(self, ctx: commands.Context) -> None:
        rows = await self.bot.db.fetchall(
            "SELECT * FROM giveaways WHERE guild_id = ? AND ended = 0 AND cancelled = 0 ORDER BY ends_at ASC",
            (ctx.guild.id,),
        )
        if not rows:
            await ctx.send(embed=info_embed("No Active Giveaways", "There are no running giveaways right now."))
            return
        lines = []
        for gw in rows[:15]:
            state = "⏸️ Paused" if gw["paused"] else f"Ends <t:{gw['ends_at']}:R>"
            lines.append(f"`#{gw['id']}` **{gw['prize']}** ({gw['winners_count']}w) in <#{gw['channel_id']}> • {state}")
        await ctx.send(embed=make_embed(f"🎉 Active Giveaways ({len(rows)})", "\n".join(lines), color=COLOR_PRIMARY))

    @commands.command(name="glist")
    async def glist_prefix(self, ctx: commands.Context) -> None:
        await self.glist(ctx)

    @giveaway.command(name="info", description="View detailed information about a giveaway.")
    async def ginfo(self, ctx: commands.Context, giveaway_id: int) -> None:
        gw = await self.bot.db.fetchone("SELECT * FROM giveaways WHERE id = ? AND guild_id = ?", (giveaway_id, ctx.guild.id))
        if not gw:
            await ctx.send(embed=error_embed("Not Found", f"Giveaway `#{giveaway_id}` not found."), ephemeral=True)
            return
        cnt_row = await self.bot.db.fetchone("SELECT COUNT(*) AS cnt FROM giveaway_entries WHERE giveaway_id = ?", (giveaway_id,))
        cnt = int(cnt_row["cnt"]) if cnt_row else 0
        await ctx.send(embed=self._build_giveaway_embed(gw, cnt))

    @commands.command(name="ginfo")
    async def ginfo_prefix(self, ctx: commands.Context, giveaway_id: int) -> None:
        await self.ginfo(ctx, giveaway_id)

    @giveaway.command(name="blacklist", description="Blacklist or unblacklist a user or role from giveaways.")
    @is_admin_or_owner()
    async def gblacklist(
        self,
        ctx: commands.Context,
        action: str,
        user: discord.Member | None = None,
        role: discord.Role | None = None,
    ) -> None:
        target = user or role
        if target is None:
            await ctx.send(embed=error_embed("Missing Target", "Specify a `user` or a `role`."), ephemeral=True)
            return
        t_type = "user" if isinstance(target, (discord.Member, discord.User)) else "role"
        if action.lower() in {"add", "ban", "block"}:
            await self.bot.db.execute(
                "INSERT OR REPLACE INTO giveaway_blacklist (guild_id, target_id, target_type, added_by, created_at) VALUES (?, ?, ?, ?, ?)",
                (ctx.guild.id, target.id, t_type, ctx.author.id, int(time.time())),
            )
            await ctx.send(embed=success_embed("Giveaway Blacklist Added", f"{target.mention} can no longer join giveaways."))
        else:
            await self.bot.db.execute(
                "DELETE FROM giveaway_blacklist WHERE guild_id = ? AND target_id = ?",
                (ctx.guild.id, target.id),
            )
            await ctx.send(embed=success_embed("Giveaway Blacklist Removed", f"{target.mention} can join giveaways again."))

    @commands.command(name="gblacklist")
    @is_admin_or_owner()
    async def gblacklist_prefix(
        self,
        ctx: commands.Context,
        action: str,
        user: discord.Member | None = None,
        role: discord.Role | None = None,
    ) -> None:
        await self.gblacklist(ctx, action, user, role)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(GiveawayCog(bot))
