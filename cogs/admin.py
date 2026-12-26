"""Admin, moderation, and server configuration cog."""

from __future__ import annotations

import asyncio
import time
from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands, tasks

from utils.checks import is_admin_or_owner, is_mod
from utils.embeds import (
    COLOR_INFO,
    COLOR_PRIMARY,
    PaginatorView,
    error_embed,
    format_duration,
    info_embed,
    make_embed,
    parse_duration,
    success_embed,
    warning_embed,
)


class NukeConfirmView(discord.ui.View):
    def __init__(self, author_id: int) -> None:
        super().__init__(timeout=30.0)
        self.author_id = author_id
        self.confirmed = False

    @discord.ui.button(label="Confirm Nuke", style=discord.ButtonStyle.danger, emoji="💣")
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("Only the command author can confirm.", ephemeral=True)
            return
        self.confirmed = True
        self.stop()
        await interaction.response.defer()

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("Only the command author can cancel.", ephemeral=True)
            return
        self.stop()
        await interaction.response.edit_message(embed=info_embed("Nuke Cancelled", "Channel was kept intact."), view=None)


class AdminCog(commands.Cog, name="Admin"):
    """Moderation, member management, and server administration."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._tempban_loop.start()

    async def cog_unload(self) -> None:
        self._tempban_loop.cancel()

    async def _log_mod_action(
        self,
        guild: discord.Guild,
        target_id: int,
        moderator: discord.abc.User,
        action: str,
        reason: str,
        duration_seconds: int | None = None,
    ) -> None:
        await self.bot.db.execute(
            """
            INSERT INTO mod_logs (guild_id, target_id, moderator_id, action, reason, duration_seconds, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (guild.id, target_id, moderator.id, action, reason, duration_seconds, int(time.time())),
        )
        settings = await self.bot.db.ensure_guild(guild.id)
        log_ch_id = settings.get("mod_log_channel_id")
        if not log_ch_id:
            return
        channel = guild.get_channel(int(log_ch_id))
        if not isinstance(channel, discord.TextChannel):
            return
        embed = make_embed(
            f"🛡️ Moderation: {action.upper()}",
            color=COLOR_INFO,
            footer=f"Target ID: {target_id}",
        )
        embed.add_field(name="Target", value=f"<@{target_id}> (`{target_id}`)", inline=True)
        embed.add_field(name="Moderator", value=f"{moderator.mention} (`{moderator.id}`)", inline=True)
        if duration_seconds:
            embed.add_field(name="Duration", value=format_duration(duration_seconds), inline=True)
        embed.add_field(name="Reason", value=reason or "No reason provided", inline=False)
        try:
            await channel.send(embed=embed)
        except discord.HTTPException:
            pass

    @tasks.loop(seconds=30)
    async def _tempban_loop(self) -> None:
        now = int(time.time())
        rows = await self.bot.db.fetchall(
            """
            SELECT * FROM mod_logs
            WHERE action = 'tempban' AND duration_seconds IS NOT NULL
              AND (created_at + duration_seconds) <= ?
            """,
            (now,),
        )
        for row in rows:
            guild = self.bot.get_guild(int(row["guild_id"]))
            if guild is None:
                continue
            target_id = int(row["target_id"])
            try:
                await guild.unban(discord.Object(id=target_id), reason="Tempban expired")
            except discord.HTTPException:
                pass
            await self.bot.db.execute(
                "UPDATE mod_logs SET action = 'tempban_expired' WHERE id = ?",
                (row["id"],),
            )

    @_tempban_loop.before_loop
    async def _before_tempban_loop(self) -> None:
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if member.bot:
            return
        settings = await self.bot.db.ensure_guild(member.guild.id)
        autorole_id = settings.get("autorole_id")
        if autorole_id:
            role = member.guild.get_role(int(autorole_id))
            if role and role < member.guild.me.top_role:
                try:
                    await member.add_roles(role, reason="Auto-role on join")
                except discord.HTTPException:
                    pass

        welcome_ch_id = settings.get("welcome_channel_id")
        if welcome_ch_id:
            ch = member.guild.get_channel(int(welcome_ch_id))
            if isinstance(ch, discord.TextChannel):
                template = settings.get("welcome_message") or "Welcome {mention} to **{server}**! You are member #{count}."
                rendered = (
                    template.replace("{mention}", member.mention)
                    .replace("{user}", str(member))
                    .replace("{server}", member.guild.name)
                    .replace("{count}", str(member.guild.member_count or 0))
                )
                embed = make_embed("👋 Welcome!", rendered, color=COLOR_PRIMARY)
                embed.set_thumbnail(url=member.display_avatar.url)
                try:
                    await ch.send(embed=embed)
                except discord.HTTPException:
                    pass

    def _check_hierarchy(self, ctx: commands.Context, target: discord.Member) -> str | None:
        if target.id == ctx.author.id:
            return "You cannot target yourself."
        if target.id == ctx.guild.owner_id:
            return "You cannot moderate the server owner."
        if ctx.author.id != ctx.guild.owner_id and target.top_role >= ctx.author.top_role:
            return "Your highest role must be above the target's highest role."
        if target.top_role >= ctx.guild.me.top_role:
            return "My highest role is not high enough to moderate that member."
        return None

    # ---- Moderation commands ----

    @commands.hybrid_command(name="ban", description="Ban a member from the server.")
    @is_mod()
    @commands.bot_has_permissions(ban_members=True)
    @app_commands.describe(member="Member to ban", delete_days="Days of messages to delete (0-7)", reason="Reason for the ban")
    async def ban(
        self,
        ctx: commands.Context,
        member: discord.Member,
        delete_days: int = 0,
        *,
        reason: str = "No reason provided",
    ) -> None:
        err = self._check_hierarchy(ctx, member)
        if err:
            await ctx.send(embed=error_embed("Cannot Ban", err), ephemeral=True)
            return
        delete_seconds = max(0, min(7, delete_days)) * 86400
        try:
            await member.send(embed=warning_embed(f"Banned from {ctx.guild.name}", f"Reason: {reason}"))
        except discord.HTTPException:
            pass
        await member.ban(delete_message_seconds=delete_seconds, reason=f"{ctx.author}: {reason}")
        await self._log_mod_action(ctx.guild, member.id, ctx.author, "ban", reason)
        await ctx.send(embed=success_embed("Member Banned", f"**{member}** (`{member.id}`) has been banned.\n**Reason:** {reason}"))

    @commands.hybrid_command(name="tempban", description="Temporarily ban a member (e.g. 1d, 12h).")
    @is_mod()
    @commands.bot_has_permissions(ban_members=True)
    @app_commands.describe(member="Member to ban", duration="Duration (e.g. 30m, 2h, 3d)", reason="Reason for tempban")
    async def tempban(
        self,
        ctx: commands.Context,
        member: discord.Member,
        duration: str,
        *,
        reason: str = "No reason provided",
    ) -> None:
        secs = parse_duration(duration)
        if not secs:
            await ctx.send(embed=error_embed("Invalid Duration", "Use formats like `30m`, `6h`, `3d`."), ephemeral=True)
            return
        err = self._check_hierarchy(ctx, member)
        if err:
            await ctx.send(embed=error_embed("Cannot Tempban", err), ephemeral=True)
            return
        await member.ban(reason=f"Tempban ({format_duration(secs)}) by {ctx.author}: {reason}")
        await self._log_mod_action(ctx.guild, member.id, ctx.author, "tempban", reason, secs)
        await ctx.send(
            embed=success_embed(
                "Member Temporarily Banned",
                f"**{member}** banned for **{format_duration(secs)}**.\n**Reason:** {reason}",
            )
        )

    @commands.hybrid_command(name="softban", description="Ban and immediately unban a member to clear their recent messages.")
    @is_mod()
    @commands.bot_has_permissions(ban_members=True)
    async def softban(self, ctx: commands.Context, member: discord.Member, *, reason: str = "Softban cleanup") -> None:
        err = self._check_hierarchy(ctx, member)
        if err:
            await ctx.send(embed=error_embed("Cannot Softban", err), ephemeral=True)
            return
        await member.ban(delete_message_seconds=7 * 86400, reason=f"Softban by {ctx.author}: {reason}")
        await ctx.guild.unban(member, reason="Softban immediate unban")
        await self._log_mod_action(ctx.guild, member.id, ctx.author, "softban", reason)
        await ctx.send(embed=success_embed("Member Softbanned", f"Cleared messages and kicked **{member}**."))

    @commands.hybrid_command(name="unban", description="Unban a user by their Discord ID.")
    @is_mod()
    @commands.bot_has_permissions(ban_members=True)
    async def unban(self, ctx: commands.Context, user_id: str, *, reason: str = "No reason provided") -> None:
        if not user_id.isdigit():
            await ctx.send(embed=error_embed("Invalid User ID", "Provide a numeric Discord user ID."), ephemeral=True)
            return
        uid = int(user_id)
        try:
            await ctx.guild.unban(discord.Object(id=uid), reason=f"{ctx.author}: {reason}")
        except discord.NotFound:
            await ctx.send(embed=error_embed("Not Banned", f"User `{uid}` is not currently banned."), ephemeral=True)
            return
        await self._log_mod_action(ctx.guild, uid, ctx.author, "unban", reason)
        await ctx.send(embed=success_embed("User Unbanned", f"Unbanned <@{uid}> (`{uid}`).\n**Reason:** {reason}"))

    @commands.hybrid_command(name="kick", description="Kick a member from the server.")
    @is_mod()
    @commands.bot_has_permissions(kick_members=True)
    async def kick(self, ctx: commands.Context, member: discord.Member, *, reason: str = "No reason provided") -> None:
        err = self._check_hierarchy(ctx, member)
        if err:
            await ctx.send(embed=error_embed("Cannot Kick", err), ephemeral=True)
            return
        await member.kick(reason=f"{ctx.author}: {reason}")
        await self._log_mod_action(ctx.guild, member.id, ctx.author, "kick", reason)
        await ctx.send(embed=success_embed("Member Kicked", f"**{member}** was kicked.\n**Reason:** {reason}"))

    @commands.hybrid_command(name="timeout", aliases=["mute"], description="Timeout (mute) a member for a duration.")
    @is_mod()
    @commands.bot_has_permissions(moderate_members=True)
    async def timeout(
        self,
        ctx: commands.Context,
        member: discord.Member,
        duration: str = "10m",
        *,
        reason: str = "No reason provided",
    ) -> None:
        secs = parse_duration(duration)
        if not secs or secs > 28 * 86400:
            await ctx.send(embed=error_embed("Invalid Duration", "Duration must be between 1s and 28d."), ephemeral=True)
            return
        err = self._check_hierarchy(ctx, member)
        if err:
            await ctx.send(embed=error_embed("Cannot Timeout", err), ephemeral=True)
            return
        await member.timeout(timedelta(seconds=secs), reason=f"{ctx.author}: {reason}")
        await self._log_mod_action(ctx.guild, member.id, ctx.author, "timeout", reason, secs)
        await ctx.send(embed=success_embed("Member Timed Out", f"{member.mention} muted for **{format_duration(secs)}**.\n**Reason:** {reason}"))

    @commands.hybrid_command(name="untimeout", aliases=["unmute"], description="Remove timeout from a member.")
    @is_mod()
    @commands.bot_has_permissions(moderate_members=True)
    async def untimeout(self, ctx: commands.Context, member: discord.Member, *, reason: str = "Timeout removed") -> None:
        await member.timeout(None, reason=f"{ctx.author}: {reason}")
        await self._log_mod_action(ctx.guild, member.id, ctx.author, "untimeout", reason)
        await ctx.send(embed=success_embed("Timeout Removed", f"{member.mention} can speak again."))

    # ---- Warning system ----

    @commands.hybrid_command(name="warn", description="Issue a warning to a member.")
    @is_mod()
    async def warn(self, ctx: commands.Context, member: discord.Member, *, reason: str) -> None:
        if member.bot:
            await ctx.send(embed=error_embed("Invalid Target", "Bots cannot be warned."), ephemeral=True)
            return
        warn_id = await self.bot.db.execute(
            "INSERT INTO warnings (guild_id, user_id, moderator_id, reason, created_at) VALUES (?, ?, ?, ?, ?)",
            (ctx.guild.id, member.id, ctx.author.id, reason, int(time.time())),
        )
        await self._log_mod_action(ctx.guild, member.id, ctx.author, "warn", reason)
        total_row = await self.bot.db.fetchone(
            "SELECT COUNT(*) AS cnt FROM warnings WHERE guild_id = ? AND user_id = ?",
            (ctx.guild.id, member.id),
        )
        total = int(total_row["cnt"]) if total_row else 1
        try:
            await member.send(embed=warning_embed(f"Warning in {ctx.guild.name}", f"**Reason:** {reason}\nTotal warnings: **{total}**"))
        except discord.HTTPException:
            pass
        await ctx.send(embed=success_embed("Member Warned", f"Warned {member.mention} (Case `#{warn_id}`). Total warnings: **{total}**.\n**Reason:** {reason}"))

    @commands.hybrid_command(name="warnings", aliases=["warns"], description="View warnings for a member.")
    @is_mod()
    async def warnings(self, ctx: commands.Context, member: discord.Member) -> None:
        rows = await self.bot.db.fetchall(
            "SELECT * FROM warnings WHERE guild_id = ? AND user_id = ? ORDER BY id DESC",
            (ctx.guild.id, member.id),
        )
        if not rows:
            await ctx.send(embed=info_embed("No Warnings", f"{member.mention} has a clean record."))
            return
        lines = [
            f"`#{r['id']}` • <t:{r['created_at']}:R> by <@{r['moderator_id']}>\n> {r['reason']}"
            for r in rows[:15]
        ]
        await ctx.send(embed=make_embed(f"⚠️ Warnings for {member.display_name} ({len(rows)})", "\n".join(lines), color=COLOR_INFO))

    @commands.hybrid_command(name="delwarn", description="Delete a specific warning by ID.")
    @is_mod()
    async def delwarn(self, ctx: commands.Context, warn_id: int) -> None:
        row = await self.bot.db.fetchone("SELECT * FROM warnings WHERE id = ? AND guild_id = ?", (warn_id, ctx.guild.id))
        if not row:
            await ctx.send(embed=error_embed("Not Found", f"Warning `#{warn_id}` does not exist in this server."), ephemeral=True)
            return
        await self.bot.db.execute("DELETE FROM warnings WHERE id = ?", (warn_id,))
        await ctx.send(embed=success_embed("Warning Deleted", f"Removed warning `#{warn_id}` for <@{row['user_id']}>."))

    @commands.hybrid_command(name="clearwarns", description="Clear all warnings for a member.")
    @is_admin_or_owner()
    async def clearwarns(self, ctx: commands.Context, member: discord.Member) -> None:
        await self.bot.db.execute("DELETE FROM warnings WHERE guild_id = ? AND user_id = ?", (ctx.guild.id, member.id))
        await ctx.send(embed=success_embed("Warnings Cleared", f"Cleared all warnings for {member.mention}."))

    @commands.hybrid_command(name="modlogs", description="View moderation log history for a user.")
    @is_mod()
    async def modlogs(self, ctx: commands.Context, member: discord.User) -> None:
        rows = await self.bot.db.fetchall(
            "SELECT * FROM mod_logs WHERE guild_id = ? AND target_id = ? ORDER BY id DESC LIMIT 30",
            (ctx.guild.id, member.id),
        )
        if not rows:
            await ctx.send(embed=info_embed("No Mod Logs", f"No moderation actions recorded for **{member}**."))
            return
        pages: list[discord.Embed] = []
        chunk_size = 6
        for idx in range(0, len(rows), chunk_size):
            chunk = rows[idx : idx + chunk_size]
            lines = [
                f"`#{r['id']}` **{r['action'].upper()}** • <t:{r['created_at']}:R> by <@{r['moderator_id']}>\n> {r['reason']}"
                for r in chunk
            ]
            pages.append(make_embed(f"📜 Mod Logs: {member}", "\n".join(lines), color=COLOR_INFO))
        if len(pages) == 1:
            await ctx.send(embed=pages[0])
        else:
            await ctx.send(embed=pages[0], view=PaginatorView(pages, ctx.author.id))

    # ---- Channel & Role management ----

    @commands.hybrid_command(name="purge", aliases=["clear"], description="Bulk delete messages (optionally filtered by user).")
    @is_mod()
    @commands.bot_has_permissions(manage_messages=True)
    async def purge(
        self,
        ctx: commands.Context,
        amount: int,
        member: discord.Member | None = None,
        bots_only: bool = False,
    ) -> None:
        if amount < 1 or amount > 200:
            await ctx.send(embed=error_embed("Invalid Amount", "Choose a number between 1 and 200."), ephemeral=True)
            return
        if ctx.interaction:
            await ctx.interaction.response.defer(ephemeral=True)
        else:
            try:
                await ctx.message.delete()
            except discord.HTTPException:
                pass

        def check(msg: discord.Message) -> bool:
            if member and msg.author.id != member.id:
                return False
            if bots_only and not msg.author.bot:
                return False
            return True

        deleted = await ctx.channel.purge(limit=amount, check=check)
        embed = success_embed("Messages Purged", f"Deleted **{len(deleted)}** message(s).")
        if ctx.interaction:
            await ctx.interaction.followup.send(embed=embed, ephemeral=True)
        else:
            msg = await ctx.send(embed=embed)
            await asyncio.sleep(4)
            try:
                await msg.delete()
            except discord.HTTPException:
                pass

    @commands.hybrid_command(name="slowmode", description="Set channel slowmode in seconds (0 to disable).")
    @is_mod()
    @commands.bot_has_permissions(manage_channels=True)
    async def slowmode(self, ctx: commands.Context, seconds: int, channel: discord.TextChannel | None = None) -> None:
        target = channel or ctx.channel
        seconds = max(0, min(21600, seconds))
        await target.edit(slowmode_delay=seconds, reason=f"Slowmode set by {ctx.author}")
        status = "disabled" if seconds == 0 else f"set to **{seconds}s**"
        await ctx.send(embed=success_embed("Slowmode Updated", f"Slowmode in {target.mention} {status}."))

    @commands.hybrid_command(name="lock", description="Lock a channel so @everyone cannot send messages.")
    @is_mod()
    @commands.bot_has_permissions(manage_channels=True)
    async def lock(self, ctx: commands.Context, channel: discord.TextChannel | None = None, *, reason: str = "Channel locked") -> None:
        target = channel or ctx.channel
        overwrite = target.overwrites_for(ctx.guild.default_role)
        overwrite.send_messages = False
        await target.set_permissions(ctx.guild.default_role, overwrite=overwrite, reason=f"{ctx.author}: {reason}")
        await ctx.send(embed=warning_embed("Channel Locked", f"🔒 {target.mention} has been locked.\n**Reason:** {reason}"))

    @commands.hybrid_command(name="unlock", description="Unlock a channel for @everyone.")
    @is_mod()
    @commands.bot_has_permissions(manage_channels=True)
    async def unlock(self, ctx: commands.Context, channel: discord.TextChannel | None = None) -> None:
        target = channel or ctx.channel
        overwrite = target.overwrites_for(ctx.guild.default_role)
        overwrite.send_messages = None
        await target.set_permissions(ctx.guild.default_role, overwrite=overwrite, reason=f"Unlocked by {ctx.author}")
        await ctx.send(embed=success_embed("Channel Unlocked", f"🔓 {target.mention} is now unlocked."))

    @commands.hybrid_command(name="lockdown", description="Lock or unlock all text channels in the server.")
    @is_admin_or_owner()
    @commands.bot_has_permissions(manage_channels=True)
    async def lockdown(self, ctx: commands.Context, state: str = "on") -> None:
        enable = state.lower() in {"on", "true", "lock", "yes", "1"}
        if ctx.interaction:
            await ctx.interaction.response.defer()
        changed = 0
        for ch in ctx.guild.text_channels:
            try:
                ow = ch.overwrites_for(ctx.guild.default_role)
                ow.send_messages = False if enable else None
                await ch.set_permissions(ctx.guild.default_role, overwrite=ow, reason=f"Server lockdown ({state}) by {ctx.author}")
                changed += 1
            except discord.HTTPException:
                continue
        title = "Server Lockdown Activated" if enable else "Server Lockdown Lifted"
        await ctx.send(embed=warning_embed(title, f"Updated permissions on **{changed}** text channels."))

    @commands.hybrid_command(name="nuke", description="Clone and recreate the current channel (clears all history).")
    @is_admin_or_owner()
    @commands.bot_has_permissions(manage_channels=True)
    async def nuke(self, ctx: commands.Context) -> None:
        view = NukeConfirmView(ctx.author.id)
        msg = await ctx.send(
            embed=warning_embed("Confirm Channel Nuke", f"This will delete and recreate {ctx.channel.mention} with all permissions intact."),
            view=view,
        )
        await view.wait()
        if not view.confirmed:
            try:
                await msg.edit(view=None)
            except discord.HTTPException:
                pass
            return
        pos = ctx.channel.position
        cloned = await ctx.channel.clone(reason=f"Channel nuked by {ctx.author}")
        await cloned.edit(position=pos)
        await ctx.channel.delete(reason=f"Channel nuked by {ctx.author}")
        await cloned.send(embed=success_embed("Channel Nuked", f"💣 Recreated by {ctx.author.mention}."))

    @commands.hybrid_command(name="nick", description="Change or reset a member's nickname.")
    @is_mod()
    @commands.bot_has_permissions(manage_nicknames=True)
    async def nick(self, ctx: commands.Context, member: discord.Member, *, nickname: str | None = None) -> None:
        err = self._check_hierarchy(ctx, member)
        if err and member.id != ctx.author.id:
            await ctx.send(embed=error_embed("Cannot Edit Nickname", err), ephemeral=True)
            return
        await member.edit(nick=nickname, reason=f"Changed by {ctx.author}")
        await ctx.send(embed=success_embed("Nickname Updated", f"Updated nickname for {member.mention} to `{nickname or member.name}`."))

    @commands.hybrid_command(name="role", description="Add or remove a role from a member.")
    @is_admin_or_owner()
    @commands.bot_has_permissions(manage_roles=True)
    async def role(self, ctx: commands.Context, member: discord.Member, role: discord.Role) -> None:
        if role >= ctx.guild.me.top_role:
            await ctx.send(embed=error_embed("Hierarchy Error", "That role is above or equal to my highest role."), ephemeral=True)
            return
        if role in member.roles:
            await member.remove_roles(role, reason=f"Role toggle by {ctx.author}")
            await ctx.send(embed=success_embed("Role Removed", f"Removed {role.mention} from {member.mention}."))
        else:
            await member.add_roles(role, reason=f"Role toggle by {ctx.author}")
            await ctx.send(embed=success_embed("Role Added", f"Added {role.mention} to {member.mention}."))

    @commands.hybrid_command(name="massrole", description="Give or remove a role for all humans or bots.")
    @is_admin_or_owner()
    @commands.bot_has_permissions(manage_roles=True)
    @app_commands.choices(
        action=[app_commands.Choice(name="add", value="add"), app_commands.Choice(name="remove", value="remove")],
        target=[
            app_commands.Choice(name="humans", value="humans"),
            app_commands.Choice(name="bots", value="bots"),
            app_commands.Choice(name="all", value="all"),
        ],
    )
    async def massrole(self, ctx: commands.Context, action: str, target: str, role: discord.Role) -> None:
        if role >= ctx.guild.me.top_role:
            await ctx.send(embed=error_embed("Hierarchy Error", "That role is above or equal to my highest role."), ephemeral=True)
            return
        if ctx.interaction:
            await ctx.interaction.response.defer()
        add_mode = action.lower() == "add"
        t_mode = target.lower()
        updated = 0
        for m in ctx.guild.members:
            if t_mode == "humans" and m.bot:
                continue
            if t_mode == "bots" and not m.bot:
                continue
            has_role = role in m.roles
            if add_mode and not has_role:
                try:
                    await m.add_roles(role, reason=f"Massrole by {ctx.author}")
                    updated += 1
                except discord.HTTPException:
                    pass
            elif not add_mode and has_role:
                try:
                    await m.remove_roles(role, reason=f"Massrole by {ctx.author}")
                    updated += 1
                except discord.HTTPException:
                    pass
        await ctx.send(embed=success_embed("Mass Role Complete", f"Updated {role.mention} on **{updated}** member(s)."))

    # ---- Announcements & Configuration ----

    @commands.hybrid_command(name="announce", description="Send an embedded announcement to a channel.")
    @is_admin_or_owner()
    async def announce(
        self,
        ctx: commands.Context,
        channel: discord.TextChannel,
        title: str,
        *,
        message: str,
    ) -> None:
        embed = make_embed(title, message, color=COLOR_PRIMARY, footer=f"Announced by {ctx.author}")
        await channel.send(embed=embed)
        await ctx.send(embed=success_embed("Announcement Sent", f"Posted in {channel.mention}."), ephemeral=True)

    @commands.hybrid_command(name="say", description="Make the bot send a plain message in the current channel.")
    @is_admin_or_owner()
    async def say(self, ctx: commands.Context, *, text: str) -> None:
        if ctx.interaction:
            await ctx.interaction.response.send_message("Sent!", ephemeral=True)
            await ctx.channel.send(text)
        else:
            try:
                await ctx.message.delete()
            except discord.HTTPException:
                pass
            await ctx.channel.send(text)

    @commands.hybrid_command(name="setprefix", description="Change the bot's prefix for this server.")
    @is_admin_or_owner()
    async def setprefix(self, ctx: commands.Context, new_prefix: str) -> None:
        cleaned = new_prefix.strip()
        if not cleaned or len(cleaned) > 5:
            await ctx.send(embed=error_embed("Invalid Prefix", "Prefix must be 1–5 characters long."), ephemeral=True)
            return
        await self.bot.db.set_prefix(ctx.guild.id, cleaned)
        await ctx.send(embed=success_embed("Prefix Updated", f"Server prefix is now `{cleaned}` (slash commands `/` always work too)."))

    @commands.hybrid_command(name="setmodlog", description="Set or disable the moderation log channel.")
    @is_admin_or_owner()
    async def setmodlog(self, ctx: commands.Context, channel: discord.TextChannel | None = None) -> None:
        await self.bot.db.ensure_guild(ctx.guild.id)
        await self.bot.db.execute(
            "UPDATE guild_settings SET mod_log_channel_id = ?, updated_at = ? WHERE guild_id = ?",
            (channel.id if channel else None, int(time.time()), ctx.guild.id),
        )
        msg = f"Moderation logs set to {channel.mention}." if channel else "Moderation logs disabled."
        await ctx.send(embed=success_embed("Mod Log Updated", msg))

    @commands.hybrid_command(name="setwelcome", description="Configure welcome channel and message ({mention}, {user}, {server}, {count}).")
    @is_admin_or_owner()
    async def setwelcome(
        self,
        ctx: commands.Context,
        channel: discord.TextChannel | None = None,
        *,
        message: str | None = None,
    ) -> None:
        await self.bot.db.ensure_guild(ctx.guild.id)
        await self.bot.db.execute(
            "UPDATE guild_settings SET welcome_channel_id = ?, welcome_message = ?, updated_at = ? WHERE guild_id = ?",
            (channel.id if channel else None, message, int(time.time()), ctx.guild.id),
        )
        msg = f"Welcome messages enabled in {channel.mention}." if channel else "Welcome messages disabled."
        await ctx.send(embed=success_embed("Welcome Configured", msg))

    @commands.hybrid_command(name="setautorole", description="Set a role automatically given to new members.")
    @is_admin_or_owner()
    async def setautorole(self, ctx: commands.Context, role: discord.Role | None = None) -> None:
        await self.bot.db.ensure_guild(ctx.guild.id)
        await self.bot.db.execute(
            "UPDATE guild_settings SET autorole_id = ?, updated_at = ? WHERE guild_id = ?",
            (role.id if role else None, int(time.time()), ctx.guild.id),
        )
        msg = f"New members will automatically receive {role.mention}." if role else "Auto-role disabled."
        await ctx.send(embed=success_embed("Auto-Role Updated", msg))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AdminCog(bot))
