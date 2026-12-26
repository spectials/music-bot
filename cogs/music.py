"""Clean, glitch-free Music system with FFmpeg DSP filters, accurate seek tracking, and interactive controls."""

from __future__ import annotations

import asyncio
import random
import shutil
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from utils.checks import is_admin_or_owner, is_dj_or_mod
from utils.embeds import (
    COLOR_INFO,
    COLOR_PRIMARY,
    PaginatorView,
    error_embed,
    format_duration,
    info_embed,
    make_embed,
    success_embed,
    warning_embed,
)

try:
    import yt_dlp  # type: ignore
except ImportError:
    yt_dlp = None

# Each filter defines a clean FFmpeg audio filter graph (`-af`).
AUDIO_FILTERS: dict[str, tuple[str, str]] = {
    "clear": ("", "No active filter (clean studio output)"),
    "bassboost": ("equalizer=f=60:width_type=h:width=50:g=6,equalizer=f=120:width_type=h:width=50:g=4", "Warm punchy bass boost"),
    "superbass": ("equalizer=f=55:width_type=h:width=60:g=10,equalizer=f=110:width_type=h:width=60:g=7,acompressor=threshold=-12dB:ratio=3", "Heavy club bass without clipping"),
    "nightcore": ("asetrate=48000*1.2,aresample=48000,atempo=1.02", "Higher pitch + faster tempo"),
    "vaporwave": ("asetrate=48000*0.82,aresample=48000,atempo=0.96", "Slowed & pitched-down aesthetic"),
    "8d": ("apulsator=hz=0.125", "Rotating 8D spatial panning"),
    "karaoke": ("stereotools=mlev=0.03", "Reduces center-panned vocals"),
    "treble": ("treble=g=5:f=4000", "Crisp vocal and high-frequency boost"),
    "tremolo": ("tremolo=f=5.0:d=0.6", "Rhythmic amplitude modulation"),
    "vibrato": ("vibrato=f=6.5:d=0.45", "Smooth pitch vibrato"),
    "soft": ("lowpass=f=4500,acompressor=threshold=-14dB:ratio=2.5", "Soft warm late-night listening"),
    "lofi": ("lowpass=f=3200,highpass=f=120,asetrate=48000*0.95,aresample=48000", "Lo-fi warm radio filter"),
    "earrape": ("acompressor=threshold=-18dB:ratio=6,volume=1.9,alimiter=limit=0.95", "Loud distorted meme boost (limiter-protected)"),
}


def build_ffmpeg_filter_chain(active_filter: str, speed: float = 1.0, pitch: float = 1.0) -> str:
    """Compose a safe, non-clipping FFmpeg -af filter chain."""
    parts: list[str] = []
    if active_filter and active_filter in AUDIO_FILTERS and AUDIO_FILTERS[active_filter][0]:
        parts.append(AUDIO_FILTERS[active_filter][0])
    if abs(pitch - 1.0) > 0.01:
        p = max(0.5, min(2.0, pitch))
        parts.append(f"asetrate=48000*{p:.3f},aresample=48000")
        comp = max(0.5, min(2.0, speed / p))
        if abs(comp - 1.0) > 0.01:
            parts.append(f"atempo={comp:.3f}")
    elif abs(speed - 1.0) > 0.01:
        s = max(0.5, min(2.0, speed))
        parts.append(f"atempo={s:.3f}")
    if parts:
        parts.append("alimiter=limit=0.96")
    return ",".join(parts)


def parse_timestamp(raw: str) -> int | None:
    """Parse '90' or '1:30' or '1:02:30' into seconds."""
    text = raw.strip()
    if text.isdigit():
        return max(0, int(text))
    parts = text.split(":")
    if not all(p.isdigit() for p in parts) or len(parts) > 3:
        return None
    total = 0
    for p in parts:
        total = total * 60 + int(p)
    return total


@dataclass
class Track:
    title: str
    webpage_url: str
    duration: int
    requester_id: int
    uploader: str = "Unknown"
    thumbnail: str | None = None
    stream_url: str | None = None
    extracted_at: float = 0.0


@dataclass
class GuildPlayer:
    guild_id: int
    queue: deque[Track] = field(default_factory=deque)
    history: deque[Track] = field(default_factory=lambda: deque(maxlen=25))
    current: Track | None = None
    volume: int = 75
    loop_mode: str = "off"  # off | track | queue
    active_filter: str = "clear"
    speed: float = 1.0
    pitch: float = 1.0
    autoplay: bool = False
    stay_247: bool = False
    text_channel_id: int | None = None
    play_started_at: float = 0.0
    seek_offset: float = 0.0
    paused_at: float | None = None
    suppress_after: bool = False
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def current_position(self) -> int:
        if self.current is None:
            return 0
        if self.paused_at is not None:
            elapsed = self.paused_at - self.play_started_at
        elif self.play_started_at > 0:
            elapsed = time.monotonic() - self.play_started_at
        else:
            elapsed = 0.0
        pos = max(0, int(self.seek_offset + elapsed))
        if self.current.duration > 0:
            pos = min(pos, self.current.duration)
        return pos


