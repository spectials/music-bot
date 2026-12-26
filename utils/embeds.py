"""Embed helpers and interactive paginator."""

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


def parse_duration(raw: str) -> int | None:
    """Parse compact duration strings like '30s', '10m', '2h', '1d', '1h30m' into seconds."""
    text = raw.strip().lower()
    if not text:
        return None
    if text.isdigit():
        val = int(text)
        return val if val > 0 else None

    multipliers = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
    total = 0
    num_buf = ""
    for ch in text:
        if ch.isdigit():
            num_buf += ch
        elif ch in multipliers and num_buf:
            total += int(num_buf) * multipliers[ch]
            num_buf = ""
        else:
            return None
    if num_buf:
        return None
    return total if total > 0 else None


def format_duration(seconds: int) -> str:
    """Format seconds into compact human-readable duration."""
    seconds = max(0, int(seconds))
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if secs or not parts:
        parts.append(f"{secs}s")
    return " ".join(parts)


class PaginatorView(discord.ui.View):
    """Simple button paginator for multi-page embeds."""

    def __init__(self, pages: list[discord.Embed], author_id: int, timeout: float = 120.0) -> None:
        super().__init__(timeout=timeout)
        self.pages = pages
        self.author_id = author_id
        self.index = 0
        self._sync_buttons()

    def _sync_buttons(self) -> None:
        self.prev_btn.disabled = self.index <= 0
        self.next_btn.disabled = self.index >= len(self.pages) - 1
        self.page_btn.label = f"{self.index + 1}/{len(self.pages)}"

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                "Only the user who ran this command can flip pages.",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(label="◀", style=discord.ButtonStyle.secondary)
    async def prev_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.index = max(0, self.index - 1)
        self._sync_buttons()
        await interaction.response.edit_message(embed=self.pages[self.index], view=self)

    @discord.ui.button(label="1/1", style=discord.ButtonStyle.primary, disabled=True)
    async def page_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.defer()

    @discord.ui.button(label="▶", style=discord.ButtonStyle.secondary)
    async def next_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.index = min(len(self.pages) - 1, self.index + 1)
        self._sync_buttons()
        await interaction.response.edit_message(embed=self.pages[self.index], view=self)
