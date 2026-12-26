"""Multipurpose utility, info, AFK, snipe, poll, reminder, and interactive help cog."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import discord
from discord.ext import commands, tasks

from utils.embeds import (
    COLOR_INFO,
    COLOR_PRIMARY,
    error_embed,
    format_duration,
    info_embed,
    make_embed,
    parse_duration,
    success_embed,
)

HELP_CATEGORIES: dict[str, tuple[str, str]] = {
    "Admin": (
        "🛡️ Admin & Moderation",
        "`ban`, `tempban`, `softban`, `unban`, `kick`, `timeout`, `untimeout`, "
        "`warn`, `warnings`, `delwarn`, `clearwarns`, `modlogs`, `purge`, `slowmode`, "
        "`lock`, `unlock`, `lockdown`, `nuke`, `nick`, `role`, `massrole`, "
        "`announce`, `say`, `setprefix`, `setmodlog`, `setwelcome`, `setautorole`",
    ),
    "Giveaways": (
        "🎉 Giveaways",
        "`gcreate`, `gstart`, `gdrop`, `gend`, `greroll`, `gcancel`, `gpause`, `gresume`, "
        "`gedit`, `glist`, `ginfo`, `gblacklist`, `/giveaway ...`",
    ),
    "Tickets": (
        "🎫 Multi-Panel Tickets",
        "**Setup:** `/ticket config`, `/ticket panel_create`, `/ticket panel_add_option`, "
        "`/ticket panel_remove_option`, `/ticket panel_send`, `/ticket panel_list`, `/ticket panel_delete`\n"
        "**Management:** `tclaim`, `tunclaim`, `ttransfer`, `tclose`, `tcloserequest`, `treopen`, "
        "`tdelete`, `tadd`, `tremove`, `trename`, `tmove`, `tpriority`, `ttranscript`, `talert`, `tlist`, `tstats`, `tblacklist`",
    ),
    "Music": (
        "🎵 Music & Filters",
        "`join`, `leave`, `play`, `search`, `pause`, `resume`, `skip`, `skipto`, `previous`, "
        "`stop`, `nowplaying`, `queue`, `remove`, `move`, `clearqueue`, `shuffle`, `loop`, "
        "`volume`, `seek`, `filter` (`bassboost`, `superbass`, `nightcore`, `vaporwave`, `8d`, `karaoke`, `treble`, `tremolo`, `vibrato`, `soft`, `lofi`, `earrape`, `clear`), "
        "`autoplay`, `247`, `lyrics`",
    ),
    "SS Verification": (
        "📸 SS Verification (4 Screenshots)",
        "`ss-setup`, `ss-panel`, `ss-verify`, `ss-status`, `ss-check`, `ss-reset`\n"
        "Auto-checks EXIF/XMP/PNG metadata, SHA-256 duplicates, perceptual hash theft, and ELA tampering; grants role after 4 verified screenshots.",
    ),
    "Utility": (
        "🧰 Utility & Info",
        "`help`, `ping`, `botinfo`, `serverinfo`, `userinfo`, `avatar`, `banner`, "
        "`roleinfo`, `membercount`, `poll`, `afk`, `snipe`, `remind`, `embed`",
    ),
}


class HelpSelectView(discord.ui.View):
    def __init__(self, author_id: int, prefix: str) -> None:
        super().__init__(timeout=120.0)
        self.author_id = author_id
        self.prefix = prefix
        opts = [
            discord.SelectOption(label=title, value=key, description=f"View {key} commands")
            for key, (title, _) in HELP_CATEGORIES.items()
        ]
        sel = discord.ui.Select(placeholder="Browse command categories...", options=opts)
        sel.callback = self._on_select  # type: ignore[method-assign]
        self.add_item(sel)

    async def _on_select(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("Run `help` yourself to use this menu.", ephemeral=True)
            return
        cat = interaction.data["values"][0]  # type: ignore[index]
        title, body = HELP_CATEGORIES[cat]
        embed = make_embed(
            title,
            body,
            color=COLOR_PRIMARY,
            footer=f"Prefix: {self.prefix} • All commands also work as /slash commands!",
        )
        await interaction.response.edit_message(embed=embed, view=self)


class UtilityCog(commands.Cog, name="Utility"):
    """Server info, user info, polls, AFK, snipe, reminders, and interactive help."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.start_time = time.monotonic()
        self.afk_users: dict[tuple[int, int], tuple[str, int]] = {}
        self.sniped_messages: dict[int, dict[str, Any]] = {}
        self._reminder_loop.start()

    async def cog_unload(self) -> None:
        self._reminder_loop.cancel()

    @tasks.loop(seconds=10)
    async def _reminder_loop(self) -> None:
        now = int(time.time())
        due = await self.bot.db.fetchall(
            "SELECT * FROM reminders WHERE completed = 0 AND due_at <= ?",
            (now,),
        )
        for r in due:
            await self.bot.db.execute("UPDATE reminders SET completed = 1 WHERE id = ?", (r["id"],))
            ch = self.bot.get_channel(int(r["channel_id"]))
            embed = info_embed("⏰ Reminder!", f"<@{r['user_id']}>, you asked to be reminded:\n> {r['message']}")
            if isinstance(ch, discord.TextChannel):
                try:
                    await ch.send(content=f"<@{r['user_id']}>", embed=embed)
                    continue
                except discord.HTTPException:
                    pass
            user = self.bot.get_user(int(r["user_id"]))
            if user:
                try:
                    await user.send(embed=embed)
                except discord.HTTPException:
                    pass

    @_reminder_loop.before_loop
    async def _before_reminders(self) -> None:
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message) -> None:
        if message.author.bot or not message.guild:
            return
        self.sniped_messages[message.channel.id] = {
            "author": str(message.author),
            "author_avatar": message.author.display_avatar.url,
            "content": message.content or "[Attachment / Embed]",
            "deleted_at": int(time.time()),
        }

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or not message.guild:
            return
        key = (message.guild.id, message.author.id)
        if key in self.afk_users:
            self.afk_users.pop(key, None)
            try:
                await message.reply(f"👋 Welcome back {message.author.mention}, removed your AFK status.", delete_after=6)
            except discord.HTTPException:
                pass
        for user in message.mentions:
            info = self.afk_users.get((message.guild.id, user.id))
            if info:
                reason, since = info
                try:
                    await message.reply(f"💤 **{user.display_name}** is AFK (<t:{since}:R>): {reason}", delete_after=10)
                except discord.HTTPException:
                    pass

    @commands.hybrid_command(name="help", description="Interactive command menu covering every module.")
    async def help_cmd(self, ctx: commands.Context, category: str | None = None) -> None:
        prefix = await self.bot.db.get_prefix(ctx.guild.id if ctx.guild else None, self.bot.config.default_prefix)
        if category:
            matched = next((k for k in HELP_CATEGORIES if k.lower() == category.strip().lower()), None)
            if matched:
                title, body = HELP_CATEGORIES[matched]
                await ctx.send(embed=make_embed(title, body, color=COLOR_PRIMARY, footer=f"Prefix: {prefix} • Slash: /"))
                return

        overview = "\n".join(f"**{title}** — {body[:90]}..." for title, body in HELP_CATEGORIES.values())
        embed = make_embed(
            "⚡ Z7 Nexus — Multipurpose Bot Help",
            f"Use the dropdown below to explore any category.\n**Server Prefix:** `{prefix}` (all commands also support `/` slash commands!)\n\n{overview}",
            color=COLOR_PRIMARY,
        )
        await ctx.send(embed=embed, view=HelpSelectView(ctx.author.id, prefix))

    @commands.hybrid_command(name="ping", description="Check bot WebSocket and API latency.")
    async def ping(self, ctx: commands.Context) -> None:
        ws_ms = round(self.bot.latency * 1000)
        t0 = time.monotonic()
        msg = await ctx.send(embed=info_embed("Pinging...", "Measuring response time..."))
        api_ms = round((time.monotonic() - t0) * 1000)
        await msg.edit(embed=success_embed("Pong! 🏓", f"**WebSocket:** `{ws_ms} ms`\n**API Roundtrip:** `{api_ms} ms`"))

    @commands.hybrid_command(name="botinfo", description="Show bot uptime, stats, and loaded modules.")
    async def botinfo(self, ctx: commands.Context) -> None:
        uptime = format_duration(int(time.monotonic() - self.start_time))
        embed = make_embed("🤖 Z7 Nexus Bot Info", color=COLOR_PRIMARY)
        embed.add_field(name="Servers", value=str(len(self.bot.guilds)), inline=True)
        embed.add_field(name="Users", value=str(sum(g.member_count or 0 for g in self.bot.guilds)), inline=True)
        embed.add_field(name="Uptime", value=uptime, inline=True)
        embed.add_field(name="Modules", value=", ".join(self.bot.cogs.keys()), inline=False)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="serverinfo", description="Display detailed information about this server.")
    async def serverinfo(self, ctx: commands.Context) -> None:
        g = ctx.guild
        embed = make_embed(f"🏰 {g.name}", color=COLOR_INFO, footer=f"Server ID: {g.id}")
        if g.icon:
            embed.set_thumbnail(url=g.icon.url)
        embed.add_field(name="Owner", value=f"<@{g.owner_id}>", inline=True)
        embed.add_field(name="Members", value=str(g.member_count or len(g.members)), inline=True)
        embed.add_field(name="Roles", value=str(len(g.roles)), inline=True)
        embed.add_field(name="Text / Voice", value=f"{len(g.text_channels)} / {len(g.voice_channels)}", inline=True)
        embed.add_field(name="Boosts", value=f"Level {g.premium_tier} ({g.premium_subscription_count})", inline=True)
        embed.add_field(name="Created", value=f"<t:{int(g.created_at.timestamp())}:R>", inline=True)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="userinfo", aliases=["whois"], description="View profile details for a member.")
    async def userinfo(self, ctx: commands.Context, member: discord.Member | None = None) -> None:
        m = member or ctx.author
        embed = make_embed(f"👤 {m}", color=m.color if m.color.value else COLOR_INFO, footer=f"User ID: {m.id}")
        embed.set_thumbnail(url=m.display_avatar.url)
        embed.add_field(name="Created", value=f"<t:{int(m.created_at.timestamp())}:R>", inline=True)
        if m.joined_at:
            embed.add_field(name="Joined", value=f"<t:{int(m.joined_at.timestamp())}:R>", inline=True)
        roles = [r.mention for r in m.roles if r != ctx.guild.default_role][:15]
        embed.add_field(name=f"Roles ({len(m.roles) - 1})", value=" ".join(roles) or "None", inline=False)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="avatar", aliases=["av"], description="Show a user's avatar in high resolution.")
    async def avatar(self, ctx: commands.Context, user: discord.User | None = None) -> None:
        target = user or ctx.author
        embed = make_embed(f"🖼️ Avatar — {target.display_name}", color=COLOR_PRIMARY)
        embed.set_image(url=target.display_avatar.with_size(1024).url)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="banner", description="Show a user's profile banner if they have one.")
    async def banner(self, ctx: commands.Context, user: discord.User | None = None) -> None:
        target = await self.bot.fetch_user((user or ctx.author).id)
        if not target.banner:
            await ctx.send(embed=info_embed("No Banner", f"**{target}** does not have a profile banner."))
            return
        embed = make_embed(f"🎨 Banner — {target.display_name}", color=COLOR_PRIMARY)
        embed.set_image(url=target.banner.with_size(1024).url)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="roleinfo", description="Show details about a server role.")
    async def roleinfo(self, ctx: commands.Context, role: discord.Role) -> None:
        embed = make_embed(f"🏷️ Role: {role.name}", color=role.color if role.color.value else COLOR_INFO, footer=f"ID: {role.id}")
        embed.add_field(name="Members", value=str(len(role.members)), inline=True)
        embed.add_field(name="Mentionable", value=str(role.mentionable), inline=True)
        embed.add_field(name="Hoisted", value=str(role.hoist), inline=True)
        embed.add_field(name="Hex Color", value=str(role.color), inline=True)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="membercount", aliases=["mc"], description="Show total, human, and bot member counts.")
    async def membercount(self, ctx: commands.Context) -> None:
        total = ctx.guild.member_count or len(ctx.guild.members)
        bots = sum(1 for m in ctx.guild.members if m.bot)
        humans = total - bots
        await ctx.send(embed=info_embed(f"👥 {ctx.guild.name} Members", f"**Total:** `{total}`\n**Humans:** `{humans}`\n**Bots:** `{bots}`"))

    @commands.hybrid_command(name="poll", description="Create a quick reaction poll (separate options with |).")
    async def poll(self, ctx: commands.Context, question: str, *, options: str = "Yes | No") -> None:
        choices = [o.strip() for o in options.split("|") if o.strip()][:9]
        if len(choices) < 2:
            choices = ["Yes", "No"]
        emojis = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣"]
        body = "\n".join(f"{emojis[i]} {c}" for i, c in enumerate(choices))
        msg = await ctx.send(embed=make_embed(f"📊 {question}", body, color=COLOR_PRIMARY, footer=f"Poll by {ctx.author}"))
        for i in range(len(choices)):
            try:
                await msg.add_reaction(emojis[i])
            except discord.HTTPException:
                pass

    @commands.hybrid_command(name="afk", description="Set your AFK status with an optional reason.")
    async def afk(self, ctx: commands.Context, *, reason: str = "AFK") -> None:
        self.afk_users[(ctx.guild.id, ctx.author.id)] = (reason[:150], int(time.time()))
        await ctx.send(embed=info_embed("AFK Enabled", f"💤 {ctx.author.mention} is now AFK: **{reason}**"))

    @commands.hybrid_command(name="snipe", description="Show the most recently deleted message in this channel.")
    async def snipe(self, ctx: commands.Context) -> None:
        data = self.sniped_messages.get(ctx.channel.id)
        if not data:
            await ctx.send(embed=info_embed("Nothing to Snipe", "No recently deleted messages recorded in this channel."))
            return
        embed = make_embed(f"🎯 Sniped: {data['author']}", data["content"], color=COLOR_INFO, footer=f"Deleted <t:{data['deleted_at']}:R>" if False else None)
        embed.add_field(name="Deleted", value=f"<t:{data['deleted_at']}:R>", inline=True)
        embed.set_thumbnail(url=data["author_avatar"])
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="remind", description="Set a reminder (e.g. 15m Check scrim slots).")
    async def remind(self, ctx: commands.Context, duration: str, *, message: str) -> None:
        secs = parse_duration(duration)
        if not secs:
            await ctx.send(embed=error_embed("Invalid Duration", "Use formats like `10m`, `2h`, `1d`."), ephemeral=True)
            return
        due_at = int(time.time()) + secs
        await self.bot.db.execute(
            "INSERT INTO reminders (user_id, channel_id, guild_id, message, due_at) VALUES (?, ?, ?, ?, ?)",
            (ctx.author.id, ctx.channel.id, ctx.guild.id if ctx.guild else None, message, due_at),
        )
        await ctx.send(embed=success_embed("Reminder Set", f"⏰ I'll remind you <t:{due_at}:R>: **{message}**"))

    @commands.hybrid_command(name="embed", description="Build and send a custom embed message.")
    @commands.has_permissions(manage_messages=True)
    async def embed_cmd(self, ctx: commands.Context, title: str, *, description: str) -> None:
        await ctx.send(embed=make_embed(title, description, color=COLOR_PRIMARY, footer=f"Sent by {ctx.author}"))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(UtilityCog(bot))