class MusicControlView(discord.ui.View):
    """Interactive player controls attached to Now Playing embeds."""

    def __init__(self, cog: "MusicCog", guild_id: int) -> None:
        super().__init__(timeout=600.0)
        self.cog = cog
        self.guild_id = guild_id

    async def _guard(self, interaction: discord.Interaction) -> bool:
        vc = interaction.guild.voice_client if interaction.guild else None
        if not vc or not vc.channel:
            await interaction.response.send_message("I am not connected to a voice channel.", ephemeral=True)
            return False
        if isinstance(interaction.user, discord.Member) and interaction.user.voice and interaction.user.voice.channel == vc.channel:
            return True
        await interaction.response.send_message("Join my voice channel to control playback.", ephemeral=True)
        return False

    @discord.ui.button(emoji="⏮️", style=discord.ButtonStyle.secondary)
    async def prev_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._guard(interaction):
            return
        await interaction.response.defer()
        await self.cog.play_previous(interaction.guild)  # type: ignore[arg-type]

    @discord.ui.button(emoji="⏯️", style=discord.ButtonStyle.primary)
    async def pause_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._guard(interaction):
            return
        vc = interaction.guild.voice_client  # type: ignore[union-attr]
        player = self.cog.get_player(self.guild_id)
        if vc.is_paused():
            vc.resume()
            if player.paused_at is not None:
                paused_dur = time.monotonic() - player.paused_at
                player.play_started_at += paused_dur
                player.paused_at = None
            await interaction.response.send_message("▶️ Resumed.", ephemeral=True)
        elif vc.is_playing():
            vc.pause()
            player.paused_at = time.monotonic()
            await interaction.response.send_message("⏸️ Paused.", ephemeral=True)
        else:
            await interaction.response.send_message("Nothing is playing.", ephemeral=True)

    @discord.ui.button(emoji="⏭️", style=discord.ButtonStyle.secondary)
    async def skip_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._guard(interaction):
            return
        vc = interaction.guild.voice_client  # type: ignore[union-attr]
        if vc.is_playing() or vc.is_paused():
            vc.stop()
            await interaction.response.send_message("⏭️ Skipped!", ephemeral=True)
        else:
            await interaction.response.send_message("Nothing to skip.", ephemeral=True)

    @discord.ui.button(emoji="🔁", style=discord.ButtonStyle.secondary)
    async def loop_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._guard(interaction):
            return
        player = self.cog.get_player(self.guild_id)
        order = ["off", "track", "queue"]
        player.loop_mode = order[(order.index(player.loop_mode) + 1) % len(order)]
        await interaction.response.send_message(f"🔁 Loop mode: **{player.loop_mode}**", ephemeral=True)

    @discord.ui.button(emoji="⏹️", style=discord.ButtonStyle.danger)
    async def stop_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._guard(interaction):
            return
        await self.cog.stop_player(interaction.guild)  # type: ignore[arg-type]
        await interaction.response.send_message("⏹️ Stopped playback and cleared the queue.", ephemeral=True)


