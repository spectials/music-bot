"""Run the Z7 Nexus screenshot verification bot with python auralis.py."""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path

import discord
from discord.ext import commands
from dotenv import load_dotenv

from database import Database
from utils.embeds import error_embed

ROOT = Path(__file__).resolve().parent
log = logging.getLogger("z7")


@dataclass(frozen=True)
class BotConfig:
    database_path: Path
    prefix: str = "!"
    owner_ids: tuple[int, ...] = ()
    ss_default_required_count: int = 4
    ss_default_target_keyword: str = "z7esports.in"
    ss_ela_suspicious_threshold: float = 18.5
    ss_phash_max_distance: int = 6

    @classmethod
    def from_env(cls) -> BotConfig:
        return cls(
            database_path=Path(os.getenv("DATABASE_PATH") or "data/nexus.db"),
            prefix=os.getenv("PREFIX") or "!",
            owner_ids=tuple(map(int, re.findall(r"\d+", os.getenv("OWNER_IDS", "")))),
            ss_default_required_count=max(1, min(20, int(os.getenv("SS_DEFAULT_REQUIRED_COUNT", "4")))),
            ss_default_target_keyword=os.getenv("SS_DEFAULT_TARGET_KEYWORD", "").strip().lstrip("@") or "z7esports.in",
            ss_ela_suspicious_threshold=float(os.getenv("SS_ELA_SUSPICIOUS_THRESHOLD", "18.5")),
            ss_phash_max_distance=int(os.getenv("SS_PHASH_MAX_DISTANCE", "6")),
        )


def saved_prefixes() -> dict[str, str]:
    """Respect existing guild prefixes on upgraded installations."""
    path = ROOT / "data.json"
    if not path.exists():
        return {}
    try:
        prefixes = json.loads(path.read_text(encoding="utf-8")).get("prefixes", {})
        return {key: value for key, value in prefixes.items() if isinstance(value, str) and value}
    except (OSError, ValueError, AttributeError):
        log.warning("Could not read saved prefixes. Using PREFIX.")
        return {}


class VerificationBot(commands.Bot):
    def __init__(self, config: BotConfig):
        self.config = config
        self.db = Database(config.database_path)
        self.guild_prefixes = saved_prefixes()
        intents = discord.Intents(guilds=True, members=True, guild_messages=True, message_content=True)
        super().__init__(
            command_prefix=self.resolve_prefix,
            case_insensitive=True,
            intents=intents,
            owner_ids=set(config.owner_ids) or None,
            help_command=None,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    async def resolve_prefix(self, bot: commands.Bot, message: discord.Message) -> list[str]:
        base = self.guild_prefixes.get(str(message.guild.id), self.config.prefix) if message.guild else self.config.prefix
        match = re.match(re.escape(base) + (r"\s+" if base[-1].isalnum() else r"\s*"), message.content, re.I)
        prefix = match.group() if match else base + (" " if base[-1].isalnum() else "")
        return commands.when_mentioned_or(prefix)(bot, message)

    async def setup_hook(self) -> None:
        await self.db.connect()
        await self.load_extension("cogs.ss_verification")
        synced = await self.tree.sync()
        log.info("Synced %d screenshot commands", len(synced))

    async def on_ready(self) -> None:
        log.info("Screenshot verification online as %s", self.user)

    async def close(self) -> None:
        try:
            await super().close()
        finally:
            await self.db.close()

    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError) -> None:
        if isinstance(error, commands.CommandNotFound):
            return
        if isinstance(error, commands.CheckFailure):
            reason = "You need permission to use this command in a server."
        elif isinstance(error, commands.UserInputError):
            reason = f"Check the arguments for `{ctx.clean_prefix}{ctx.command} {ctx.command.signature}`."
        else:
            log.error("Command %s failed", ctx.command, exc_info=error)
            reason = "I couldn't finish this command. Please try again or contact a moderator."
        await ctx.send(embed=error_embed("Command failed", reason), ephemeral=True)


def main() -> None:
    load_dotenv(ROOT / ".env")
    token = os.getenv("TOKEN") or os.getenv("BOT_TOKEN") or os.getenv("DISCORD_TOKEN")
    if not token:
        raise SystemExit("Set TOKEN in .env before starting the bot.")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    VerificationBot(BotConfig.from_env()).run(token, log_handler=None)


if __name__ == "__main__":
    main()
