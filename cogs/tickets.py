"""Multi-panel ticket system with persistent buttons/select menus, HTML transcripts, and full ticket management."""

from __future__ import annotations

import html
import io
import time
from datetime import datetime, timezone
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands

from utils.checks import is_admin_or_owner
from utils.embeds import (
    COLOR_INFO,
    COLOR_PRIMARY,
    error_embed,
    info_embed,
    make_embed,
    success_embed,
    warning_embed,
)

PRIORITY_BADGES = {
    "low": ("🟢", "Low"),
    "medium": ("🟡", "Medium"),
    "high": ("🟠", "High"),
    "urgent": ("🔴", "Urgent"),
}

BUTTON_STYLES = {
    "primary": discord.ButtonStyle.primary,
    "secondary": discord.ButtonStyle.secondary,
    "success": discord.ButtonStyle.success,
    "danger": discord.ButtonStyle.danger,
}


class TicketReasonModal(discord.ui.Modal, title="Open Support Ticket"):
    reason = discord.ui.TextInput(
        label="Describe your issue or request",
        style=discord.TextStyle.paragraph,
        placeholder="Provide details so our staff can assist you faster...",
        required=True,
        max_length=800,
    )

    def __init__(self, cog: "TicketCog", option_id: int) -> None:
        super().__init__()
        self.cog = cog
        self.option_id = option_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog.open_ticket_from_option(interaction, self.option_id, self.reason.value.strip())