class SearchSelectView(discord.ui.View):
    def __init__(self, cog: "MusicCog", author_id: int, tracks: list[Track]) -> None:
        super().__init__(timeout=45.0)
        self.cog = cog
        self.author_id = author_id
        self.tracks = tracks
        opts = [
            discord.SelectOption(
                label=t.title[:95],
                value=str(idx),
                description=f"{format_duration(t.duration)} • {t.uploader}"[:95],
            )
            for idx, t in enumerate(tracks[:5])
        ]
        sel = discord.ui.Select(placeholder="Pick a track to play...", options=opts)
        sel.callback = self._on_pick  # type: ignore[method-assign]
        self.add_item(sel)

    async def _on_pick(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("Only the requester can select a track.", ephemeral=True)
            return
        idx = int(interaction.data["values"][0])  # type: ignore[index]
        track = self.tracks[idx]
        await interaction.response.edit_message(embed=info_embed("Selected", f"Queued **{track.title}**"), view=None)
        await self.cog.enqueue_and_play(interaction.guild, interaction.user, interaction.channel, track)  # type: ignore[arg-type]


class MusicCog(commands.Cog, name="Music"):
    """High-quality voice music system with queue, filters, seek, 24/7, and autoplay."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.players: dict[int, GuildPlayer] = {}

    def get_player(self, guild_id: int) -> GuildPlayer:
        if guild_id not in self.players:
            self.players[guild_id] = GuildPlayer(guild_id=guild_id, volume=self.bot.config.music_default_volume)
        return self.players[guild_id]

    def _voice_dependency_error(self) -> str | None:
        if not discord.voice_client.has_nacl:
            return "Discord could not load PyNaCl. Install `PyNaCl` (`pip install discord.py[voice]`) and restart the bot."
        if not getattr(discord.voice_client, "has_dave", False):
            return "Discord voice needs `davey` and discord.py 2.7+. Run `pip install -r requirements.txt` on a Linux/Windows/macOS host and restart the bot."
        if yt_dlp is None:
            return "`yt-dlp` Python package is not installed yet (`pip install yt-dlp`)."
        if shutil.which(self.bot.config.ffmpeg_path) is None:
            return f"`{self.bot.config.ffmpeg_path}` is not installed on this device (`apt install ffmpeg` / `pkg install ffmpeg`)."
        return None

    def _yt_dlp_base_opts(self) -> dict[str, Any]:
        opts: dict[str, Any] = {
            "format": "251/140/250/249/139/bestaudio[ext=webm]/bestaudio[ext=m4a]/bestaudio/best",
            "quiet": True,
            "no_warnings": True,
            "source_address": "0.0.0.0",
            "ignoreerrors": False,
            "extractor_args": {"youtube": {"player_client": ["visionos", "android", "web"]}},
        }
        import os
        cookies_path = os.getenv("YTDLP_COOKIES_FILE", "cookies.txt").strip() or "cookies.txt"
        if os.path.isfile(cookies_path):
            opts["cookiefile"] = cookies_path
        return opts

    async def _extract_tracks(self, query: str, requester_id: int, limit: int = 1) -> list[Track]:
        if yt_dlp is None:
            raise RuntimeError("yt-dlp is not installed.")

        is_url = query.startswith(("http://", "https://"))
        search_target = query if is_url else f"ytsearch{limit}:{query}"

        opts = self._yt_dlp_base_opts()
        opts.update({
            "default_search": "ytsearch",
            "extract_flat": "in_playlist" if is_url and limit == 1 else False,
            "skip_download": True,
            "noplaylist": limit > 1,
        })

        def _run(target: str, run_opts: dict[str, Any] | None = None) -> dict[str, Any]:
            with yt_dlp.YoutubeDL(run_opts or opts) as ydl:
                return ydl.extract_info(target, download=False)

        try:
            info = await asyncio.to_thread(_run, search_target)
        except Exception as exc:
            err_text = str(exc).lower()
            if "requested format is not available" in err_text:
                fallback_opts = {
                    "format": "bestaudio/best/18/worstaudio/worst",
                    "quiet": True,
                    "no_warnings": True,
                    "source_address": "0.0.0.0",
                    "default_search": "ytsearch",
                    "skip_download": True,
                    "noplaylist": limit > 1,
                    "extractor_args": {"youtube": {"player_client": ["ios", "android", "mweb"]}},
                }
                if opts.get("cookiefile"):
                    fallback_opts["cookiefile"] = opts["cookiefile"]
                try:
                    info = await asyncio.to_thread(_run, search_target, fallback_opts)
                except Exception:
                    if not is_url:
                        self.bot.logger.warning("YouTube formats unavailable for '%s'; falling back to SoundCloud search.", query)
                        info = await asyncio.to_thread(_run, f"scsearch{limit}:{query}", fallback_opts)
                    else:
                        raise
            elif not is_url and ("sign in to confirm" in err_text or "not a bot" in err_text):
                self.bot.logger.warning("YouTube blocked request for '%s'; falling back to SoundCloud search.", query)
                info = await asyncio.to_thread(_run, f"scsearch{limit}:{query}")
            else:
                raise
        if not info:
            return []

        entries = info["entries"] if "entries" in info and info["entries"] else [info]
        tracks: list[Track] = []
        now = time.monotonic()
        for entry in entries:
            if not entry:
                continue
            webpage = entry.get("webpage_url") or entry.get("url") or query
            if not webpage.startswith(("http://", "https://")) and entry.get("id"):
                webpage = f"https://www.youtube.com/watch?v={entry['id']}"
            tracks.append(
                Track(
                    title=str(entry.get("title") or "Unknown Track"),
                    webpage_url=webpage,
                    duration=int(entry.get("duration") or 0),
                    requester_id=requester_id,
                    uploader=str(entry.get("uploader") or entry.get("channel") or "Unknown"),
                    thumbnail=entry.get("thumbnail"),
                    stream_url=entry.get("url") if entry.get("acodec") or (entry.get("url", "").startswith("http") and "entries" not in info) else None,
                    extracted_at=now,
                )
            )
        return tracks

    async def _resolve_stream_url(self, track: Track) -> str:
        if track.stream_url and (time.monotonic() - track.extracted_at) < 7200:
            return track.stream_url
        if yt_dlp is None:
            raise RuntimeError("yt-dlp is not installed.")
        opts = self._yt_dlp_base_opts()
        opts.update({
            "noplaylist": True,
            "skip_download": True,
        })

        def _run() -> dict[str, Any]:
            with yt_dlp.YoutubeDL(opts) as ydl:
                return ydl.extract_info(track.webpage_url, download=False)

        info = await asyncio.to_thread(_run)
        stream_url = info.get("url")
        if not stream_url:
            raise RuntimeError(f"Could not extract audio stream for {track.title}")
        track.stream_url = str(stream_url)
        track.extracted_at = time.monotonic()
        if not track.duration and info.get("duration"):
            track.duration = int(info["duration"])
        if not track.thumbnail and info.get("thumbnail"):
            track.thumbnail = info["thumbnail"]
        return track.stream_url

    def _create_audio_source(self, stream_url: str, player: GuildPlayer, start_seconds: int = 0) -> discord.PCMVolumeTransformer:
        before_parts = [
            "-reconnect 1",
            "-reconnect_streamed 1",
            "-reconnect_delay_max 5",
            "-nostdin",
        ]
        if start_seconds > 0:
            before_parts.append(f"-ss {start_seconds}")

        af_chain = build_ffmpeg_filter_chain(player.active_filter, player.speed, player.pitch)
        options = "-vn"
        if af_chain:
            options += f' -af "{af_chain}"'

        pcm = discord.FFmpegPCMAudio(
            stream_url,
            executable=self.bot.config.ffmpeg_path,
            before_options=" ".join(before_parts),
            options=options,
        )
        return discord.PCMVolumeTransformer(pcm, volume=player.volume / 100.0)

    async def _start_track(self, guild: discord.Guild, track: Track, start_seconds: int = 0, *, announce: bool = True) -> None:
        player = self.get_player(guild.id)
        vc = guild.voice_client
        if not vc or not vc.is_connected():
            return
        async with player.lock:
            stream_url = await self._resolve_stream_url(track)
            source = self._create_audio_source(stream_url, player, start_seconds=start_seconds)
            player.current = track
            player.seek_offset = float(start_seconds)
            player.play_started_at = time.monotonic()
            player.paused_at = None

            if vc.is_playing() or vc.is_paused():
                player.suppress_after = True
                vc.stop()

            def _after_cb(err: Exception | None) -> None:
                if err:
                    self.bot.logger.error("Voice playback error in guild %s: %s", guild.id, err)
                asyncio.run_coroutine_threadsafe(self._on_track_end(guild), self.bot.loop)

            vc.play(source, after=_after_cb)

        if announce and player.text_channel_id:
            ch = guild.get_channel(player.text_channel_id)
            if isinstance(ch, discord.TextChannel):
                embed = self._now_playing_embed(player)
                try:
                    await ch.send(embed=embed, view=MusicControlView(self, guild.id))
                except discord.HTTPException:
                    pass

    async def _on_track_end(self, guild: discord.Guild) -> None:
        player = self.get_player(guild.id)
        if player.suppress_after:
            player.suppress_after = False
            return

        finished = player.current
        if finished is not None:
            if player.loop_mode == "track":
                await self._start_track(guild, finished, start_seconds=0, announce=False)
                return
            player.history.append(finished)
            if player.loop_mode == "queue":
                player.queue.append(finished)

        if player.queue:
            nxt = player.queue.popleft()
            try:
                await self._start_track(guild, nxt, start_seconds=0, announce=True)
            except Exception as exc:
                self.bot.logger.error("Failed playing next track: %s", exc)
                await self._on_track_end(guild)
            return

        if player.autoplay and finished is not None:
            try:
                related = await self._extract_tracks(f"{finished.title} {finished.uploader} audio", finished.requester_id, limit=3)
                candidate = next((t for t in related if t.webpage_url != finished.webpage_url), None)
                if candidate:
                    await self._start_track(guild, candidate, start_seconds=0, announce=True)
                    return
            except Exception:
                pass

        player.current = None
        player.play_started_at = 0.0
        player.seek_offset = 0.0

    async def play_previous(self, guild: discord.Guild) -> bool:
        player = self.get_player(guild.id)
        if not player.history:
            return False
        prev = player.history.pop()
        if player.current:
            player.queue.appendleft(player.current)
        await self._start_track(guild, prev, start_seconds=0, announce=True)
        return True

    async def stop_player(self, guild: discord.Guild) -> None:
        player = self.get_player(guild.id)
        player.queue.clear()
        player.current = None
        player.suppress_after = True
        vc = guild.voice_client
        if vc and (vc.is_playing() or vc.is_paused()):
            vc.stop()

    async def _apply_live_dsp(self, guild: discord.Guild) -> None:
        """Restart FFmpeg stream seamlessly at the current second so filters apply without losing song progress."""
        player = self.get_player(guild.id)
        vc = guild.voice_client
        if not vc or not vc.is_connected() or player.current is None:
            return
        pos = player.current_position()
        await self._start_track(guild, player.current, start_seconds=pos, announce=False)

    def _now_playing_embed(self, player: GuildPlayer) -> discord.Embed:
        t = player.current
        assert t is not None
        pos = player.current_position()
        dur_str = format_duration(t.duration) if t.duration else "LIVE"
        pos_str = format_duration(pos)
        bar_len = 16
        ratio = (pos / t.duration) if t.duration > 0 else 0.0
        knob = min(bar_len - 1, max(0, int(ratio * bar_len)))
        bar = "▬" * knob + "🔘" + "▬" * (bar_len - knob - 1)

        embed = make_embed(
            "🎵 Now Playing",
            f"**[{t.title}]({t.webpage_url})**\n`{pos_str}` {bar} `{dur_str}`",
            color=COLOR_PRIMARY,
            footer=f"Vol: {player.volume}% • Loop: {player.loop_mode} • Filter: {player.active_filter} • Speed: {player.speed}x",
        )
        embed.add_field(name="Uploader", value=t.uploader, inline=True)
        embed.add_field(name="Requested By", value=f"<@{t.requester_id}>", inline=True)
        embed.add_field(name="Queue", value=f"{len(player.queue)} track(s)", inline=True)
        if t.thumbnail:
            embed.set_thumbnail(url=t.thumbnail)
        return embed

    async def _ensure_voice(self, ctx: commands.Context) -> discord.VoiceClient | None:
        dep_err = self._voice_dependency_error()
        if dep_err:
            await ctx.send(embed=error_embed("Music Dependencies Missing", dep_err), ephemeral=True)
            return None
        if not isinstance(ctx.author, discord.Member) or not ctx.author.voice or not ctx.author.voice.channel:
            await ctx.send(embed=error_embed("Join Voice First", "Connect to a voice channel before using music commands."), ephemeral=True)
            return None
        target_ch = ctx.author.voice.channel
        vc = ctx.guild.voice_client
        await ctx.defer()
        if vc is None:
            vc = await target_ch.connect(self_deaf=True)
        elif vc.channel != target_ch:
            if vc.is_playing():
                await ctx.send(embed=warning_embed("Already Active", f"I am playing in {vc.channel.mention}."), ephemeral=True)
                return None
            await vc.move_to(target_ch)
        return vc

    async def enqueue_and_play(
        self,
        guild: discord.Guild,
        user: discord.abc.User,
        channel: discord.abc.Messageable,
        track: Track,
    ) -> None:
        player = self.get_player(guild.id)
        player.text_channel_id = getattr(channel, "id", player.text_channel_id)
        vc = guild.voice_client
        if vc is None and isinstance(user, discord.Member) and user.voice and user.voice.channel:
            vc = await user.voice.channel.connect(self_deaf=True)
        if vc is None:
            return
        if vc.is_playing() or vc.is_paused() or player.current is not None:
            player.queue.append(track)
        else:
            await self._start_track(guild, track, start_seconds=0, announce=True)

    # ---- Music commands ----

    @commands.hybrid_command(name="join", aliases=["connect"], description="Join your current voice channel.")
    async def join(self, ctx: commands.Context) -> None:
        vc = await self._ensure_voice(ctx)
        if vc:
            await ctx.send(embed=success_embed("Connected", f"Joined {vc.channel.mention}."))

    @commands.hybrid_command(name="leave", aliases=["disconnect", "dc"], description="Disconnect from the voice channel.")
    async def leave(self, ctx: commands.Context) -> None:
        vc = ctx.guild.voice_client
        if not vc:
            await ctx.send(embed=error_embed("Not Connected", "I am not in a voice channel."), ephemeral=True)
            return
        await self.stop_player(ctx.guild)
        await vc.disconnect(force=True)
        await ctx.send(embed=success_embed("Disconnected", "Left the voice channel."))

    @commands.hybrid_command(name="play", aliases=["p"], description="Play a song or playlist from YouTube/SoundCloud/URL.")
    async def play(self, ctx: commands.Context, *, query: str) -> None:
        vc = await self._ensure_voice(ctx)
        if vc is None:
            return
        try:
            tracks = await self._extract_tracks(query, ctx.author.id, limit=1)
        except Exception as exc:
            await ctx.send(embed=error_embed("Lookup Failed", f"Could not load `{query}`:\n`{exc}`"))
            return
        if not tracks:
            await ctx.send(embed=error_embed("No Results", f"Nothing found for `{query}`."))
            return

        player = self.get_player(ctx.guild.id)
        player.text_channel_id = ctx.channel.id
        max_q = self.bot.config.music_max_queue
        added = 0
        for tr in tracks:
            if len(player.queue) >= max_q:
                break
            if not vc.is_playing() and not vc.is_paused() and player.current is None and added == 0:
                await self._start_track(ctx.guild, tr, start_seconds=0, announce=False)
                await ctx.send(embed=self._now_playing_embed(player), view=MusicControlView(self, ctx.guild.id))
            else:
                player.queue.append(tr)
            added += 1

        if len(tracks) > 1:
            await ctx.send(embed=success_embed("Playlist Queued", f"Added **{added}** track(s) to the queue."))
        elif added == 1 and len(player.queue) > 0 and player.current != tracks[0]:
            await ctx.send(embed=success_embed("Added to Queue", f"**{tracks[0].title}** (`{format_duration(tracks[0].duration)}`) • Position `#{len(player.queue)}`"))

    @commands.hybrid_command(name="search", description="Search top 5 tracks and pick which one to play.")
    async def search(self, ctx: commands.Context, *, query: str) -> None:
        dep_err = self._voice_dependency_error()
        if dep_err:
            await ctx.send(embed=error_embed("Music Dependencies Missing", dep_err), ephemeral=True)
            return
        if ctx.interaction:
            await ctx.interaction.response.defer()
        tracks = await self._extract_tracks(query, ctx.author.id, limit=5)
        if not tracks:
            await ctx.send(embed=error_embed("No Results", f"No tracks found for `{query}`."))
            return
        lines = [f"`{i+1}.` **{t.title}** (`{format_duration(t.duration)}`) — {t.uploader}" for i, t in enumerate(tracks[:5])]
        await ctx.send(
            embed=info_embed(f"Search Results: {query}", "\n".join(lines)),
            view=SearchSelectView(self, ctx.author.id, tracks),
        )

    @commands.hybrid_command(name="pause", description="Pause the current track.")
    async def pause(self, ctx: commands.Context) -> None:
        vc = ctx.guild.voice_client
        if not vc or not vc.is_playing():
            await ctx.send(embed=error_embed("Nothing Playing", "There is no active audio playing."), ephemeral=True)
            return
        vc.pause()
        self.get_player(ctx.guild.id).paused_at = time.monotonic()
        await ctx.send(embed=info_embed("Paused", "⏸️ Playback paused."))

    @commands.hybrid_command(name="resume", description="Resume a paused track.")
    async def resume(self, ctx: commands.Context) -> None:
        vc = ctx.guild.voice_client
        if not vc or not vc.is_paused():
            await ctx.send(embed=error_embed("Not Paused", "Playback is not paused."), ephemeral=True)
            return
        player = self.get_player(ctx.guild.id)
        vc.resume()
        if player.paused_at is not None:
            player.play_started_at += time.monotonic() - player.paused_at
            player.paused_at = None
        await ctx.send(embed=success_embed("Resumed", "▶️ Playback resumed."))

    @commands.hybrid_command(name="skip", aliases=["s"], description="Skip the currently playing track.")
    async def skip(self, ctx: commands.Context) -> None:
        vc = ctx.guild.voice_client
        if not vc or (not vc.is_playing() and not vc.is_paused()):
            await ctx.send(embed=error_embed("Nothing Playing", "Nothing to skip."), ephemeral=True)
            return
        vc.stop()
        await ctx.send(embed=success_embed("Skipped", "⏭️ Skipped to the next track."))

    @commands.hybrid_command(name="skipto", description="Jump directly to a track number in the queue.")
    async def skipto(self, ctx: commands.Context, position: int) -> None:
        player = self.get_player(ctx.guild.id)
        if position < 1 or position > len(player.queue):
            await ctx.send(embed=error_embed("Invalid Position", f"Choose between `1` and `{len(player.queue)}`."), ephemeral=True)
            return
        for _ in range(position - 1):
            player.queue.popleft()
        vc = ctx.guild.voice_client
        if vc and (vc.is_playing() or vc.is_paused()):
            vc.stop()
        await ctx.send(embed=success_embed("Jumped Queue", f"⏭️ Jumping to position `#{position}`."))

    @commands.hybrid_command(name="previous", aliases=["prev"], description="Play the previous track.")
    async def previous(self, ctx: commands.Context) -> None:
        if not await self.play_previous(ctx.guild):
            await ctx.send(embed=error_embed("No History", "There is no previous track in history."), ephemeral=True)
            return
        await ctx.send(embed=success_embed("Previous Track", "⏮️ Playing previous track."))

    @commands.hybrid_command(name="stop", description="Stop playback and clear the queue.")
    async def stop(self, ctx: commands.Context) -> None:
        if not await is_dj_or_mod(ctx):
            await ctx.send(embed=error_embed("DJ Only", "Be alone in VC or have the DJ role to stop playback."), ephemeral=True)
            return
        await self.stop_player(ctx.guild)
        await ctx.send(embed=success_embed("Stopped", "⏹️ Playback stopped and queue cleared."))

    @commands.hybrid_command(name="nowplaying", aliases=["np"], description="Show the currently playing track and progress bar.")
    async def nowplaying(self, ctx: commands.Context) -> None:
        player = self.get_player(ctx.guild.id)
        if not player.current:
            await ctx.send(embed=info_embed("Nothing Playing", "Queue is currently empty."))
            return
        await ctx.send(embed=self._now_playing_embed(player), view=MusicControlView(self, ctx.guild.id))

    @commands.hybrid_command(name="queue", aliases=["q"], description="Show the current music queue.")
    async def queue_cmd(self, ctx: commands.Context) -> None:
        player = self.get_player(ctx.guild.id)
        if not player.current and not player.queue:
            await ctx.send(embed=info_embed("Empty Queue", "Use `/play` to add tracks!"))
            return
        items = list(player.queue)
        if not items:
            await ctx.send(embed=self._now_playing_embed(player))
            return
        pages: list[discord.Embed] = []
        chunk_size = 10
        for i in range(0, len(items), chunk_size):
            chunk = items[i : i + chunk_size]
            lines = [f"`{i + j + 1}.` **{t.title}** (`{format_duration(t.duration)}`) — <@{t.requester_id}>" for j, t in enumerate(chunk)]
            header = f"**Now Playing:** {player.current.title}\n\n" if player.current else ""
            pages.append(make_embed(f"🎶 Queue ({len(items)} tracks)", header + "\n".join(lines), color=COLOR_PRIMARY))
        if len(pages) == 1:
            await ctx.send(embed=pages[0])
        else:
            await ctx.send(embed=pages[0], view=PaginatorView(pages, ctx.author.id))

    @commands.hybrid_command(name="remove", description="Remove a track at position N from the queue.")
    async def remove(self, ctx: commands.Context, position: int) -> None:
        player = self.get_player(ctx.guild.id)
        if position < 1 or position > len(player.queue):
            await ctx.send(embed=error_embed("Invalid Position", f"Choose between `1` and `{len(player.queue)}`."), ephemeral=True)
            return
        items = list(player.queue)
        removed = items.pop(position - 1)
        player.queue = deque(items)
        await ctx.send(embed=success_embed("Removed", f"Removed **{removed.title}** from position `#{position}`."))

    @commands.hybrid_command(name="move", description="Move a track from one queue position to another.")
    async def move(self, ctx: commands.Context, from_pos: int, to_pos: int) -> None:
        player = self.get_player(ctx.guild.id)
        n = len(player.queue)
        if not (1 <= from_pos <= n and 1 <= to_pos <= n):
            await ctx.send(embed=error_embed("Invalid Positions", f"Positions must be between `1` and `{n}`."), ephemeral=True)
            return
        items = list(player.queue)
        track = items.pop(from_pos - 1)
        items.insert(to_pos - 1, track)
        player.queue = deque(items)
        await ctx.send(embed=success_embed("Track Moved", f"Moved **{track.title}** to `#{to_pos}`."))

    @commands.hybrid_command(name="clearqueue", aliases=["cq"], description="Clear all upcoming tracks from the queue.")
    async def clearqueue(self, ctx: commands.Context) -> None:
        player = self.get_player(ctx.guild.id)
        count = len(player.queue)
        player.queue.clear()
        await ctx.send(embed=success_embed("Queue Cleared", f"Cleared `{count}` upcoming track(s)."))

    @commands.hybrid_command(name="shuffle", description="Shuffle the upcoming queue.")
    async def shuffle(self, ctx: commands.Context) -> None:
        player = self.get_player(ctx.guild.id)
        items = list(player.queue)
        random.shuffle(items)
        player.queue = deque(items)
        await ctx.send(embed=success_embed("Queue Shuffled", f"🔀 Shuffled `{len(items)}` track(s)."))

    @commands.hybrid_command(name="loop", description="Set loop mode: off, track, or queue.")
    @app_commands.choices(
        mode=[
            app_commands.Choice(name="off", value="off"),
            app_commands.Choice(name="track", value="track"),
            app_commands.Choice(name="queue", value="queue"),
        ]
    )
    async def loop(self, ctx: commands.Context, mode: str) -> None:
        m = mode.lower()
        if m not in {"off", "track", "queue"}:
            await ctx.send(embed=error_embed("Invalid Mode", "Choose `off`, `track`, or `queue`."), ephemeral=True)
            return
        self.get_player(ctx.guild.id).loop_mode = m
        await ctx.send(embed=success_embed("Loop Updated", f"🔁 Loop mode set to **{m}**."))

    @commands.hybrid_command(name="volume", aliases=["vol"], description="Set playback volume (1–200%).")
    async def volume(self, ctx: commands.Context, percent: int) -> None:
        if percent < 1 or percent > 200:
            await ctx.send(embed=error_embed("Invalid Volume", "Volume must be between `1` and `200`."), ephemeral=True)
            return
        player = self.get_player(ctx.guild.id)
        player.volume = percent
        vc = ctx.guild.voice_client
        if vc and vc.source and isinstance(vc.source, discord.PCMVolumeTransformer):
            vc.source.volume = percent / 100.0
        await ctx.send(embed=success_embed("Volume Updated", f"🔊 Volume set to **{percent}%**."))

    @commands.hybrid_command(name="seek", description="Seek to a timestamp in the current track (e.g. 90 or 1:30).")
    async def seek(self, ctx: commands.Context, timestamp: str) -> None:
        secs = parse_timestamp(timestamp)
        player = self.get_player(ctx.guild.id)
        if secs is None or player.current is None:
            await ctx.send(embed=error_embed("Cannot Seek", "Provide a valid timestamp (`90` or `1:30`) while a track is playing."), ephemeral=True)
            return
        if player.current.duration and secs >= player.current.duration:
            await ctx.send(embed=error_embed("Out of Range", f"Track duration is `{format_duration(player.current.duration)}`."), ephemeral=True)
            return
        if ctx.interaction:
            await ctx.interaction.response.defer()
        await self._start_track(ctx.guild, player.current, start_seconds=secs, announce=False)
        await ctx.send(embed=success_embed("Seeked", f"⏩ Jumped to `{format_duration(secs)}`."))

    @commands.hybrid_command(name="filter", description="Apply or clear an audio filter cleanly without resetting the track.")
    @app_commands.choices(
        preset=[app_commands.Choice(name=k, value=k) for k in AUDIO_FILTERS]
    )
    async def filter_cmd(
        self,
        ctx: commands.Context,
        preset: str = "clear",
        speed: float | None = None,
        pitch: float | None = None,
    ) -> None:
        key = preset.lower()
        if key not in AUDIO_FILTERS:
            available = ", ".join(f"`{k}`" for k in AUDIO_FILTERS)
            await ctx.send(embed=error_embed("Unknown Filter", f"Available filters: {available}"), ephemeral=True)
            return
        player = self.get_player(ctx.guild.id)
        player.active_filter = key
        if speed is not None:
            player.speed = max(0.5, min(2.0, speed))
        elif key == "clear":
            player.speed = 1.0
        if pitch is not None:
            player.pitch = max(0.5, min(2.0, pitch))
        elif key == "clear":
            player.pitch = 1.0

        if ctx.interaction:
            await ctx.interaction.response.defer()
        await self._apply_live_dsp(ctx.guild)
        desc = AUDIO_FILTERS[key][1]
        await ctx.send(
            embed=success_embed(
                "Audio Filter Applied",
                f"🎛️ Filter: **{key}** (`{desc}`)\nSpeed: `{player.speed}x` • Pitch: `{player.pitch}x`",
            )
        )

    @commands.hybrid_command(name="autoplay", description="Toggle automatic related track queueing when queue ends.")
    async def autoplay(self, ctx: commands.Context) -> None:
        player = self.get_player(ctx.guild.id)
        player.autoplay = not player.autoplay
        await ctx.send(embed=success_embed("Autoplay Toggled", f"♾️ Autoplay is now **{'ON' if player.autoplay else 'OFF'}**."))

    @commands.hybrid_command(name="247", description="Toggle 24/7 voice stay mode for this server.")
    @is_admin_or_owner()
    async def stay_247(self, ctx: commands.Context) -> None:
        player = self.get_player(ctx.guild.id)
        player.stay_247 = not player.stay_247
        await self.bot.db.ensure_guild(ctx.guild.id)
        vc_ch = ctx.guild.voice_client.channel.id if ctx.guild.voice_client and ctx.guild.voice_client.channel else None
        await self.bot.db.execute(
            "UPDATE guild_settings SET music_247 = ?, music_247_channel_id = ? WHERE guild_id = ?",
            (int(player.stay_247), vc_ch, ctx.guild.id),
        )
        await ctx.send(embed=success_embed("24/7 Mode", f"📻 24/7 mode is now **{'ON' if player.stay_247 else 'OFF'}**."))

    @commands.hybrid_command(name="lyrics", description="Fetch lyrics for the current track or a given song query.")
    async def lyrics(self, ctx: commands.Context, *, query: str | None = None) -> None:
        player = self.get_player(ctx.guild.id)
        search = query or (player.current.title if player.current else None)
        if not search:
            await ctx.send(embed=error_embed("No Song", "Provide a song title or play a track first."), ephemeral=True)
            return
        if ctx.interaction:
            await ctx.interaction.response.defer()
        url = f"https://lrclib.net/api/search?q={search}"
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    if resp.status != 200:
                        await ctx.send(embed=error_embed("Lyrics Unavailable", "Lyrics service returned an error."))
                        return
                    data = await resp.json()
            except Exception:
                await ctx.send(embed=error_embed("Network Error", "Could not reach lyrics service."))
                return
        if not data or not isinstance(data, list):
            await ctx.send(embed=warning_embed("Not Found", f"No lyrics found for `{search}`."))
            return
        hit = next((item for item in data if item.get("plainLyrics")), None)
        if not hit:
            await ctx.send(embed=warning_embed("Not Found", f"No plain lyrics available for `{search}`."))
            return
        text = str(hit["plainLyrics"])
        title = f"🎤 {hit.get('trackName', search)} — {hit.get('artistName', '')}"
        chunks = [text[i : i + 1800] for i in range(0, len(text), 1800)]
        pages = [make_embed(title, chunk, color=COLOR_INFO) for chunk in chunks[:6]]
        if len(pages) == 1:
            await ctx.send(embed=pages[0])
        else:
            await ctx.send(embed=pages[0], view=PaginatorView(pages, ctx.author.id))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(MusicCog(bot))
