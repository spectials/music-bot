"""Custom permission and role checks for hybrid commands."""

from __future__ import annotations

import discord
from discord.ext import commands


def is_admin_or_owner():
    """Allow guild administrators, manage_guild holders, or configured bot owners."""

    async def predicate(ctx: commands.Context) -> bool:
        if ctx.guild is None:
            return False
        if ctx.author.id in getattr(ctx.bot.config, "owner_ids", ()):
            return True
        if ctx.author.id == ctx.guild.owner_id:
            return True
        perms = ctx.author.guild_permissions
        return perms.administrator or perms.manage_guild

    return commands.check(predicate)


def is_mod():
    """Allow guild moderators (kick/ban/manage_messages/administrator)."""

    async def predicate(ctx: commands.Context) -> bool:
        if ctx.guild is None:
            return False
        if ctx.author.id in getattr(ctx.bot.config, "owner_ids", ()):
            return True
        perms = ctx.author.guild_permissions
        return any(
            (
                perms.administrator,
                perms.manage_guild,
                perms.ban_members,
                perms.kick_members,
                perms.moderate_members,
                perms.manage_messages,
            )
        )

    return commands.check(predicate)


async def is_dj_or_mod(ctx: commands.Context) -> bool:
    """Check if user can control music (alone in VC, DJ role, or manage_channels/admin)."""
    if ctx.guild is None or not isinstance(ctx.author, discord.Member):
        return False
    perms = ctx.author.guild_permissions
    if perms.administrator or perms.manage_channels or perms.manage_guild:
        return True
    if ctx.author.id in getattr(ctx.bot.config, "owner_ids", ()):
        return True

    settings = await ctx.bot.db.ensure_guild(ctx.guild.id)
    dj_role_id = settings.get("dj_role_id")
    if dj_role_id and any(r.id == dj_role_id for r in ctx.author.roles):
        return True

    vc = ctx.guild.voice_client
    if vc and vc.channel:
        non_bots = [m for m in vc.channel.members if not m.bot]
        if len(non_bots) <= 1 and ctx.author in non_bots:
            return True
    return False