class TicketCloseConfirmView(discord.ui.View):
    def __init__(self, cog: "TicketCog", ticket_id: int, requester_id: int) -> None:
        super().__init__(timeout=300.0)
        self.cog = cog
        self.ticket_id = ticket_id
        self.requester_id = requester_id

    @discord.ui.button(label="Confirm & Close", style=discord.ButtonStyle.danger, emoji="🔒")
    async def confirm_close(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.defer()
        for item in self.children:
            item.disabled = True  # type: ignore[attr-defined]
        if interaction.message:
            try:
                await interaction.message.edit(view=self)
            except discord.HTTPException:
                pass
        if isinstance(interaction.channel, discord.TextChannel):
            await self.cog.close_ticket_channel(interaction.channel, interaction.user, reason="Closed via close request")

    @discord.ui.button(label="Keep Open", style=discord.ButtonStyle.secondary)
    async def keep_open(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.edit_message(
            embed=info_embed("Ticket Kept Open", f"Close request declined by {interaction.user.mention}."),
            view=None,
        )


class TicketActionView(discord.ui.View):
    """Persistent action buttons posted inside every ticket channel."""

    def __init__(self, bot: commands.Bot) -> None:
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(label="Claim", style=discord.ButtonStyle.primary, emoji="🙋", custom_id="z7nexus:tkt:claim")
    async def claim_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        cog: TicketCog | None = self.bot.get_cog("Tickets")  # type: ignore[assignment]
        if cog and isinstance(interaction.channel, discord.TextChannel):
            await cog.claim_interaction(interaction)

    @discord.ui.button(label="Transcript", style=discord.ButtonStyle.secondary, emoji="📄", custom_id="z7nexus:tkt:transcript")
    async def transcript_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        cog: TicketCog | None = self.bot.get_cog("Tickets")  # type: ignore[assignment]
        if cog and isinstance(interaction.channel, discord.TextChannel):
            await interaction.response.defer(ephemeral=True)
            file_html, _ = await cog.build_transcript(interaction.channel)
            await interaction.followup.send("Here is the ticket transcript:", file=file_html, ephemeral=True)

    @discord.ui.button(label="Close", style=discord.ButtonStyle.danger, emoji="🔒", custom_id="z7nexus:tkt:close")
    async def close_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        cog: TicketCog | None = self.bot.get_cog("Tickets")  # type: ignore[assignment]
        if cog and isinstance(interaction.channel, discord.TextChannel):
            await interaction.response.defer()
            await cog.close_ticket_channel(interaction.channel, interaction.user, reason="Closed via ticket button")


def build_panel_view(panel: dict[str, Any], options: list[dict[str, Any]]) -> discord.ui.View:
    """Build a multi-option button or dropdown panel view with deterministic custom_ids."""
    view = discord.ui.View(timeout=None)
    if not options:
        return view

    if panel.get("mode") == "select":
        select_options = []
        for opt in options[:25]:
            select_options.append(
                discord.SelectOption(
                    label=str(opt["label"])[:100],
                    value=str(opt["id"]),
                    description=(opt.get("description") or "Open a ticket in this category")[:100],
                    emoji=opt.get("emoji") or None,
                )
            )
        select = discord.ui.Select(
            custom_id=f"z7nexus:tkt:select:{panel['id']}",
            placeholder="Select a ticket category...",
            min_values=1,
            max_values=1,
            options=select_options,
        )
        view.add_item(select)
    else:
        for opt in options[:25]:
            style = BUTTON_STYLES.get(str(opt.get("button_style", "primary")).lower(), discord.ButtonStyle.primary)
            btn = discord.ui.Button(
                label=str(opt["label"])[:80],
                style=style,
                emoji=opt.get("emoji") or None,
                custom_id=f"z7nexus:tkt:open:{opt['id']}",
            )
            view.add_item(btn)
    return view


class TicketCog(commands.Cog, name="Tickets"):
    """Multi-panel ticket system and complete ticket management."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def cog_load(self) -> None:
        self.bot.add_view(TicketActionView(self.bot))

    async def _is_ticket_staff(self, member: discord.Member, ticket: dict[str, Any]) -> bool:
        if member.guild_permissions.administrator or member.guild_permissions.manage_channels:
            return True
        if member.id in getattr(self.bot.config, "owner_ids", ()):
            return True
        if ticket.get("option_id"):
            opt = await self.bot.db.fetchone("SELECT support_role_id FROM ticket_panel_options WHERE id = ?", (ticket["option_id"],))
            if opt and opt.get("support_role_id") and any(r.id == int(opt["support_role_id"]) for r in member.roles):
                return True
        return False

    async def _get_ticket(self, channel_id: int) -> dict[str, Any] | None:
        return await self.bot.db.fetchone("SELECT * FROM tickets WHERE channel_id = ?", (channel_id,))

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component or not interaction.data:
            return
        custom_id = str(interaction.data.get("custom_id", ""))
        if custom_id.startswith("z7nexus:tkt:open:"):
            opt_id = int(custom_id.rsplit(":", 1)[-1])
            await self._trigger_option_open(interaction, opt_id)
        elif custom_id.startswith("z7nexus:tkt:select:"):
            values = interaction.data.get("values") or []
            if values and str(values[0]).isdigit():
                await self._trigger_option_open(interaction, int(values[0]))

    async def _trigger_option_open(self, interaction: discord.Interaction, option_id: int) -> None:
        if interaction.guild is None:
            return
        opt = await self.bot.db.fetchone("SELECT * FROM ticket_panel_options WHERE id = ?", (option_id,))
        if not opt:
            await interaction.response.send_message(embed=error_embed("Unavailable", "This ticket option no longer exists."), ephemeral=True)
            return
        bl = await self.bot.db.fetchone(
            "SELECT * FROM ticket_blacklist WHERE guild_id = ? AND user_id = ?",
            (interaction.guild.id, interaction.user.id),
        )
        if bl:
            await interaction.response.send_message(
                embed=error_embed("Blacklisted", f"You are blacklisted from creating tickets.\nReason: {bl.get('reason') or 'N/A'}"),
                ephemeral=True,
            )
            return
        if opt.get("ask_reason"):
            await interaction.response.send_modal(TicketReasonModal(self, option_id))
        else:
            await self.open_ticket_from_option(interaction, option_id, reason="No reason provided")

    async def open_ticket_from_option(self, interaction: discord.Interaction, option_id: int, reason: str) -> None:
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        if guild is None:
            return
        opt = await self.bot.db.fetchone("SELECT * FROM ticket_panel_options WHERE id = ?", (option_id,))
        if not opt:
            await interaction.followup.send(embed=error_embed("Error", "Ticket option not found."), ephemeral=True)
            return

        max_open = int(opt.get("max_open_per_user") or 2)
        open_cnt_row = await self.bot.db.fetchone(
            "SELECT COUNT(*) AS cnt FROM tickets WHERE guild_id = ? AND owner_id = ? AND option_id = ? AND status = 'open'",
            (guild.id, interaction.user.id, option_id),
        )
        if open_cnt_row and int(open_cnt_row["cnt"]) >= max_open:
            await interaction.followup.send(
                embed=warning_embed("Ticket Limit Reached", f"You already have `{open_cnt_row['cnt']}/{max_open}` open ticket(s) in **{opt['label']}**."),
                ephemeral=True,
            )
            return

        t_num = await self.bot.db.next_ticket_number(guild.id)
        safe_user = "".join(ch for ch in interaction.user.name.lower() if ch.isalnum() or ch == "-")[:16] or "user"
        fmt = str(opt.get("naming_format") or "ticket-{num}-{user}")
        channel_name = (
            fmt.replace("{num}", f"{t_num:04d}")
            .replace("{user}", safe_user)
            .replace("{category}", str(opt["label"]).lower().replace(" ", "-"))
        )[:95]

        overwrites: dict[discord.abc.Snowflake, discord.PermissionOverwrite] = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True, embed_links=True, read_message_history=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True, manage_messages=True, read_message_history=True),
        }
        support_role = guild.get_role(int(opt["support_role_id"])) if opt.get("support_role_id") else None
        if support_role:
            overwrites[support_role] = discord.PermissionOverwrite(
                view_channel=True, send_messages=True, attach_files=True, embed_links=True, read_message_history=True
            )

        category = guild.get_channel(int(opt["category_id"])) if opt.get("category_id") else None
        if not isinstance(category, discord.CategoryChannel):
            category = None

        channel = await guild.create_text_channel(
            name=channel_name,
            category=category,
            overwrites=overwrites,
            topic=f"Ticket #{t_num:04d} | Owner: {interaction.user.id} | Category: {opt['label']}",
            reason=f"Ticket #{t_num:04d} opened by {interaction.user}",
        )

        await self.bot.db.execute(
            """
            INSERT INTO tickets (guild_id, ticket_number, channel_id, panel_id, option_id, owner_id, reason, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (guild.id, t_num, channel.id, opt["panel_id"], option_id, interaction.user.id, reason, int(time.time())),
        )

        welcome = opt.get("welcome_message") or "Thank you for contacting support! Please wait for a staff member to assist you."
        embed = make_embed(
            f"🎫 Ticket #{t_num:04d} — {opt['label']}",
            f"{welcome}\n\n**Opened by:** {interaction.user.mention}\n**Priority:** 🟡 Medium\n**Reason:** {reason}",
            color=COLOR_PRIMARY,
            footer="Use the buttons below or ticket commands to manage this ticket.",
        )
        ping_text = f"{interaction.user.mention}" + (f" {support_role.mention}" if support_role else "")
        await channel.send(content=ping_text, embed=embed, view=TicketActionView(self.bot))
        await interaction.followup.send(embed=success_embed("Ticket Created", f"Your ticket is ready: {channel.mention}"), ephemeral=True)

    async def claim_interaction(self, interaction: discord.Interaction) -> None:
        assert isinstance(interaction.channel, discord.TextChannel) and isinstance(interaction.user, discord.Member)
        ticket = await self._get_ticket(interaction.channel.id)
        if not ticket:
            await interaction.response.send_message("This channel is not a ticket.", ephemeral=True)
            return
        if not await self._is_ticket_staff(interaction.user, ticket):
            await interaction.response.send_message("Only ticket staff can claim tickets.", ephemeral=True)
            return
        if ticket.get("claimed_by"):
            await interaction.response.send_message(f"Already claimed by <@{ticket['claimed_by']}>.", ephemeral=True)
            return
        await self.bot.db.execute("UPDATE tickets SET claimed_by = ? WHERE id = ?", (interaction.user.id, ticket["id"]))
        await interaction.response.send_message(embed=success_embed("Ticket Claimed", f"🙋 {interaction.user.mention} is now handling this ticket."))

    async def build_transcript(self, channel: discord.TextChannel) -> tuple[discord.File, str]:
        messages: list[discord.Message] = [m async for m in channel.history(limit=500, oldest_first=True)]
        rows_html = []
        txt_lines = [f"Transcript for #{channel.name} ({channel.id})", "=" * 60]
        for msg in messages:
            ts = msg.created_at.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
            content = msg.content or ""
            att_urls = " ".join(a.url for a in msg.attachments)
            full_line = f"{content} {att_urls}".strip() or "[Embed / System Message]"
            txt_lines.append(f"[{ts}] {msg.author}: {full_line}")
            rows_html.append(
                f"<div class='msg'><span class='ts'>{html.escape(ts)}</span> "
                f"<strong class='author'>{html.escape(str(msg.author))}</strong>: "
                f"<span class='body'>{html.escape(full_line)}</span></div>"
            )
        doc = (
            "<!doctype html><html><head><meta charset='utf-8'>"
            f"<title>Transcript #{html.escape(channel.name)}</title>"
            "<style>body{font-family:system-ui,sans-serif;background:#1e1f22;color:#dbdee1;padding:24px;}"
            ".msg{padding:6px 0;border-bottom:1px solid #2b2d31;}.ts{color:#949ba4;font-size:12px;margin-right:8px;}"
            ".author{color:#00a8fc;}</style></head><body>"
            f"<h2>Transcript: #{html.escape(channel.name)}</h2>"
            + "\n".join(rows_html)
            + "</body></html>"
        )
        file_obj = discord.File(io.BytesIO(doc.encode("utf-8")), filename=f"transcript-{channel.name}.html")
        return file_obj, "\n".join(txt_lines)

    async def close_ticket_channel(self, channel: discord.TextChannel, actor: discord.abc.User, *, reason: str = "Closed") -> bool:
        ticket = await self._get_ticket(channel.id)
        if not ticket:
            return False
        now = int(time.time())
        await self.bot.db.execute(
            "UPDATE tickets SET status = 'closed', closed_at = ?, closed_by = ? WHERE id = ?",
            (now, actor.id, ticket["id"]),
        )
        cfg = await self.bot.db.fetchone("SELECT * FROM ticket_guild_config WHERE guild_id = ?", (channel.guild.id,))
        transcript_file, _ = await self.build_transcript(channel)
        claimed_txt = f"<@{ticket['claimed_by']}>" if ticket.get("claimed_by") else "Unclaimed"
        log_embed = make_embed(
            f"🔒 Ticket #{int(ticket['ticket_number']):04d} Closed",
            f"**Owner:** <@{ticket['owner_id']}>\n**Closed by:** {actor.mention}\n**Claimed by:** {claimed_txt}\n**Reason:** {reason}",
            color=COLOR_INFO,
        )
        if cfg and (cfg.get("transcript_channel_id") or cfg.get("log_channel_id")):
            target_id = int(cfg.get("transcript_channel_id") or cfg.get("log_channel_id"))
            log_ch = channel.guild.get_channel(target_id)
            if isinstance(log_ch, discord.TextChannel):
                try:
                    await log_ch.send(embed=log_embed, file=transcript_file)
                except discord.HTTPException:
                    pass
        if not cfg or cfg.get("dm_transcript", 1):
            owner = channel.guild.get_member(int(ticket["owner_id"]))
            if owner:
                try:
                    dm_file, _ = await self.build_transcript(channel)
                    await owner.send(embed=log_embed, file=dm_file)
                except discord.HTTPException:
                    pass

        await channel.send(embed=warning_embed("Ticket Closing", "Archiving transcript and deleting this channel in 5 seconds..."))
        import asyncio
        await asyncio.sleep(5)
        try:
            await channel.delete(reason=f"Ticket closed by {actor}: {reason}")
        except discord.HTTPException:
            pass
        return True

    # ---- Hybrid Group: /ticket & short aliases ----

    @commands.hybrid_group(name="ticket", description="Multi-panel ticket setup and ticket management.")
    async def ticket(self, ctx: commands.Context) -> None:
        if ctx.invoked_subcommand is None:
            await ctx.send(
                embed=info_embed(
                    "Ticket System",
                    "**Setup:** `panel_create`, `panel_add_option`, `panel_remove_option`, `panel_send`, `panel_list`, `panel_delete`, `config`\n"
                    "**Management:** `tclaim`, `tunclaim`, `tclose`, `tcloserequest`, `treopen`, `tdelete`, `tadd`, `tremove`, `trename`, `tmove`, `tpriority`, `ttransfer`, `ttranscript`, `talert`, `tlist`, `tstats`, `tblacklist`",
                )
            )

    @ticket.command(name="config", description="Configure ticket logs, transcripts, claim lock, and DM transcripts.")
    @is_admin_or_owner()
    async def ticket_config(
        self,
        ctx: commands.Context,
        log_channel: discord.TextChannel | None = None,
        transcript_channel: discord.TextChannel | None = None,
        dm_transcript: bool = True,
        claim_lock: bool = True,
    ) -> None:
        await self.bot.db.execute(
            """
            INSERT INTO ticket_guild_config (guild_id, log_channel_id, transcript_channel_id, dm_transcript, claim_lock)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(guild_id) DO UPDATE SET
                log_channel_id = COALESCE(excluded.log_channel_id, log_channel_id),
                transcript_channel_id = COALESCE(excluded.transcript_channel_id, transcript_channel_id),
                dm_transcript = excluded.dm_transcript,
                claim_lock = excluded.claim_lock
            """,
            (
                ctx.guild.id,
                log_channel.id if log_channel else None,
                transcript_channel.id if transcript_channel else None,
                int(dm_transcript),
                int(claim_lock),
            ),
        )
        await ctx.send(embed=success_embed("Ticket Config Saved", "Server ticket configuration updated."))

    @ticket.command(name="panel_create", description="Create a new ticket panel (supports multiple panels per server).")
    @is_admin_or_owner()
    @app_commands.choices(mode=[app_commands.Choice(name="buttons", value="buttons"), app_commands.Choice(name="select", value="select")])
    async def panel_create(
        self,
        ctx: commands.Context,
        name: str,
        title: str,
        description: str,
        mode: str = "buttons",
        channel: discord.TextChannel | None = None,
        banner_url: str | None = None,
    ) -> None:
        norm_name = name.strip().lower()
        target_ch = channel or ctx.channel
        try:
            pid = await self.bot.db.execute(
                """
                INSERT INTO ticket_panels (guild_id, name, channel_id, title, description, mode, banner_url, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (ctx.guild.id, norm_name, target_ch.id, title, description, mode, banner_url, int(time.time())),
            )
        except Exception:
            await ctx.send(embed=error_embed("Already Exists", f"A panel named `{norm_name}` already exists."), ephemeral=True)
            return
        await ctx.send(
            embed=success_embed(
                "Ticket Panel Created",
                f"Created panel **`{norm_name}`** (ID: `{pid}`, mode: `{mode}`).\nNow add categories with `/ticket panel_add_option` and post it with `/ticket panel_send`.",
            )
        )

    @ticket.command(name="panel_add_option", description="Add a ticket category button/option to a panel.")
    @is_admin_or_owner()
    @app_commands.choices(
        button_style=[
            app_commands.Choice(name="primary", value="primary"),
            app_commands.Choice(name="secondary", value="secondary"),
            app_commands.Choice(name="success", value="success"),
            app_commands.Choice(name="danger", value="danger"),
        ]
    )
    async def panel_add_option(
        self,
        ctx: commands.Context,
        panel_name: str,
        label: str,
        support_role: discord.Role | None = None,
        category: discord.CategoryChannel | None = None,
        emoji: str | None = None,
        description: str | None = None,
        naming_format: str = "ticket-{num}-{user}",
        ask_reason: bool = True,
        max_open: int = 2,
        button_style: str = "primary",
        welcome_message: str | None = None,
    ) -> None:
        panel = await self.bot.db.fetchone(
            "SELECT * FROM ticket_panels WHERE guild_id = ? AND name = ?",
            (ctx.guild.id, panel_name.strip().lower()),
        )
        if not panel:
            await ctx.send(embed=error_embed("Panel Not Found", f"No panel named `{panel_name}`."), ephemeral=True)
            return
        opt_id = await self.bot.db.execute(
            """
            INSERT INTO ticket_panel_options (
                panel_id, label, emoji, description, category_id, support_role_id,
                naming_format, welcome_message, max_open_per_user, ask_reason, button_style
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                panel["id"],
                label.strip(),
                emoji,
                description,
                category.id if category else None,
                support_role.id if support_role else None,
                naming_format,
                welcome_message,
                max(1, max_open),
                int(ask_reason),
                button_style,
            ),
        )
        await ctx.send(embed=success_embed("Option Added", f"Added **{label}** (Option ID: `{opt_id}`) to panel `{panel['name']}`."))

    @ticket.command(name="panel_remove_option", description="Remove an option from a panel by its option ID.")
    @is_admin_or_owner()
    async def panel_remove_option(self, ctx: commands.Context, option_id: int) -> None:
        row = await self.bot.db.fetchone(
            """
            SELECT o.id, p.guild_id FROM ticket_panel_options o
            JOIN ticket_panels p ON p.id = o.panel_id
            WHERE o.id = ? AND p.guild_id = ?
            """,
            (option_id, ctx.guild.id),
        )
        if not row:
            await ctx.send(embed=error_embed("Not Found", f"Option `{option_id}` not found in this server."), ephemeral=True)
            return
        await self.bot.db.execute("DELETE FROM ticket_panel_options WHERE id = ?", (option_id,))
        await ctx.send(embed=success_embed("Option Removed", f"Deleted option `{option_id}`."))

    @ticket.command(name="panel_send", description="Post or refresh a ticket panel in its channel.")
    @is_admin_or_owner()
    async def panel_send(self, ctx: commands.Context, panel_name: str, channel: discord.TextChannel | None = None) -> None:
        panel = await self.bot.db.fetchone(
            "SELECT * FROM ticket_panels WHERE guild_id = ? AND name = ?",
            (ctx.guild.id, panel_name.strip().lower()),
        )
        if not panel:
            await ctx.send(embed=error_embed("Panel Not Found", f"No panel named `{panel_name}`."), ephemeral=True)
            return
        options = await self.bot.db.fetchall("SELECT * FROM ticket_panel_options WHERE panel_id = ? ORDER BY id ASC", (panel["id"],))
        if not options:
            await ctx.send(embed=warning_embed("No Options Yet", "Add at least one option with `/ticket panel_add_option` first."), ephemeral=True)
            return
        target = channel or ctx.guild.get_channel(int(panel["channel_id"] or ctx.channel.id)) or ctx.channel
        embed = make_embed(panel["title"], panel["description"], color=discord.Color(int(panel["color"])))
        if panel.get("banner_url"):
            embed.set_image(url=panel["banner_url"])
        opt_lines = [f"{o.get('emoji') or '🎫'} **{o['label']}** — {o.get('description') or 'Open a ticket'}" for o in options]
        embed.add_field(name="Available Categories", value="\n".join(opt_lines), inline=False)
        msg = await target.send(embed=embed, view=build_panel_view(panel, options))
        await self.bot.db.execute(
            "UPDATE ticket_panels SET channel_id = ?, message_id = ? WHERE id = ?",
            (target.id, msg.id, panel["id"]),
        )
        await ctx.send(embed=success_embed("Panel Posted", f"Ticket panel `{panel['name']}` posted in {target.mention}."), ephemeral=True)

    @ticket.command(name="panel_list", description="List all ticket panels configured in this server.")
    @is_admin_or_owner()
    async def panel_list(self, ctx: commands.Context) -> None:
        panels = await self.bot.db.fetchall("SELECT * FROM ticket_panels WHERE guild_id = ? ORDER BY id ASC", (ctx.guild.id,))
        if not panels:
            await ctx.send(embed=info_embed("No Panels", "No ticket panels created yet."))
            return
        lines = []
        for p in panels:
            opts = await self.bot.db.fetchall("SELECT id, label FROM ticket_panel_options WHERE panel_id = ?", (p["id"],))
            opt_txt = ", ".join(f"`{o['id']}`:{o['label']}" for o in opts) or "No options"
            lines.append(f"**{p['name']}** (ID `{p['id']}`, `{p['mode']}`) in <#{p['channel_id']}>\n> Options: {opt_txt}")
        await ctx.send(embed=make_embed("🎫 Ticket Panels", "\n".join(lines), color=COLOR_PRIMARY))

    @ticket.command(name="panel_delete", description="Delete a ticket panel by name.")
    @is_admin_or_owner()
    async def panel_delete(self, ctx: commands.Context, panel_name: str) -> None:
        panel = await self.bot.db.fetchone(
            "SELECT * FROM ticket_panels WHERE guild_id = ? AND name = ?",
            (ctx.guild.id, panel_name.strip().lower()),
        )
        if not panel:
            await ctx.send(embed=error_embed("Not Found", f"No panel named `{panel_name}`."), ephemeral=True)
            return
        await self.bot.db.execute("DELETE FROM ticket_panels WHERE id = ?", (panel["id"],))
        await ctx.send(embed=success_embed("Panel Deleted", f"Deleted panel `{panel_name}`."))

    # ---- Ticket management subcommands (/ticket <action>) + prefix shortcuts (!tclaim, etc.) ----

    @ticket.command(name="claim", description="Claim the current ticket.")
    async def tclaim(self, ctx: commands.Context) -> None:
        ticket = await self._get_ticket(ctx.channel.id)
        if not ticket:
            await ctx.send(embed=error_embed("Not a Ticket", "Use this command inside a ticket channel."), ephemeral=True)
            return
        if not await self._is_ticket_staff(ctx.author, ticket):
            await ctx.send(embed=error_embed("Permission Denied", "Only ticket staff can claim tickets."), ephemeral=True)
            return
        if ticket.get("claimed_by"):
            await ctx.send(embed=warning_embed("Already Claimed", f"Claimed by <@{ticket['claimed_by']}>."), ephemeral=True)
            return
        await self.bot.db.execute("UPDATE tickets SET claimed_by = ? WHERE id = ?", (ctx.author.id, ticket["id"]))
        await ctx.send(embed=success_embed("Ticket Claimed", f"🙋 {ctx.author.mention} claimed this ticket."))

    @commands.command(name="tclaim")
    async def tclaim_prefix(self, ctx: commands.Context) -> None:
        await self.tclaim(ctx)

    @ticket.command(name="unclaim", description="Unclaim the current ticket.")
    async def tunclaim(self, ctx: commands.Context) -> None:
        ticket = await self._get_ticket(ctx.channel.id)
        if not ticket:
            await ctx.send(embed=error_embed("Not a Ticket", "Use this inside a ticket channel."), ephemeral=True)
            return
        if not await self._is_ticket_staff(ctx.author, ticket):
            await ctx.send(embed=error_embed("Permission Denied", "Only ticket staff can unclaim tickets."), ephemeral=True)
            return
        await self.bot.db.execute("UPDATE tickets SET claimed_by = NULL WHERE id = ?", (ticket["id"],))
        await ctx.send(embed=info_embed("Ticket Unclaimed", "This ticket is now open for any staff member to claim."))

    @commands.command(name="tunclaim")
    async def tunclaim_prefix(self, ctx: commands.Context) -> None:
        await self.tunclaim(ctx)

    @ticket.command(name="transfer", description="Transfer ticket claim to another staff member.")
    async def ttransfer(self, ctx: commands.Context, member: discord.Member) -> None:
        ticket = await self._get_ticket(ctx.channel.id)
        if not ticket or not await self._is_ticket_staff(ctx.author, ticket):
            await ctx.send(embed=error_embed("Denied", "Must be inside a ticket and have ticket staff permissions."), ephemeral=True)
            return
        await self.bot.db.execute("UPDATE tickets SET claimed_by = ? WHERE id = ?", (member.id, ticket["id"]))
        await ctx.channel.set_permissions(member, view_channel=True, send_messages=True, read_message_history=True)
        await ctx.send(embed=success_embed("Ticket Transferred", f"Transferred ticket ownership/claim to {member.mention}."))

    @commands.command(name="ttransfer")
    async def ttransfer_prefix(self, ctx: commands.Context, member: discord.Member) -> None:
        await self.ttransfer(ctx, member)

    @ticket.command(name="close", description="Close the current ticket and save its transcript.")
    async def tclose(self, ctx: commands.Context, *, reason: str = "Resolved") -> None:
        ticket = await self._get_ticket(ctx.channel.id)
        if not ticket:
            await ctx.send(embed=error_embed("Not a Ticket", "Run this inside a ticket channel."), ephemeral=True)
            return
        if ctx.author.id != int(ticket["owner_id"]) and not await self._is_ticket_staff(ctx.author, ticket):
            await ctx.send(embed=error_embed("Permission Denied", "Only the ticket owner or staff can close this ticket."), ephemeral=True)
            return
        if ctx.interaction:
            await ctx.interaction.response.defer()
        await self.close_ticket_channel(ctx.channel, ctx.author, reason=reason)

    @commands.command(name="tclose")
    async def tclose_prefix(self, ctx: commands.Context, *, reason: str = "Resolved") -> None:
        await self.tclose(ctx, reason=reason)

    @ticket.command(name="closerequest", description="Ask the ticket author to confirm closing this ticket.")
    async def tcloserequest(self, ctx: commands.Context, *, reason: str = "Issue resolved?") -> None:
        ticket = await self._get_ticket(ctx.channel.id)
        if not ticket:
            await ctx.send(embed=error_embed("Not a Ticket", "Run this inside a ticket channel."), ephemeral=True)
            return
        view = TicketCloseConfirmView(self, int(ticket["id"]), ctx.author.id)
        await ctx.send(
            content=f"<@{ticket['owner_id']}>",
            embed=warning_embed("Close Request", f"{ctx.author.mention} requested to close this ticket.\n**Note:** {reason}"),
            view=view,
        )

    @commands.command(name="tcloserequest")
    async def tcloserequest_prefix(self, ctx: commands.Context, *, reason: str = "Issue resolved?") -> None:
        await self.tcloserequest(ctx, reason=reason)

    @ticket.command(name="delete", description="Delete this ticket channel immediately.")
    async def tdelete(self, ctx: commands.Context) -> None:
        ticket = await self._get_ticket(ctx.channel.id)
        if not ticket or not await self._is_ticket_staff(ctx.author, ticket):
            await ctx.send(embed=error_embed("Denied", "Staff-only command inside a ticket channel."), ephemeral=True)
            return
        await self.bot.db.execute(
            "UPDATE tickets SET status = 'deleted', closed_at = ?, closed_by = ? WHERE id = ?",
            (int(time.time()), ctx.author.id, ticket["id"]),
        )
        await ctx.send(embed=warning_embed("Deleting Ticket", "Deleting channel immediately..."))
        await ctx.channel.delete(reason=f"Ticket deleted by {ctx.author}")

    @commands.command(name="tdelete")
    async def tdelete_prefix(self, ctx: commands.Context) -> None:
        await self.tdelete(ctx)

    @ticket.command(name="reopen", description="Reopen a closed ticket channel (if archived).")
    async def treopen(self, ctx: commands.Context) -> None:
        ticket = await self._get_ticket(ctx.channel.id)
        if not ticket or not await self._is_ticket_staff(ctx.author, ticket):
            await ctx.send(embed=error_embed("Denied", "Staff-only command inside a ticket channel."), ephemeral=True)
            return
        await self.bot.db.execute("UPDATE tickets SET status = 'open', closed_at = NULL, closed_by = NULL WHERE id = ?", (ticket["id"],))
        owner = ctx.guild.get_member(int(ticket["owner_id"]))
        if owner:
            await ctx.channel.set_permissions(owner, view_channel=True, send_messages=True, read_message_history=True)
        await ctx.send(embed=success_embed("Ticket Reopened", f"Reopened by {ctx.author.mention}."))

    @commands.command(name="treopen")
    async def treopen_prefix(self, ctx: commands.Context) -> None:
        await self.treopen(ctx)

    @ticket.command(name="add", description="Add a user or role to this ticket.")
    async def tadd(self, ctx: commands.Context, user: discord.Member | None = None, role: discord.Role | None = None) -> None:
        ticket = await self._get_ticket(ctx.channel.id)
        target = user or role
        if not ticket or target is None:
            await ctx.send(embed=error_embed("Invalid Usage", "Run inside a ticket and specify a `user` or `role`."), ephemeral=True)
            return
        if not await self._is_ticket_staff(ctx.author, ticket):
            await ctx.send(embed=error_embed("Permission Denied", "Only ticket staff can add members."), ephemeral=True)
            return
        await ctx.channel.set_permissions(target, view_channel=True, send_messages=True, read_message_history=True, attach_files=True)
        await ctx.send(embed=success_embed("Added to Ticket", f"Added {target.mention} to this ticket."))

    @commands.command(name="tadd")
    async def tadd_prefix(self, ctx: commands.Context, user: discord.Member | None = None, role: discord.Role | None = None) -> None:
        await self.tadd(ctx, user, role)

    @ticket.command(name="remove", description="Remove a user or role from this ticket.")
    async def tremove(self, ctx: commands.Context, user: discord.Member | None = None, role: discord.Role | None = None) -> None:
        ticket = await self._get_ticket(ctx.channel.id)
        target = user or role
        if not ticket or target is None:
            await ctx.send(embed=error_embed("Invalid Usage", "Run inside a ticket and specify a `user` or `role`."), ephemeral=True)
            return
        if not await self._is_ticket_staff(ctx.author, ticket):
            await ctx.send(embed=error_embed("Permission Denied", "Only ticket staff can remove members."), ephemeral=True)
            return
        await ctx.channel.set_permissions(target, overwrite=None)
        await ctx.send(embed=success_embed("Removed from Ticket", f"Removed {target.mention} from this ticket."))

    @commands.command(name="tremove")
    async def tremove_prefix(self, ctx: commands.Context, user: discord.Member | None = None, role: discord.Role | None = None) -> None:
        await self.tremove(ctx, user, role)

    @ticket.command(name="rename", description="Rename the current ticket channel.")
    async def trename(self, ctx: commands.Context, *, new_name: str) -> None:
        ticket = await self._get_ticket(ctx.channel.id)
        if not ticket or not await self._is_ticket_staff(ctx.author, ticket):
            await ctx.send(embed=error_embed("Denied", "Staff-only command inside a ticket channel."), ephemeral=True)
            return
        cleaned = "-".join(new_name.lower().split())[:95]
        await ctx.channel.edit(name=cleaned, reason=f"Ticket renamed by {ctx.author}")
        await ctx.send(embed=success_embed("Ticket Renamed", f"Channel renamed to `{cleaned}`."))

    @commands.command(name="trename")
    async def trename_prefix(self, ctx: commands.Context, *, new_name: str) -> None:
        await self.trename(ctx, new_name=new_name)

    @ticket.command(name="move", description="Move this ticket to another Discord category.")
    async def tmove(self, ctx: commands.Context, category: discord.CategoryChannel) -> None:
        ticket = await self._get_ticket(ctx.channel.id)
        if not ticket or not await self._is_ticket_staff(ctx.author, ticket):
            await ctx.send(embed=error_embed("Denied", "Staff-only command inside a ticket channel."), ephemeral=True)
            return
        await ctx.channel.edit(category=category, reason=f"Ticket moved by {ctx.author}")
        await ctx.send(embed=success_embed("Ticket Moved", f"Moved to category **{category.name}**."))

    @commands.command(name="tmove")
    async def tmove_prefix(self, ctx: commands.Context, category: discord.CategoryChannel) -> None:
        await self.tmove(ctx, category)

    @ticket.command(name="priority", description="Set ticket priority (low, medium, high, urgent).")
    @app_commands.choices(
        level=[
            app_commands.Choice(name="low", value="low"),
            app_commands.Choice(name="medium", value="medium"),
            app_commands.Choice(name="high", value="high"),
            app_commands.Choice(name="urgent", value="urgent"),
        ]
    )
    async def tpriority(self, ctx: commands.Context, level: str) -> None:
        ticket = await self._get_ticket(ctx.channel.id)
        lv = level.lower()
        if not ticket or lv not in PRIORITY_BADGES or not await self._is_ticket_staff(ctx.author, ticket):
            await ctx.send(embed=error_embed("Invalid Request", "Must be ticket staff inside a ticket (`low`/`medium`/`high`/`urgent`)."), ephemeral=True)
            return
        await self.bot.db.execute("UPDATE tickets SET priority = ? WHERE id = ?", (lv, ticket["id"]))
        emoji, label = PRIORITY_BADGES[lv]
        await ctx.send(embed=info_embed("Priority Updated", f"Ticket priority set to {emoji} **{label}**."))

    @commands.command(name="tpriority")
    async def tpriority_prefix(self, ctx: commands.Context, level: str) -> None:
        await self.tpriority(ctx, level)

    @ticket.command(name="transcript", description="Generate and download the HTML transcript of this ticket.")
    async def ttranscript(self, ctx: commands.Context) -> None:
        ticket = await self._get_ticket(ctx.channel.id)
        if not ticket:
            await ctx.send(embed=error_embed("Not a Ticket", "Run this inside a ticket channel."), ephemeral=True)
            return
        if ctx.interaction:
            await ctx.interaction.response.defer()
        file_html, _ = await self.build_transcript(ctx.channel)
        await ctx.send(embed=success_embed("Transcript Ready", f"Generated transcript for `#{ctx.channel.name}`."), file=file_html)

    @commands.command(name="ttranscript")
    async def ttranscript_prefix(self, ctx: commands.Context) -> None:
        await self.ttranscript(ctx)

    @ticket.command(name="alert", description="Send an inactivity alert ping to the ticket owner.")
    async def talert(self, ctx: commands.Context, *, message: str = "Please respond soon or this ticket may be closed.") -> None:
        ticket = await self._get_ticket(ctx.channel.id)
        if not ticket or not await self._is_ticket_staff(ctx.author, ticket):
            await ctx.send(embed=error_embed("Denied", "Staff-only command inside a ticket channel."), ephemeral=True)
            return
        await ctx.send(content=f"<@{ticket['owner_id']}>", embed=warning_embed("Ticket Inactivity Notice", message))

    @commands.command(name="talert")
    async def talert_prefix(self, ctx: commands.Context, *, message: str = "Please respond soon or this ticket may be closed.") -> None:
        await self.talert(ctx, message=message)

    @ticket.command(name="list", description="List all currently open tickets in the server.")
    @is_admin_or_owner()
    async def tlist(self, ctx: commands.Context) -> None:
        rows = await self.bot.db.fetchall(
            "SELECT * FROM tickets WHERE guild_id = ? AND status = 'open' ORDER BY id DESC LIMIT 25",
            (ctx.guild.id,),
        )
        if not rows:
            await ctx.send(embed=info_embed("No Open Tickets", "There are currently 0 open tickets."))
            return
        lines = []
        for r in rows:
            badge = PRIORITY_BADGES.get(r["priority"], ("🟡", "Medium"))[0]
            claim = f"Claimed by <@{r['claimed_by']}>" if r.get("claimed_by") else "Unclaimed"
            lines.append(f"{badge} <#{r['channel_id']}> • Owner: <@{r['owner_id']}> • {claim}")
        await ctx.send(embed=make_embed(f"🎫 Open Tickets ({len(rows)})", "\n".join(lines), color=COLOR_PRIMARY))

    @commands.command(name="tlist")
    @is_admin_or_owner()
    async def tlist_prefix(self, ctx: commands.Context) -> None:
        await self.tlist(ctx)

    @ticket.command(name="stats", description="Show server and staff ticket statistics.")
    async def tstats(self, ctx: commands.Context) -> None:
        totals = await self.bot.db.fetchone(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status = 'open' THEN 1 ELSE 0 END) AS open_cnt,
                SUM(CASE WHEN status = 'closed' THEN 1 ELSE 0 END) AS closed_cnt
            FROM tickets WHERE guild_id = ?
            """,
            (ctx.guild.id,),
        )
        top_staff = await self.bot.db.fetchall(
            """
            SELECT claimed_by, COUNT(*) AS cnt FROM tickets
            WHERE guild_id = ? AND claimed_by IS NOT NULL
            GROUP BY claimed_by ORDER BY cnt DESC LIMIT 10
            """,
            (ctx.guild.id,),
        )
        lb = "\n".join(f"• <@{r['claimed_by']}> — `{r['cnt']}` claimed" for r in top_staff) or "No claimed tickets yet."
        embed = make_embed("📊 Ticket Statistics", color=COLOR_INFO)
        embed.add_field(name="Total", value=str(totals["total"] if totals else 0), inline=True)
        embed.add_field(name="Open", value=str((totals or {}).get("open_cnt") or 0), inline=True)
        embed.add_field(name="Closed", value=str((totals or {}).get("closed_cnt") or 0), inline=True)
        embed.add_field(name="Top Staff", value=lb, inline=False)
        await ctx.send(embed=embed)

    @commands.command(name="tstats")
    async def tstats_prefix(self, ctx: commands.Context) -> None:
        await self.tstats(ctx)

    @ticket.command(name="blacklist", description="Blacklist or unblacklist a user from opening tickets.")
    @is_admin_or_owner()
    async def tblacklist(self, ctx: commands.Context, action: str, user: discord.Member, *, reason: str = "Ticket abuse") -> None:
        if action.lower() in {"add", "ban", "block"}:
            await self.bot.db.execute(
                "INSERT OR REPLACE INTO ticket_blacklist (guild_id, user_id, reason, added_by, created_at) VALUES (?, ?, ?, ?, ?)",
                (ctx.guild.id, user.id, reason, ctx.author.id, int(time.time())),
            )
            await ctx.send(embed=success_embed("Ticket Blacklisted", f"{user.mention} can no longer open tickets.\n**Reason:** {reason}"))
        else:
            await self.bot.db.execute("DELETE FROM ticket_blacklist WHERE guild_id = ? AND user_id = ?", (ctx.guild.id, user.id))
            await ctx.send(embed=success_embed("Ticket Unblacklisted", f"{user.mention} can open tickets again."))

    @commands.command(name="tblacklist")
    @is_admin_or_owner()
    async def tblacklist_prefix(self, ctx: commands.Context, action: str, user: discord.Member, *, reason: str = "Ticket abuse") -> None:
        await self.tblacklist(ctx, action, user, reason=reason)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(TicketCog(bot))
