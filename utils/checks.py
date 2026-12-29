"""Permissions for screenshot configuration and reviews."""

import discord
from discord.ext import commands


def is_admin_or_owner():
    async def predicate(ctx: commands.Context) -> bool:
        if not ctx.guild or not isinstance(ctx.author, discord.Member):
            return False
        return (
            ctx.author.id in ctx.bot.config.owner_ids
            or ctx.author.id == ctx.guild.owner_id
            or ctx.author.guild_permissions.administrator
            or ctx.author.guild_permissions.manage_guild
        )

    return commands.check(predicate)


def can_review(bot: commands.Bot, member: discord.Member | discord.User) -> bool:
    if not isinstance(member, discord.Member):
        return False
    permissions = member.guild_permissions
    return (
        member.id in bot.config.owner_ids
        or permissions.administrator
        or permissions.manage_guild
        or permissions.manage_messages
    )


def is_mod():
    async def predicate(ctx: commands.Context) -> bool:
        if not ctx.guild or not isinstance(ctx.author, discord.Member):
            return False
        permissions = ctx.author.guild_permissions
        return can_review(ctx.bot, ctx.author) or permissions.ban_members or permissions.kick_members or permissions.moderate_members

    return commands.check(predicate)
