"""Screenshot verification embeds."""

from __future__ import annotations

import discord

COLOR_PRIMARY = discord.Color.from_rgb(88, 101, 242)
COLOR_SUCCESS = discord.Color.from_rgb(46, 204, 113)
COLOR_WARNING = discord.Color.from_rgb(241, 196, 15)
COLOR_ERROR = discord.Color.from_rgb(231, 76, 60)
COLOR_INFO = discord.Color.from_rgb(52, 152, 219)
COLOR_GOLD = discord.Color.from_rgb(245, 176, 65)


def make_embed(
    title: str | None = None,
    description: str | None = None,
    *,
    color: discord.Color = COLOR_PRIMARY,
    footer: str | None = None,
) -> discord.Embed:
    embed = discord.Embed(title=title, description=description, color=color)
    if footer:
        embed.set_footer(text=footer)
    return embed


def success_embed(title: str, description: str | None = None, *, footer: str | None = None) -> discord.Embed:
    return make_embed(f"✅ {title}", description, color=COLOR_SUCCESS, footer=footer)


def error_embed(title: str, description: str | None = None, *, footer: str | None = None) -> discord.Embed:
    return make_embed(f"❌ {title}", description, color=COLOR_ERROR, footer=footer)


def warning_embed(title: str, description: str | None = None, *, footer: str | None = None) -> discord.Embed:
    return make_embed(f"⚠️ {title}", description, color=COLOR_WARNING, footer=footer)


def info_embed(title: str, description: str | None = None, *, footer: str | None = None) -> discord.Embed:
    return make_embed(f"ℹ️ {title}", description, color=COLOR_INFO, footer=footer)
