"""Exercise actual startup, channel events and commands without connecting to Discord."""

import asyncio
import io
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import discord
from PIL import Image

from auralis import BotConfig, VerificationBot
from utils.proof import Word, _check_words, read_proof


def png(seed=0):
    buf = io.BytesIO()
    img = Image.linear_gradient("L").resize((400, 640))
    img.putpixel((1, 1), seed)
    img.save(buf, "PNG")
    return buf.getvalue()


def attachment(identifier, data):
    return SimpleNamespace(
        id=identifier, url=f"https://example.org/{identifier}.png", filename="test.png",
        content_type="image/png", size=len(data), read=AsyncMock(return_value=data),
    )


def channel_message(*attachments):
    member = MagicMock(spec=discord.Member)
    member.id = 55
    member.bot = False
    member.roles = []
    member.add_roles = AsyncMock()
    guild = MagicMock(spec=discord.Guild)
    guild.id = 123
    guild.get_member.return_value = member
    guild.me = SimpleNamespace(top_role=object(), guild_permissions=discord.Permissions(manage_roles=True))
    role = MagicMock(spec=discord.Role)
    role.__lt__.return_value = True
    role.mention = "<@&1000>"
    guild.get_role.return_value = role
    channel = SimpleNamespace(id=45, send=AsyncMock())
    guild.get_channel.return_value = channel
    return SimpleNamespace(
        id=16, guild=guild, channel=channel, author=member, attachments=list(attachments),
        content="", reply=AsyncMock(return_value=SimpleNamespace(edit=AsyncMock())),
    )


async def configure(bot, required=4):
    bot.tree.sync = AsyncMock(return_value=[])
    await bot.setup_hook()
    await bot.db.execute(
        "INSERT INTO ss_config (guild_id, channel_id, reward_role_id, required_count) VALUES (123, 45, 1000, ?)",
        (required,),
    )
    return bot.get_cog("SS Verification")


def test_missing_proof_module_loads_commands_and_requires_review(tmp_path):
    async def run():
        async with VerificationBot(BotConfig(tmp_path / "bot.db")) as bot:
            with patch.dict("sys.modules", {"utils.proof": None}):
                cog = await configure(bot, required=1)
                assert bot.tree.get_command("ss-review") is not None
                msg = channel_message(attachment(1, png()))
                await cog.on_message(msg)
                result = msg.reply.return_value.edit.await_args.kwargs["embed"]
                assert "Staff review" in result.description
                assert "0/1" in result.description
                msg.author.add_roles.assert_not_awaited()
                row = await bot.db.fetchone("SELECT status FROM ss_verifications")
                assert row["status"] == "pending"

    asyncio.run(run())


def test_real_extension_and_attachment_recovery(tmp_path):
    async def run():
        async with VerificationBot(BotConfig(tmp_path / "bot.db")) as bot:
            cog = await configure(bot)
            assert list(bot.extensions) == ["cogs.ss_verification"]
            expected = {"ss-setup", "ss-verify", "ss-panel", "ss-status", "ss-reset", "ss-check", "ss-review"}
            assert {cmd.name for cmd in bot.tree.get_commands()} == expected
            assert {cmd.name for cmd in bot.commands} == expected - {"ss-review"}
            assert not bot.intents.voice_states
            bot.tree.sync.assert_awaited_once()
            bad = attachment(1, b"")
            bad.read.side_effect = asyncio.TimeoutError()
            large = attachment(2, b"")
            large.size = 16 * 1024 * 1024
            good = attachment(3, png())
            msg = channel_message(bad, large, good, attachment(4, png()))
            msg.reply.return_value.edit.side_effect = discord.NotFound(
                SimpleNamespace(status=404, reason="deleted"), "gone"
            )
            with patch("cogs.ss_verification.read_proof", return_value=None):
                await cog.on_message(msg)
            large.read.assert_not_awaited()
            msg.channel.send.assert_awaited_once()
            text = msg.channel.send.await_args.kwargs["embed"].description
            assert "Download failed" in text and "15 MB" in text
            assert "Verified" in text and "identical" in text and "1/4" in text
            assert await bot.db.count_user_verified_ss(123, 55) == 1

    asyncio.run(run())


def test_verified_batch_and_dry_run_prefix(tmp_path):
    async def run():
        async with VerificationBot(BotConfig(tmp_path / "bot.db")) as bot:
            cog = await configure(bot)
            msg = channel_message(*(attachment(i, png(i)) for i in range(1, 5)))
            msg.content = "!ss-check"
            bot.get_context = AsyncMock(return_value=SimpleNamespace(valid=True))
            await cog.on_message(msg)
            msg.reply.assert_not_awaited()
            ctx = SimpleNamespace(guild=msg.guild, author=msg.author, defer=AsyncMock(), send=AsyncMock())
            with patch("cogs.ss_verification.read_proof", return_value=None):
                await cog.ss_check.callback(cog, ctx, msg.attachments[0])
                assert await bot.db.count_user_verified_ss(123, 55) == 0
                msg.content = ""
                await cog.on_message(msg)
            msg.author.add_roles.assert_awaited_once()
            result = msg.reply.return_value.edit.await_args.kwargs["embed"]
            assert "4/4" in result.description and "received" in result.description

    asyncio.run(run())


def test_private_staff_fallback_and_approval(tmp_path):
    async def run():
        async with VerificationBot(BotConfig(tmp_path / "bot.db")) as bot:
            cog = await configure(bot, required=1)
            msg = channel_message(attachment(4, png()))
            ctx = SimpleNamespace(
                guild=msg.guild, author=msg.author, channel=msg.channel,
                interaction=True, defer=AsyncMock(), send=AsyncMock(),
            )
            with patch("utils.proof.shutil.which", return_value=None):
                await cog.ss_verify.callback(cog, ctx, msg.attachments[0])
            text = ctx.send.await_args.kwargs["embed"].description
            assert "Staff review" in text and "0/1" in text
            msg.author.add_roles.assert_not_awaited()
            mod = MagicMock(spec=discord.Member)
            mod.id = 9
            mod.guild_permissions = discord.Permissions(manage_messages=True)
            review = SimpleNamespace(
                user=mod, guild=msg.guild, guild_id=msg.guild.id, response=AsyncMock(),
                edit_original_response=AsyncMock(), followup=AsyncMock(),
            )
            await cog.ss_review.callback(cog, review)
            details = review.followup.send.await_args.kwargs
            assert details["ephemeral"] is True
            review.message = SimpleNamespace(embeds=[details["embed"]])
            await details["view"]._resolve_action(review, True)
            await details["view"]._resolve_action(review, True)
            msg.author.add_roles.assert_awaited_once()
            assert await bot.db.count_user_verified_ss(123, 55) == 1

    asyncio.run(run())


def test_proof_requires_matching_handle_and_an_action():
    words = [
        Word("z7esports.in", .35, .08, .02),
        Word("followers", .62, .14, .02),
        Word("following", .85, .14, .02),
        Word("message", .62, .35, .02),
    ]
    assert _check_words(words, "z7esports.in")
    words.append(Word("follow", .20, .35, .02))
    assert _check_words(words, "z7esports.in")
    words[-1] = Word("following", .20, .35, .02)
    assert _check_words(words, "@Z7esports.in") is None
    assert _check_words(words, "z7esports")
    with patch("utils.proof.shutil.which", return_value=None):
        assert read_proof(png(), "z7esports.in")
