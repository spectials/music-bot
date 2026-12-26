"""Entrypoint for Z7 Nexus — Multipurpose Discord Bot."""

from __future__ import annotations

import asyncio
import logging

import discord
from discord.ext import commands

from config import BotConfig
from database import Database
from utils.embeds import error_embed

COGS: tuple[str, ...] = (
    "cogs.admin",
    "cogs.giveaways",
    "cogs.tickets",
    "cogs.music",
    "cogs.ss_verification",
    "cogs.utility",
)


class Z7NexusBot(commands.Bot):
    """Custom Discord Bot subclass holding shared database, config, and logger."""

    def __init__(self, config: BotConfig) -> None:
        self.config = config
        self.db = Database(config.database_path)
        self.logger = logging.getLogger("z7nexus")

        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        intents.voice_states = True

        super().__init__(
            command_prefix=self._dynamic_prefix,
            intents=intents,
            help_command=None,
            case_insensitive=True,
        )

    async def _dynamic_prefix(self, bot: commands.Bot, message: discord.Message) -> list[str]:
        guild_id = message.guild.id if message.guild else None
        prefix = await self.db.get_prefix(guild_id, self.config.default_prefix)
        return commands.when_mentioned_or(prefix)(bot, message)

    async def setup_hook(self) -> None:
        await self.db.connect()
        for ext in COGS:
            await self.load_extension(ext)
            self.logger.info("Loaded extension: %s", ext)

        if self.config.dev_guild_id:
            guild_obj = discord.Object(id=self.config.dev_guild_id)
            self.tree.copy_global_to(guild=guild_obj)
            synced = await self.tree.sync(guild=guild_obj)
            self.logger.info("Synced %d slash commands to dev guild %s", len(synced), self.config.dev_guild_id)
        else:
            synced = await self.tree.sync()
            self.logger.info("Globally synced %d slash commands", len(synced))

    async def close(self) -> None:
        await self.db.close()
        await super().close()

    async def on_ready(self) -> None:
        assert self.user is not None
        self.logger.info("Logged in as %s (%s) across %d guild(s)", self.user, self.user.id, len(self.guilds))
        await self.change_presence(
            activity=discord.Activity(type=discord.ActivityType.watching, name=f"{self.config.default_prefix}help | /help")
        )

    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError) -> None:
        if isinstance(error, commands.CommandNotFound):
            return
        if isinstance(error, commands.CheckFailure):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission to run this command."), ephemeral=True)
            return
        if isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(embed=error_embed("Missing Argument", f"Missing required argument: `{error.param.name}`."), ephemeral=True)
            return
        if isinstance(error, commands.BadArgument):
            await ctx.send(embed=error_embed("Invalid Argument", str(error)), ephemeral=True)
            return
        if isinstance(error, commands.BotMissingPermissions):
            missing = ", ".join(error.missing_permissions)
            await ctx.send(embed=error_embed("Bot Missing Permissions", f"I need: `{missing}`."), ephemeral=True)
            return
        self.logger.exception("Unhandled error in command %s: %s", ctx.command, error)
        await ctx.send(embed=error_embed("Command Error", f"Something went wrong:\n`{error}`"), ephemeral=True)


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )
    cfg = BotConfig.from_env()
    if not cfg.token or cfg.token == "your_discord_bot_token_here":
        raise SystemExit(
            "DISCORD_TOKEN is not set! Copy .env.example to .env and add your bot token."
        )
    bot = Z7NexusBot(cfg)
    async with bot:
        await bot.start(cfg.token)


if __name__ == "__main__":
    asyncio.run(main())
