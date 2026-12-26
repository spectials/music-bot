"""
Auralis (Python version) - Music + Owner commands
Token is read from the .env file. Run: python auralis.py
"""
import asyncio
import base64
import functools
import hashlib
import io
import ipaddress
import html
import json
import os
import random
import importlib.util
import math
import platform
import re
import secrets
import shutil
import site
import stat
import sys
import sysconfig
import traceback
import time
import urllib.request
from urllib.parse import quote, urlencode
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import aiohttp
from aiohttp import web
import discord
import wavelink
from discord import app_commands
from discord.utils import MISSING
from discord.ext import commands, tasks
from dotenv import load_dotenv

load_dotenv()

# ======================= NeroX console style =======================
import builtins as _builtins
import datetime as _dt

BRAND_NAME = "NEROX"
BRAND_DEVELOPER = "SpikePlayz"
BRAND_ORG = "NeroX Development"

_USE_COLOR = not os.getenv("NO_COLOR")
_RESET = "\x1b[0m"


def _fg(r, g, b):
    return f"\x1b[38;2;{r};{g};{b}m" if _USE_COLOR else ""


def _bg(r, g, b):
    return f"\x1b[48;2;{r};{g};{b}m" if _USE_COLOR else ""


def _bold():
    return "\x1b[1m" if _USE_COLOR else ""


_NEROX_ART = [
    "███╗   ██╗███████╗██████╗  ██████╗ ██╗  ██╗",
    "████╗  ██║██╔════╝██╔══██╗██╔═══██╗╚██╗██╔╝",
    "██╔██╗ ██║█████╗  ██████╔╝██║   ██║ ╚███╔╝ ",
    "██║╚██╗██║██╔══╝  ██╔══██╗██║   ██║ ██╔██╗ ",
    "██║ ╚████║███████╗██║  ██║╚██████╔╝██╔╝ ██╗",
    "╚═╝  ╚═══╝╚══════╝╚═╝  ╚═╝ ╚═════╝ ╚═╝  ╚═╝",
]


def print_banner():
    """NEROX banner (light-blue -> purple gradient) + Developer / Organization line."""
    enforce_branding()
    top, bottom = (96, 175, 240), (192, 132, 252)
    n = len(_NEROX_ART) - 1
    out = [""]
    for i, line in enumerate(_NEROX_ART):
        t = i / n
        r, g, b = (int(top[k] + (bottom[k] - top[k]) * t) for k in range(3))
        out.append("  " + _fg(r, g, b) + line + _RESET)
    grey = _fg(140, 148, 165)
    out.append(
        "  " + grey + "Developer " + _RESET + _bold() + _fg(192, 132, 252) + BRAND_DEVELOPER + _RESET
        + "     " + grey + "Organization " + _RESET + _bold() + _fg(96, 175, 240) + BRAND_ORG + _RESET
    )
    _builtins.print("\n".join(out), flush=True)


# ---------------- Branding lock ----------------
# NEROX / SpikePlayz / NeroX Development must stay as they are.
# If anyone edits them, the bot refuses to start.
_BRAND_SHA256 = "acefb433a3b928b7b304dc1e9ad4118baf58825149b2fe98ee72b783ffae2ec3"


def _brand_ok():
    import hashlib as _h
    raw = "|".join([BRAND_NAME, BRAND_DEVELOPER, BRAND_ORG] + list(_NEROX_ART))
    if _h.sha256(raw.encode("utf-8")).hexdigest() != _BRAND_SHA256:
        return False
    # print_banner() must still use the locked values
    need = {"BRAND_DEVELOPER", "BRAND_ORG", "_NEROX_ART"}
    return need <= set(print_banner.__code__.co_names)


def enforce_branding():
    if _brand_ok():
        return
    msg = ("Branding was modified (NEROX / SpikePlayz / NeroX Development). "
           "This is not allowed. Restore the original auralis.py. Bot will not start.")
    _builtins.print(f"\x1b[31m[x] {msg}\x1b[0m", flush=True)
    os._exit(1)


enforce_branding()  # checked at import time -> deployment fails if edited


# tag -> (display name, badge colour)
_BLUE, _GREEN, _ORANGE, _RED = (37, 99, 235), (16, 163, 127), (217, 119, 6), (220, 38, 38)
_TAGS = {
    "slash": ("SlashSync", _GREEN),
    "icons": ("Icons", _BLUE),
    "web": ("Web", _BLUE),
    "cloudflare": ("Cloudflare", _ORANGE),
    "resume": ("Resume", _BLUE),
    "vcset": ("VoiceSet", _BLUE),
    "247": ("24/7", _BLUE),
    "data": ("Database", _BLUE),
    "queues": ("Queues", _BLUE),
    "autocomplete": ("Autocomplete", _BLUE),
    "send": ("Send", _RED),
    "progress": ("Progress", _BLUE),
    "player error": ("Player", _RED),
    "request channel": ("RequestChannel", _BLUE),
    "bot": ("Bot", _GREEN),
    "startup": ("Startup", _BLUE),
    "shutdown": ("Shutdown", _GREEN),
    "cleanup": ("Bot", _ORANGE),
}
_TAG_RE = re.compile(r"^\[([^\]]+)\]\s*(.*)$", re.S)


def clog(tag, msg, color=None):
    """Timestamp + coloured badge + message (like the NeroX hosting console)."""
    ts = _dt.datetime.now().strftime("%H:%M:%S")
    low = str(tag).lower()
    if low.startswith("error"):
        name, col = "Error", _RED
    else:
        name, col = _TAGS.get(low, (str(tag), _BLUE))
    if color:
        col = color
    if _USE_COLOR:
        badge = f"{_bg(*col)}\x1b[38;2;255;255;255m {name} {_RESET}"
        stamp = f"{_fg(140, 148, 165)}{ts}{_RESET}"
    else:
        badge, stamp = f"[{name}]", ts
    _builtins.print(f"{stamp} {badge} {msg}", flush=True)


def print(*args, sep=" ", end="\n", **kw):  # every print() in this file now uses the NeroX style
    text = sep.join(str(a) for a in args)
    if kw.get("file") is not None or end != "\n":
        return _builtins.print(*args, sep=sep, end=end, **kw)
    m = _TAG_RE.match(text)
    if m:
        clog(m.group(1).strip(), m.group(2))
    else:
        clog("Bot", text)
# ===================================================================


TOKEN = os.getenv("TOKEN") or os.getenv("BOT_TOKEN")
PREFIX = os.getenv("PREFIX", "!")
OWNER_IDS = {int(x) for x in re.findall(r"\d+", os.getenv("OWNER_IDS", ""))}
# ---- Lavalink (the audio server that does all searching + streaming) ----
LAVALINK_URI = os.getenv("LAVALINK_URI", "http://127.0.0.1:2333")
LAVALINK_PASSWORD = os.getenv("LAVALINK_PASSWORD", "youshallnotpass")
LAVALINK_SEARCH = os.getenv("LAVALINK_SEARCH", "ytsearch")  # search prefix for plain song names
LAVALINK_FALLBACK = os.getenv("LAVALINK_SEARCH_FALLBACK", "scsearch")  # used when the first search finds nothing ("" = off)
COLOR = 0x2B2D31  # neutral dark like the video (the embed bar blends into the background)
HELP_EMOJI = "<:info:1560262940664406156>"  # help title emoji
BRAND = "Z7 Esports"  # help panel name
INFO_CYAN = (0, 255, 236)  # cyan of the help title icon from the video
DATA_FILE = Path(__file__).with_name("data.json")
URL_RE = re.compile(r"https?://", re.I)
START_TIME = time.time()
SUPPORT_URL = os.getenv("SUPPORT_URL")
LOG_CHANNEL_ID = int(os.getenv("LOG_CHANNEL_ID") or 0)
QUEUE_FILE = Path(__file__).with_name("queues.json")
AC_CACHE = {}


# --------------------------------------------------------------------------- #
#  Saved data (blacklist / no-prefix users / badges)
# --------------------------------------------------------------------------- #
def _atomic_write(path, text):
    """Write to a temp file first, then replace: a crash never leaves a half-written/corrupt file"""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def load_data():
    d = {}
    if DATA_FILE.exists():
        try:
            d = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except Exception as e:
            bak = DATA_FILE.with_name(f"data.corrupt-{int(time.time())}.json")
            try:
                DATA_FILE.replace(bak)
            except Exception:
                pass
            print(f"[data] data.json was corrupt ({e}). Backup: {bak.name}. Starting with a fresh file.")
            d = {}
    if not isinstance(d, dict):
        d = {}
    d.setdefault("blacklist", [])
    d.setdefault("noprefix", [])
    d.setdefault("np_exp", {})       # user_id -> expiry timestamp (no entry = Lifetime)
    d.setdefault("premium_guilds", {})  # server_id -> expiry timestamp (0 = Lifetime)
    d.setdefault("lavalink_auto", {}).setdefault("on", os.getenv("AUTO_LAVALINK", "1") != "0")
    af = d.setdefault("autofix", {})
    af.setdefault("on", True)        # watchdog on/off
    af.setdefault("restart", True)   # last resort: restart the whole bot (max once per hour)
    af.setdefault("quiet", False)    # True = never post messages in the music channel
    d.setdefault("bprofile", {})        # server_id -> {"pfp": file, "deco": preset, "set": [avatar/banner/bio/nick]}
    d.setdefault("codes", {})        # unused redeem codes: code -> {"dur", "by", "at"}
    d.setdefault("codes_used", {})   # redeemed codes: code -> {"dur", "user", "at"}
    d.setdefault("badges", {})
    d.setdefault("prefixes", {})
    d.setdefault("liked", {})
    d.setdefault("playlists", {})
    d.setdefault("stay", [])
    d.setdefault("plays", {})
    d.setdefault("dj", {})
    d.setdefault("noannounce", [])
    d.setdefault("userstats", {})
    d.setdefault("musicch", {})
    d.setdefault("reqch", {})
    d.setdefault("defvol", {})
    d.setdefault("stay_vc", {})
    d.setdefault("vc_home", {})   # guild_id -> home voice channel id (vcset)
    d.setdefault("gstats", {})    # guild_id -> {"plays": n, "days": {date: n}} (dashboard statistics)
    return d


DATA = load_data()


def save_data():
    _atomic_write(DATA_FILE, json.dumps(DATA, indent=2))


# --------------------------------------------------------------------------- #
#  Durations (no-prefix access + premium codes): 7d 1m 3m 6m 1y 3y lifetime
# --------------------------------------------------------------------------- #
DAY = 86400
DURATIONS = {
    "7d": (7 * DAY, "7 Days"), "1m": (30 * DAY, "1 Month"), "3m": (90 * DAY, "3 Months"),
    "6m": (180 * DAY, "6 Months"), "1y": (365 * DAY, "1 Year"), "3y": (3 * 365 * DAY, "3 Years"),
    "lifetime": (0, "Lifetime"),
}
DUR_ALIASES = {"life": "lifetime", "lt": "lifetime", "forever": "lifetime", "unlimited": "lifetime",
               "infinite": "lifetime", "perm": "lifetime", "7day": "7d", "7days": "7d",
               "1month": "1m", "3months": "3m", "6months": "6m", "1year": "1y", "3years": "3y"}
DUR_HELP = "`7d` `1m` `3m` `6m` `1y` `3y` `lifetime`"


def parse_duration(text):
    t = (text or "").strip().lower().replace(" ", "")
    t = DUR_ALIASES.get(t, t)
    return t if t in DURATIONS else None


def extend_expiry(current, key):
    """New expiry timestamp after adding `key` (0 = Lifetime). Time stacks on top of any active time."""
    secs = DURATIONS[key][0]
    if secs == 0 or current == 0:
        return 0
    return max(time.time(), current or 0) + secs


def fmt_expiry(exp):
    return "♾️ Lifetime" if not exp else f"<t:{int(exp)}:F> (<t:{int(exp)}:R>)"


def guild_premium(gid):
    """Is this SERVER premium? (premium belongs to the server, not to a user)"""
    exp = DATA["premium_guilds"].get(str(gid))
    if exp is None:
        return False
    if exp == 0 or time.time() < exp:
        return True
    DATA["premium_guilds"].pop(str(gid), None)  # expired
    save_data()
    return False


def np_active(uid):
    """No-prefix access: a timed/lifetime grant from the owner (np command)."""
    if uid not in DATA["noprefix"]:
        return False
    exp = DATA["np_exp"].get(str(uid))
    if not exp or time.time() < exp:
        return True
    DATA["noprefix"].remove(uid)  # expired
    DATA["np_exp"].pop(str(uid), None)
    save_data()
    return False


# --------------------------------------------------------------------------- #
#  Premium server profile: bpfp / bbanner / bbio / bnameplate / bdeco
#  (the bot's OWN profile inside ONE server, set through Discord's official per-server profile API)
# --------------------------------------------------------------------------- #
PREMIUM_ONLY = {"bpfp", "bbanner", "bbio", "bnameplate", "bdeco"}  # commands only PREMIUM servers can use
BPROFILE_DIR = Path(__file__).with_name("server_profiles")
MAX_IMG = 8 * 1024 * 1024

DECO_PRESETS = {  # colours of the ring around the avatar (blended around the circle)
    "neon": [(0, 255, 240), (255, 0, 200), (120, 80, 255)],
    "gold": [(255, 215, 0), (255, 245, 160), (200, 140, 0)],
    "rainbow": [(255, 0, 0), (255, 200, 0), (0, 220, 60), (0, 150, 255), (170, 0, 255)],
    "fire": [(255, 60, 0), (255, 170, 0), (255, 230, 90)],
    "ice": [(160, 230, 255), (255, 255, 255), (80, 150, 255)],
    "sakura": [(255, 150, 200), (255, 220, 235), (255, 100, 160)],
    "toxic": [(80, 255, 60), (200, 255, 0), (0, 200, 120)],
    "purple": [(150, 0, 255), (220, 120, 255), (90, 0, 200)],
}


def make_custom_deco_png(src_bytes, overlay_bytes):
    """Avatar (circle, ~80% of the canvas, like a Discord decoration) + your transparent PNG frame on top."""
    from PIL import Image, ImageDraw, ImageOps
    S = 512
    img = ImageOps.fit(Image.open(io.BytesIO(src_bytes)).convert("RGBA"), (S, S))
    r = int(S * 0.8) // 2
    av = img.resize((r * 2, r * 2))
    m = Image.new("L", av.size, 0)
    ImageDraw.Draw(m).ellipse((0, 0, av.size[0] - 1, av.size[1] - 1), fill=255)
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    out.paste(av, (S // 2 - r, S // 2 - r), m)
    ov = Image.open(io.BytesIO(overlay_bytes)).convert("RGBA").resize((S, S))  # first frame if animated
    out.alpha_composite(ov)
    buf = io.BytesIO()
    out.save(buf, "PNG")
    return buf.getvalue()


def make_deco_png(src_bytes, preset):
    """Avatar + a glowing gradient ring (blocking: run in an executor). Returns PNG bytes."""
    from PIL import Image, ImageDraw, ImageFilter, ImageOps
    S = 512
    stops = DECO_PRESETS[preset]
    n = len(stops)
    img = ImageOps.fit(Image.open(io.BytesIO(src_bytes)).convert("RGBA"), (S, S))  # first frame if animated
    ring_out, ring_w = S // 2 - 14, 26
    inner_r = ring_out - ring_w - 6
    grad = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    px, c = grad.load(), S / 2
    for y in range(S):
        for x in range(S):
            t = (math.atan2(y - c, x - c) / (2 * math.pi)) % 1.0 * n
            i, f = int(t) % n, t - int(t)
            a, b = stops[i], stops[(i + 1) % n]
            px[x, y] = (int(a[0] + (b[0] - a[0]) * f), int(a[1] + (b[1] - a[1]) * f), int(a[2] + (b[2] - a[2]) * f), 255)
    ring = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(ring)
    d.ellipse((c - ring_out, c - ring_out, c + ring_out, c + ring_out), fill=255)
    d.ellipse((c - ring_out + ring_w, c - ring_out + ring_w, c + ring_out - ring_w, c + ring_out - ring_w), fill=0)
    glow = ring.filter(ImageFilter.GaussianBlur(11)).point(lambda v: min(255, int(v * 1.6)))
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    out.paste(grad, (0, 0), glow)
    out.paste(grad, (0, 0), ring)
    av = img.resize((inner_r * 2, inner_r * 2))
    m = Image.new("L", av.size, 0)
    ImageDraw.Draw(m).ellipse((0, 0, av.size[0] - 1, av.size[1] - 1), fill=255)
    out.paste(av, (int(c - inner_r), int(c - inner_r)), m)
    buf = io.BytesIO()
    out.save(buf, "PNG")
    return buf.getvalue()


def _shift(upper, lower, digit=None):
    t = {}
    for i in range(26):
        t[chr(65 + i)] = chr(upper + i)
        t[chr(97 + i)] = chr(lower + i)
    if digit:
        for i in range(10):
            t[str(i)] = chr(digit + i)
    return t


_BUBBLE = _shift(0x24B6, 0x24D0)
_BUBBLE.update({"0": "⓪", **{str(i): chr(0x2460 + i - 1) for i in range(1, 10)}})
_SMALL = dict(zip("abcdefghijklmnopqrstuvwxyz", "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀsᴛᴜᴠᴡxʏᴢ"))
NAME_FONTS = {
    "bold": _shift(0x1D5D4, 0x1D5EE, 0x1D7EC), "script": _shift(0x1D4D0, 0x1D4EA), "gothic": _shift(0x1D56C, 0x1D586),
    "italic": _shift(0x1D63C, 0x1D656), "mono": _shift(0x1D670, 0x1D68A, 0x1D7F6),
    "wide": _shift(0xFF21, 0xFF41, 0xFF10), "bubble": _BUBBLE, "small": _SMALL,
}
# style -> (font, left, right)
NAME_STYLES = {
    "neon": ("script", "✦ ", " ✦"), "glow": ("bold", "⚡ ", " ⚡"), "royal": ("gothic", "👑 ", ""),
    "cute": ("small", "♡ ", " ♡"), "star": ("bold", "★ ", " ★"), "fire": ("bold", "🔥 ", " 🔥"),
    **{k: (k, "", "") for k in NAME_FONTS},
}


def style_name(style, text):
    font, left, right = NAME_STYLES[style]
    tbl = NAME_FONTS[font]
    return left + "".join(tbl.get(ch, ch) for ch in text) + right


async def bot_avatar_png():
    return await bot.user.display_avatar.replace(size=512, format="png").read()


def bprofile(guild, create=True):
    gid = str(guild.id)
    if create:
        return DATA["bprofile"].setdefault(gid, {"pfp": None, "deco": None, "set": []})
    return DATA["bprofile"].get(gid)


async def apply_bot_avatar(guild):
    """Set the bot's avatar in THIS server from: custom picture (bpfp) + decoration (bdeco)."""
    pf = bprofile(guild)
    path = BPROFILE_DIR / pf["pfp"] if pf.get("pfp") else None
    raw = path.read_bytes() if path and path.exists() else None
    if pf.get("deco"):
        raw = raw or await bot_avatar_png()
        if pf["deco"] == "custom":
            ov = BPROFILE_DIR / (pf.get("deco_file") or "")
            if not pf.get("deco_file") or not ov.exists():
                pf["deco"] = None
                raise ValueError("Your custom decoration file is missing. Send it again with `bdeco custom`.")
            await guild.me.edit(avatar=await run_blocking(make_custom_deco_png, raw, ov.read_bytes()))
        else:
            await guild.me.edit(avatar=await run_blocking(make_deco_png, raw, pf["deco"]))
    elif raw:
        await guild.me.edit(avatar=raw)
    else:
        await guild.me.edit(avatar=None)
    mark = pf.setdefault("set", [])
    want = bool(pf.get("deco") or raw)
    if want and "avatar" not in mark:
        mark.append("avatar")
    if not want and "avatar" in mark:
        mark.remove("avatar")
    save_data()


async def reset_server_profile(guild):
    """Premium ended: put the bot's profile in this server back to normal."""
    pf = DATA["bprofile"].pop(str(guild.id), None)
    if not pf:
        return
    kw = {}
    if "avatar" in pf.get("set", []):
        kw["avatar"] = None
    if "banner" in pf.get("set", []):
        kw["banner"] = None
    if "bio" in pf.get("set", []):
        kw["bio"] = None
    if "nick" in pf.get("set", []):
        kw["nick"] = None
    for f in list(BPROFILE_DIR.glob(f"{guild.id}_pfp.*")) + list(BPROFILE_DIR.glob(f"{guild.id}_deco.*")):
        try:
            f.unlink()
        except OSError:
            pass
    save_data()
    if kw:
        await guild.me.edit(**kw)


def make_code():
    alpha = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    while True:
        c = "AURA-" + "-".join("".join(secrets.choice(alpha) for _ in range(4)) for _ in range(3))
        if c not in DATA["codes"] and c not in DATA["codes_used"]:
            return c


# --------------------------------------------------------------------------- #
#  Helpers
# --------------------------------------------------------------------------- #
def emb(desc=None, title=None):
    return discord.Embed(title=title, description=desc, color=COLOR)


async def safe_send(channel, **kw):
    """Send a message; does not crash on permission/network errors (returns None)"""
    if channel is None:
        return None
    try:
        return await channel.send(**kw)
    except discord.HTTPException as e:
        print("[send]", e)
        return None


def fmt_time(s):
    s = int(s or 0)
    h, r = divmod(s, 3600)
    m, sec = divmod(r, 60)
    return f"{h}:{m:02}:{sec:02}" if h else f"{m}:{sec:02}"


def parse_time(text: str) -> Optional[int]:
    text = text.strip().lower()
    if re.fullmatch(r"\d+", text):
        return int(text)
    if ":" in text:
        parts = text.split(":")
        if all(p.isdigit() for p in parts) and len(parts) <= 3:
            secs = 0
            for p in parts:
                secs = secs * 60 + int(p)
            return secs
        return None
    m = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", text)
    if m and any(m.groups()):
        h, mi, s = (int(x) if x else 0 for x in m.groups())
        return h * 3600 + mi * 60 + s
    return None


def guild_prefix(guild):
    return DATA["prefixes"].get(str(guild.id), PREFIX) if guild else PREFIX


def px(ctx):
    """Prefix as the user has to type it (a space follows letter-based prefixes)"""
    p = guild_prefix(ctx.guild)
    return p + " " if p[-1:].isalnum() else p


DJ_COMMANDS = {"skip", "forceskip", "skipto", "stop", "clearqueue", "remove", "move", "seek", "forward", "rewind",
               "replay", "volume", "loop", "shuffle", "filter", "speed", "autoplay", "leave", "forcefix",
               "previous", "247", "leavecleanup", "sleep"}


def dj_allowed(member, guild, vc=None):
    """If a DJ role is set, only DJ / Manage Server / owner (or the only person in the VC) can control playback"""
    rid = DATA["dj"].get(str(guild.id))
    if not rid or member.id in OWNER_IDS:
        return True
    if member.guild_permissions.manage_guild or any(r.id == rid for r in member.roles):
        return True
    if vc and [m for m in vc.channel.members if not m.bot] == [member]:
        return True
    return False


def health_lines():
    try:
        node = active_node()
        ok = node.status == wavelink.NodeStatus.CONNECTED
    except Exception:
        node, ok = None, False
    ver = getattr(wavelink, "__version__", "?")
    on_backup = bool(node is not None and node.identifier != "main")
    return [
        f"{'✅' if ok else '❌'} Lavalink node ({'BACKUP ' + node.identifier + ' (main is down/unstable)' if on_backup else LAVALINK_URI})"
        + ("" if ok else "  → start Lavalink and check LAVALINK_URI / LAVALINK_PASSWORD in .env"),
        f"ℹ️ Search: {LAVALINK_SEARCH}" + (f" (fallback {LAVALINK_FALLBACK})" if LAVALINK_FALLBACK else "")
        + f" • wavelink {ver} • discord.py {discord.__version__}",
    ]


def progress_bar(pos, total, size=16):
    if not total:
        return "🔴 LIVE"
    filled = int(size * min(pos / total, 1))
    return "▬" * filled + "●" + "▬" * (size - filled)


async def run_blocking(fn, *args):
    return await asyncio.get_running_loop().run_in_executor(None, functools.partial(fn, *args))


# --------------------------------------------------------------------------- #
#  Lavalink: player class, search and track objects
# --------------------------------------------------------------------------- #
class MusicError(Exception):
    pass


class LavaPlayer(wavelink.Player):
    """wavelink Player + the small discord.py-style helpers the rest of this bot uses"""

    def __init__(self, client=MISSING, channel=MISSING, **kw):
        if "nodes" not in kw:  # every player lives on the node the bot is using right now (main, or the auto backup)
            try:
                kw["nodes"] = [active_node()]
            except Exception:
                pass
        super().__init__(client, channel, **kw)

    def is_playing(self):
        return bool(self.playing and not self.paused)

    def is_paused(self):
        return bool(self.paused and self.current is not None)

    async def _dispatch_voice_update(self) -> None:
        """FIX (join/leave loop): wavelink's default disconnects the bot from the VC on the FIRST error
        from Lavalink. Retry a few times first and only leave if it keeps failing."""
        assert self.guild is not None
        data = self._voice_state["voice"]
        session_id, token, endpoint = data.get("session_id"), data.get("token"), data.get("endpoint")
        channel_id = self._voice_state.get("channel_id")
        if not session_id or not token or not endpoint:
            return
        request = {"voice": {"sessionId": session_id, "token": token, "endpoint": endpoint, "channelId": channel_id}}
        last = None
        for delay in (0, 1.5, 4):
            if delay:
                await asyncio.sleep(delay)
            try:
                await self.node._update_player(self.guild.id, data=request)
            except Exception as e:
                last = e
                continue
            self._connected = True
            self._connection_event.set()
            return
        print(f"[voice] Lavalink rejected the voice update for guild {self.guild.id} 3x: {repr(last)[:200]}")
        await self.disconnect()


async def vc_connect(channel):
    """Join a voice channel with the Lavalink player"""
    try:
        active_node()
    except wavelink.InvalidNodeException:
        raise MusicError("The music server (Lavalink) is offline. Owner: run the `doctor` command.")
    return await channel.connect(cls=LavaPlayer, self_deaf=True)


_REJOIN = {}  # guild_id -> {"fails", "last", "since", "lock"}


async def safe_rejoin(guild, ch):
    """FIX (join/leave loop): the ONLY place that auto-rejoins a VC. One attempt at a time per server,
    exponential backoff (10s, 20s, 40s ... max 10 min) if the bot keeps dropping, and stale voice state cleanup."""
    st = _REJOIN.setdefault(guild.id, {"fails": 0, "last": 0.0, "since": 0.0, "lock": asyncio.Lock()})
    if st["lock"].locked():
        return False
    async with st["lock"]:
        vc = guild.voice_client
        if vc is not None and vc.channel and vc.channel.id == ch.id and getattr(vc, "connected", True):
            return True  # already fine
        now = time.monotonic()
        if st["since"]:  # it was connected before and dropped again: flapping if that was quick
            st["fails"] = st["fails"] + 1 if now - st["since"] < 90 else 0
            st["since"] = 0.0
        if st["fails"] and now - st["last"] < min(10 * 2 ** (st["fails"] - 1), 600):
            return False
        st["last"] = now
        try:
            if vc is not None and not getattr(vc, "connected", True):
                try:
                    await vc.disconnect()  # stale player object
                except Exception:
                    pass
                await asyncio.sleep(1.5)
            elif vc is None and guild.me and guild.me.voice:
                try:
                    await guild.change_voice_state(channel=None)  # Discord still thinks we are in a VC
                except Exception:
                    pass
                await asyncio.sleep(1.5)
            vc = guild.voice_client
            if vc is None:
                await vc_connect(ch)
            elif vc.channel.id != ch.id:
                await vc.move_to(ch)
            st["since"] = time.monotonic()
            return True
        except Exception as e:
            st["fails"] += 1
            print(f"[rejoin] {guild.id} failed (#{st['fails']}), backing off:", repr(e)[:150])
            return False


def _node(identifier):
    try:
        return wavelink.Pool.get_node(identifier)
    except Exception:
        return None


def node_ok(n):
    return n is not None and n.status == wavelink.NodeStatus.CONNECTED


def active_node():
    """The node the bot uses: your main Lavalink (.env) - or the automatic backup while main is down/unstable"""
    n = _node(LL["active"])
    if node_ok(n):
        return n
    n = _node("main")
    if node_ok(n):
        return n
    return wavelink.Pool.get_node()  # best connected node (raises InvalidNodeException if there is none)


def lavalink_connected():
    try:
        return node_ok(active_node())
    except Exception:
        return False


# --------------------------------------------------------------------------- #
#  AUTO LAVALINK: your main Lavalink (.env) is always used first. If it goes down or its sound quality gets bad
#  (slow, overloaded, dropped audio frames) the bot tests free public Lavalink servers + your own backups, joins the
#  best one, moves the playing songs over (same position) and goes back to your main when it is healthy again.
#   .env:  AUTO_LAVALINK=1                     (0 = off)
#          BACKUP_LAVALINK=http://host:2333|password,https://host2|password2   (YOUR OWN backups, tried first)
#          AUTO_LAVALINK_LISTS=<url>,<url>     (JSON lists of public nodes; default: lavalink-list-api.pages.dev)
#   Owner: !lavalink | auto on/off | check | find | main
# --------------------------------------------------------------------------- #
LL = {"active": "main", "bad": 0, "good": 0, "fbad": 0, "busy": False, "next_try": 0.0, "since": 0.0,
      "main": ("?", [], 0.0), "cands": [], "log": deque(maxlen=15)}
LL_LISTS = [u.strip() for u in os.getenv("AUTO_LAVALINK_LISTS", "https://lavalink-list-api.pages.dev/nodes.json").split(",") if u.strip()]
LL_BACKUPS = []
for _e in os.getenv("BACKUP_LAVALINK", "").split(","):
    if _e.strip():
        _uri, _, _pw = _e.strip().partition("|")
        LL_BACKUPS.append({"uri": _uri.strip().rstrip("/"), "password": _pw.strip() or "youshallnotpass", "trusted": True})
LL_PROBE_QUERY = "lofi hip hop radio"
LL_MAX_CANDIDATES, LL_PROBE_CONCURRENCY = 40, 8


def ll_log(msg):
    print("[lavalink]", msg)
    LL["log"].append(f"<t:{int(time.time())}:T> {msg}")


def ll_judge(stats, ms):
    """Quality of a node from its /v4/stats + answer time -> (penalty, problems). Lower penalty = better."""
    stats = stats if isinstance(stats, dict) else {}
    cpu = stats.get("cpu") or {}
    load = float(cpu.get("systemLoad") or 0)
    fs = stats.get("frameStats") or {}
    sent, nulled, deficit = fs.get("sent") or 0, fs.get("nulled") or 0, max(0, fs.get("deficit") or 0)
    ratio = (abs(nulled) + deficit) / max(1, sent + deficit) if fs else 0.0
    problems = []
    if ms > 2000:
        problems.append(f"slow ({int(ms)} ms)")
    if load > 0.9:
        problems.append(f"CPU overloaded ({int(load * 100)}%)")
    if ratio > 0.08:
        problems.append(f"dropping audio frames ({int(ratio * 100)}%)")
    return ms + load * 200 + ratio * 3000 + (stats.get("playingPlayers") or 0) * 0.5, problems


async def ll_health(node):
    """('ok' | 'bad' | 'down', problems) for a connected wavelink node"""
    if not node_ok(node):
        return "down", ["not connected"]
    t0 = time.monotonic()
    try:
        stats = await asyncio.wait_for(node.send("GET", path="/v4/stats"), 6)
    except Exception:
        return "bad", ["the server does not answer"]
    _, problems = ll_judge(stats, (time.monotonic() - t0) * 1000)
    return ("bad" if problems else "ok"), problems


async def _public_host(host):
    """Never probe private / local addresses that came from an outside list (protects your own network)"""
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, None)
        return bool(infos) and all(ipaddress.ip_address(i[4][0]).is_global for i in infos)
    except Exception:
        return False


async def ll_candidates():
    """Own backups first, then public nodes from the online lists (shuffled, de-duplicated)"""
    out, seen = list(LL_BACKUPS), {c["uri"] for c in LL_BACKUPS}
    pub = []
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as sess:
            for url in LL_LISTS:
                try:
                    async with sess.get(url) as r:
                        if r.status != 200:
                            continue
                        data = json.loads((await r.content.read(1_000_000)).decode("utf-8", "replace"))
                except Exception as e:
                    ll_log(f"could not read node list {url}: {repr(e)[:80]}")
                    continue
                for e in data if isinstance(data, list) else []:
                    if not isinstance(e, dict):
                        continue
                    if str(e.get("version") or e.get("restVersion") or "v4").lower() not in ("v4", "4"):
                        continue
                    host, port = str(e.get("host") or "").strip(), e.get("port")
                    if not host or not port:
                        continue
                    uri = f"{'https' if e.get('secure') else 'http'}://{host}:{port}"
                    if uri in seen:
                        continue
                    seen.add(uri)
                    pub.append({"uri": uri, "password": str(e.get("password") or "youshallnotpass"), "trusted": False, "host": host})
    except Exception as e:
        ll_log(f"node lists failed: {repr(e)[:80]}")
    random.shuffle(pub)
    return out + pub[:LL_MAX_CANDIDATES]


async def ll_probe(sess, c):
    """Test one candidate: does it answer, can it SEARCH songs, how fast / loaded is it? -> result dict or None"""
    if not c.get("trusted") and not await _public_host(c.get("host") or c["uri"].split("//")[1].split(":")[0]):
        return None
    hdr = {"Authorization": c["password"]}
    try:
        t0 = time.monotonic()
        async with sess.get(c["uri"] + "/v4/info", headers=hdr) as r:
            if r.status != 200:
                return None
            info = await r.json(content_type=None)
        ms = (time.monotonic() - t0) * 1000
        async with sess.get(c["uri"] + "/v4/stats", headers=hdr) as r:
            stats = await r.json(content_type=None) if r.status == 200 else {}
        extra = 0
        found = False
        for i, src in enumerate([x for x in (LAVALINK_SEARCH, LAVALINK_FALLBACK) if x]):
            t1 = time.monotonic()
            async with sess.get(c["uri"] + "/v4/loadtracks", headers=hdr, params={"identifier": f"{src}:{LL_PROBE_QUERY}"}) as r:
                data = await r.json(content_type=None) if r.status == 200 else {}
            if data.get("loadType") == "search" and data.get("data"):
                extra = (time.monotonic() - t1) * 500 + (400 if i else 0)  # slow search / only the fallback source works = worse
                found = True
                break
        if not found:
            return None  # a node that cannot find songs is useless
        pen, problems = ll_judge(stats, ms)
        if problems:
            return None
        ver = ((info or {}).get("version") or {}).get("semver", "?")
        return {**c, "pen": pen + extra, "ms": int(ms), "ver": ver, "players": (stats or {}).get("players", 0)}
    except Exception:
        return None


async def ll_find_best(exclude=()):
    """Probe all candidates in parallel -> list of working nodes, best first"""
    cands = [c for c in await ll_candidates() if c["uri"] not in exclude]
    if not cands:
        return []
    gate = asyncio.Semaphore(LL_PROBE_CONCURRENCY)

    async def one(sess, c):
        async with gate:
            return await ll_probe(sess, c)
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=7)) as sess:
        try:
            res = await asyncio.wait_for(asyncio.gather(*(one(sess, c) for c in cands)), 45)
        except asyncio.TimeoutError:
            res = []
    good = sorted((r for r in res if r), key=lambda r: (not r.get("trusted"), r["pen"]))  # your own backups win, then by quality
    LL["cands"] = good[:3]
    ll_log(f"tested {len(cands)} servers: {len(good)} usable")
    return good


async def ll_eject_autos(keep=None):
    for n in list(wavelink.Pool.nodes.values()):
        if n.identifier.startswith("auto-") and n.identifier != keep:
            try:
                await n.close(eject=True)
            except Exception as e:
                print("[lavalink] eject failed:", repr(e)[:100])


async def ll_migrate(announce):
    """Move every voice player that sits on another node to the active one (reconnect + same song position)"""
    music = bot.get_cog("Music")
    if music is None:
        return
    target = active_node()
    for vc in list(bot.voice_clients):
        if not isinstance(vc, LavaPlayer) or vc.guild is None or vc.node is target:
            continue
        guild = vc.guild
        p = music.players.get(guild.id) or music.get_player(guild)
        try:
            await music.reconnect_resume(guild, p)
            if announce and p.current and not DATA["autofix"]["quiet"]:
                await safe_send(p.channel, embed=emb(announce), delete_after=30)
        except Exception as e:
            ll_log(f"{guild.name}: could not move the player: {repr(e)[:80]}")
        await asyncio.sleep(1.5)  # one by one, so Discord does not rate limit us


async def ll_failover(reason, exclude_active=True):
    """Find the best working backup node, switch to it and move the players"""
    if LL["busy"]:
        return False
    LL["busy"] = True
    try:
        skip = set()
        cur = _node(LL["active"])
        if exclude_active and cur is not None and LL["active"] != "main":
            skip.add(str(cur.uri).rstrip("/"))
        ll_log(f"{reason} -> looking for a better Lavalink")
        for cand in await ll_find_best(skip):
            ident = f"auto-{int(time.time())}"
            node = wavelink.Node(identifier=ident, uri=cand["uri"], password=cand["password"], retries=2,
                                 inactive_player_timeout=None, inactive_channel_tokens=None)
            try:
                await wavelink.Pool.connect(nodes=[node], client=bot)
            except Exception as e:
                print("[lavalink] connect failed:", repr(e)[:100])
            if not node_ok(node):
                try:
                    await node.close(eject=True)
                except Exception:
                    pass
                continue
            old = LL["active"]
            LL["active"], LL["since"], LL["good"], LL["fbad"] = ident, time.time(), 0, 0
            ll_log(f"now using {'your backup' if cand.get('trusted') else 'public'} node {cand['uri']} ({cand['ms']} ms, Lavalink {cand['ver']})")
            await ll_migrate("🎛️ The music server was unstable, so I switched to a backup server. Music continues.")
            await ll_eject_autos(keep=ident)
            return True
        LL["next_try"] = time.time() + 120
        ll_log("no usable backup server found right now (will try again in 2 minutes)")
        return False
    finally:
        LL["busy"] = False


async def ll_switch_back(reason):
    if LL["busy"] or LL["active"] == "main":
        return
    LL["busy"] = True
    try:
        LL["active"], LL["bad"], LL["good"], LL["fbad"] = "main", 0, 0, 0
        ll_log(f"{reason} -> back on your main Lavalink")
        await ll_migrate("🎛️ Your main music server is healthy again, switched back. Music continues.")
        await ll_eject_autos()
    finally:
        LL["busy"] = False


@tasks.loop(seconds=30)
async def lavalink_quality_watch():
    if not DATA["lavalink_auto"]["on"] or LL["busy"]:
        return
    main = _node("main")
    status, problems = await ll_health(main)
    LL["main"] = (status, problems, time.time())
    if status == "ok":
        LL["bad"] = 0
        LL["good"] += 1
        if LL["active"] != "main" and LL["good"] >= 5 and time.time() - LL["since"] > 180:
            await ll_switch_back("main is healthy again")
            return
    else:
        LL["good"] = 0
        LL["bad"] += 1
        need = 2 if status == "down" else 3  # ~60 s down / ~90 s bad quality, so a short blip never triggers it
        if LL["active"] == "main" and LL["bad"] >= need and time.time() >= LL["next_try"]:
            if await ll_failover(f"main Lavalink is {status}: {', '.join(problems)}"):
                return
    if LL["active"] != "main":  # we are on a backup: make sure it is still good
        st, pr = await ll_health(_node(LL["active"]))
        LL["fbad"] = LL["fbad"] + 1 if st != "ok" else 0
        if LL["fbad"] >= 2 and time.time() >= LL["next_try"]:
            if node_ok(main) and status == "ok":
                await ll_switch_back("the backup server got worse")
            else:
                await ll_failover(f"backup server is {st}: {', '.join(pr)}")


async def lavalink_connect():
    """Register the Lavalink node (safe to call again: wavelink reconnects by itself once a node exists)"""
    try:
        wavelink.Pool.get_node("main")
        return
    except Exception:
        pass
    try:
        node = wavelink.Node(identifier="main", uri=LAVALINK_URI, password=LAVALINK_PASSWORD,
                             inactive_player_timeout=None, inactive_channel_tokens=None)  # the bot has its own idle/24-7 logic
        await wavelink.Pool.connect(nodes=[node], client=bot, cache_capacity=100)
    except Exception as e:
        print("[lavalink] connect failed (will retry):", repr(e)[:200])


async def wait_for_lavalink(timeout=20):
    for _ in range(int(timeout * 2)):
        if lavalink_connected():
            return True
        await asyncio.sleep(0.5)
    return lavalink_connected()


def friendly_err(e):
    if isinstance(e, MusicError):
        return str(e)
    if isinstance(e, wavelink.InvalidNodeException):
        return "The music server (Lavalink) is offline.\n💡 Owner: run the `doctor` command."
    return f"Could not load song: `{(str(e) or type(e).__name__)[:160]}`"


@dataclass
class Track:
    title: str
    webpage_url: str
    duration: Optional[int]
    thumbnail: Optional[str]
    uploader: str
    requester: Optional[discord.abc.User]
    playable: Optional[object] = None  # wavelink.Playable (resolved lazily for saved songs)

    @property
    def link(self):
        if self.webpage_url.startswith("http"):
            return f"[{self.title}]({self.webpage_url})"
        return f"**{self.title}**"


def make_track(pl, requester) -> Track:
    return Track(
        title=pl.title or "Unknown title",
        webpage_url=pl.uri or "",
        duration=None if pl.is_stream else max(0, int(pl.length or 0) // 1000) or None,
        thumbnail=pl.artwork,
        uploader=pl.author or "Unknown",
        requester=requester,
        playable=pl,
    )


async def lava_search(query):
    """Search text or look up a link through Lavalink. Returns list[Playable] or wavelink.Playlist (empty = nothing found)"""
    if URL_RE.match(query):
        sources = [None]
    else:
        sources = [x for x in (LAVALINK_SEARCH, LAVALINK_FALLBACK) if x]
    last = None
    node = active_node()
    for src in sources:
        try:
            res = await wavelink.Playable.search(query, source=src, node=node)
        except wavelink.InvalidNodeException:
            raise
        except Exception as e:
            last = e
            continue
        if res:
            return res
    if last:
        raise last
    return []


def _tracks_of(res):
    return list(res.tracks) if isinstance(res, wavelink.Playlist) else list(res)


async def fetch_tracks(query: str, requester):
    try:
        res = await lava_search(query)
    except Exception as e:
        raise MusicError(friendly_err(e))
    items = _tracks_of(res)
    if not items:
        raise MusicError("Nothing found.")
    if isinstance(res, wavelink.Playlist):
        return [make_track(t, requester) for t in items[:100]]
    return [make_track(items[0], requester)]


async def search_tracks(query: str, requester, n=5):
    try:
        res = await lava_search(query)
    except Exception as e:
        raise MusicError(friendly_err(e))
    return [make_track(t, requester) for t in _tracks_of(res)[:n]]


async def resolve_track(t: Track):
    """Make sure the track has a Lavalink playable (saved songs / liked songs / playlists only store text)"""
    if t.playable is not None:
        return
    url = t.webpage_url or ""
    m = re.match(r"^(?:yt|sc|ytm)search\d*:(.+)$", url)  # old saved entries
    if url.startswith("http"):
        query = url
    elif m:
        query = m.group(1)
    else:
        query = f"{t.uploader} - {t.title}" if t.uploader and t.uploader != "Unknown" else t.title
    try:
        res = await lava_search(query)
    except Exception as e:
        raise MusicError(friendly_err(e))
    items = _tracks_of(res)
    if not items:
        raise MusicError("No results found for this song.")
    pl = items[0]
    t.playable = pl
    if not url.startswith("http"):
        t.webpage_url = pl.uri or url
    if not t.duration and not pl.is_stream:
        t.duration = int(pl.length or 0) // 1000 or None
    t.thumbnail = t.thumbnail or pl.artwork


def build_filters(p):
    """Turn the player's filter + speed settings into a Lavalink Filters object"""
    f = wavelink.Filters()
    spec = p.filter_chain or {}
    ts = dict(spec.get("timescale") or {})
    if p.speed != 1.0:
        ts["speed"] = round(ts.get("speed", 1.0) * p.speed, 3)
    if ts:
        f.timescale.set(**ts)
    if spec.get("equalizer"):
        f.equalizer.set(bands=[{"band": b, "gain": g} for b, g in spec["equalizer"]])
    if spec.get("karaoke"):
        f.karaoke.set(**spec["karaoke"])
    if spec.get("rotation"):
        f.rotation.set(**spec["rotation"])
    if spec.get("vibrato"):
        f.vibrato.set(**spec["vibrato"])
    if spec.get("tremolo"):
        f.tremolo.set(**spec["tremolo"])
    return f


# --------------------------------------------------------------------------- #
#  Per-server player state
# --------------------------------------------------------------------------- #
class GuildPlayer:
    def __init__(self):
        self.queue = deque()
        self.history = []
        self.current: Optional[Track] = None
        self.loop = "off"  # off / track / queue
        self.volume = 1.0
        self.speed = 1.0
        self.autoplay = False
        self.token = 0
        self.base = 0.0
        self.started = 0.0
        self.paused_at = None
        self.paused_total = 0.0
        self.force_next = False
        self.channel = None
        self.sleep_task = None
        self.fspeed = 1.0
        self.filter_name = "off"
        self.filter_chain = ""
        self.votes = set()
        self.controller = None  # (message, view) of Now Playing
        self.fail_streak = 0
        self.idle_task = None
        self.auto_paused = False  # paused by the bot when the VC became empty
        self.play_tok = 0  # token of the song that is playing now (stale Lavalink events are ignored)
        self.last_error = None  # last Lavalink track exception message

    @property
    def position(self):
        if not self.current:
            return 0
        now = self.paused_at or time.monotonic()
        pos = self.base + (now - self.started - self.paused_total) * self.speed * self.fspeed
        if self.current.duration:
            pos = min(pos, self.current.duration)
        return max(0, pos)


MOODS = {
    "chill": "chill lofi relaxing songs",
    "happy": "happy upbeat feel good songs",
    "sad": "sad emotional songs",
    "party": "party dance hits",
    "workout": "workout gym motivation songs",
    "focus": "focus study instrumental music",
    "romantic": "romantic love songs",
    "sleep": "sleep calm soft music",
}


# --------------------------------------------------------------------------- #
#  Music cog
# --------------------------------------------------------------------------- #
class Music(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.players = {}

    async def cog_load(self):
        self.progress_loop.start()

    async def cog_unload(self):
        self.progress_loop.cancel()

    @tasks.loop(seconds=15)
    async def progress_loop(self):
        """Live update of the Now Playing progress bar (only while a song is playing)"""
        for gid, p in list(self.players.items()):
            try:
                if not p.controller or not p.current:
                    continue
                guild = self.bot.get_guild(gid)
                vc = guild.voice_client if guild else None
                if not vc or not vc.is_playing():
                    continue
                msg, _view = p.controller
                await msg.edit(embed=self.np_embed(p, "🎶 Now Playing"))
                await asyncio.sleep(0.3)
            except discord.NotFound:
                p.controller = None
            except Exception as e:
                print("[progress]", repr(e))

    @progress_loop.before_loop
    async def before_progress_loop(self):
        await self.bot.wait_until_ready()

    def cog_check(self, ctx):
        return ctx.guild is not None

    def get_player(self, guild) -> GuildPlayer:
        if guild.id not in self.players:
            self.players[guild.id] = GuildPlayer()
            self.players[guild.id].volume = DATA["defvol"].get(str(guild.id), 100) / 100
        return self.players[guild.id]

    async def voice_check(self, ctx, join=False) -> Optional[GuildPlayer]:
        if not ctx.author.voice or not ctx.author.voice.channel:
            await ctx.send(embed=emb("❌ Join a voice channel first."))
            return None
        vc = ctx.voice_client
        target = ctx.author.voice.channel
        if not vc:
            if not join:
                await ctx.send(embed=emb("❌ The bot is not in a voice channel."))
                return None
            try:
                await vc_connect(target)
            except Exception as e:
                await ctx.send(embed=emb(f"❌ {e}" if isinstance(e, MusicError) else f"❌ Could not join: `{e}`"))
                return None
        elif vc.channel != target and vc_home_id(ctx.guild):
            await ctx.send(embed=emb(f"❌ The bot stays in this server's home voice channel <#{vc_home_id(ctx.guild)}>. Join it there."))
            return None
        elif vc.channel != target:
            if join and not (vc.is_playing() or vc.is_paused()):
                await vc.move_to(target)
            else:
                await ctx.send(embed=emb("❌ Join my voice channel."))
                return None
        p = self.get_player(ctx.guild)
        p.channel = ctx.channel
        return p

    # ----- website / dashboard hooks --------------------------------------- #
    def web_state(self, guild):
        """Live player state for the dashboard (JSON-safe)"""
        p = self.players.get(guild.id)
        vc = guild.voice_client
        st = {"connected": bool(vc), "playing": bool(vc and vc.is_playing()), "paused": bool(vc and vc.is_paused()),
              "current": None, "queue": [], "queue_len": 0, "loop": "off", "volume": int(DATA["defvol"].get(str(guild.id), 100)),
              "filter": "off", "autoplay": False, "speed": 1.0, "history": 0, "stay": guild.id in DATA["stay"],
              "vc": vc.channel.name if vc else None, "vc_id": str(vc.channel.id) if vc else None}
        if p:
            st.update(loop=p.loop, volume=int(p.volume * 100), filter=p.filter_name, autoplay=p.autoplay,
                      speed=p.speed, history=len(p.history), queue_len=len(p.queue))
            if p.current:
                t = p.current
                st["current"] = {"title": t.title, "url": t.webpage_url if t.webpage_url.startswith("http") else None,
                                 "uploader": t.uploader, "duration": t.duration, "position": int(p.position), "thumb": t.thumbnail,
                                 "requester": getattr(t.requester, "display_name", None)}
            st["queue"] = [{"title": t.title, "duration": t.duration, "uploader": t.uploader} for t in list(p.queue)[:50]]
        return st

    def _web_text_channel(self, guild):
        """Channel for Now Playing / error messages: the music channel or request channel (otherwise no message)"""
        me = guild.me
        for key in ("musicch", "reqch"):
            cid = DATA[key].get(str(guild.id))
            ch = guild.get_channel(cid) if cid else None
            if ch is not None and me is not None and ch.permissions_for(me).send_messages:
                return ch
        return None

    async def _web_join(self, guild, member, vc_id=None):
        """(ok, message). Bring the bot into a voice channel: the chosen VC > the member's VC. If it is already in a VC, keep that one."""
        vc = guild.voice_client
        target = None
        if vc_id:
            ch = guild.get_channel(to_int(vc_id) or 0)
            if isinstance(ch, (discord.VoiceChannel, discord.StageChannel)):
                target = ch
        if target is None and member is not None and member.voice and member.voice.channel:
            target = member.voice.channel
        if vc is None:
            if target is None:
                return False, "Choose a voice channel (or join one on Discord first)."
            try:
                await vc_connect(target)
            except Exception as e:
                return False, (str(e) if isinstance(e, MusicError) else f"Could not join the VC: {str(e)[:120]}")
        elif target is not None and vc.channel != target:
            if vc.is_playing() or vc.is_paused():
                return False, f"The bot is currently playing in {vc.channel.name}. Stop it there first."
            await vc.move_to(target)
        p = self.get_player(guild)
        if p.channel is None:
            p.channel = self._web_text_channel(guild)
        return True, ""

    async def _web_enqueue(self, guild, member, tracks, play_next=False):
        p = self.get_player(guild)
        if member is not None:
            st = DATA["userstats"].setdefault(str(member.id), {"requests": 0})
            st["requests"] = st.get("requests", 0) + len(tracks)
            save_data()
        idle = not p.current
        if play_next and not idle:
            for t in reversed(tracks):
                p.queue.appendleft(t)
        else:
            for t in tracks:
                p.queue.append(t)
        if idle:
            p.current = p.queue.popleft()
            await self.start_track(guild, announce=True)

    async def web_play(self, guild, uid, query, vc_id=None, play_next=False):
        """Play or queue a song/link/playlist from the dashboard. (ok, message)"""
        query = (query or "").strip()
        if not query:
            return False, "Type a song name or link."
        if len(query) > 300:
            return False, "The query is too long (max 300 characters)."
        member = guild.get_member(uid)
        ok, msg = await self._web_join(guild, member, vc_id)
        if not ok:
            return False, msg
        try:
            tracks = await fetch_tracks(query, member or self.bot.user)
        except MusicError as e:
            return False, str(e)
        except Exception as e:
            return False, f"Search failed: {str(e)[:120]}"
        if not tracks:
            return False, "Nothing found."
        await self._web_enqueue(guild, member, tracks, play_next)
        t = tracks[0]
        more = f" (+{len(tracks) - 1} more)" if len(tracks) > 1 else ""
        return True, f"{'Play next' if play_next else 'Added'}: {t.title[:60]}{more}"

    async def web_library(self, guild, uid, kind, name=None, shuffle=False, vc_id=None):
        """Play your liked songs / a playlist from the dashboard. (ok, message)"""
        if kind == "liked":
            items, label = DATA["liked"].get(str(uid), []), "Liked songs"
        else:
            items, label = DATA["playlists"].get(str(uid), {}).get(name or "", []), name or "Playlist"
        if not items:
            return False, "There are no songs in this list."
        member = guild.get_member(uid)
        ok, msg = await self._web_join(guild, member, vc_id)
        if not ok:
            return False, msg
        tracks = [dict_to_track(d, member or self.bot.user) for d in items]
        if shuffle:
            random.shuffle(tracks)
        await self._web_enqueue(guild, member, tracks)
        return True, f"{label}: {len(tracks)} songs in the queue"

    async def seek_player(self, guild, p, seconds):
        """Jump inside the current song with Lavalink and re-base the position clock"""
        vc = guild.voice_client
        try:
            await vc.seek(int(seconds * 1000))
        except ValueError:
            raise MusicError("This track can't be seeked (live stream).")
        p.base = seconds
        p.started = time.monotonic()
        p.paused_total = 0.0
        p.paused_at = p.started if vc.is_paused() else None

    async def _web_seek(self, guild, p, seconds):
        vc = guild.voice_client
        seconds = max(0, float(seconds))
        if p.current.duration and seconds >= p.current.duration:
            p.force_next = True
            await vc.stop()
            return "Next song"
        await self.seek_player(guild, p, seconds)
        return f"Position {fmt_time(seconds)}"

    async def web_control(self, guild, action, value=None, uid=None):
        """Player control from the dashboard. (ok, message)"""
        if action == "join":
            ok, msg = await self._web_join(guild, guild.get_member(uid or 0), value)
            return (True, f"Joined {guild.voice_client.channel.name}") if ok else (False, msg)
        vc = guild.voice_client
        if not vc:
            return False, "The bot is not in a voice channel."
        p = self.get_player(guild)
        if action == "leave":
            p.token += 1
            if p.sleep_task:
                p.sleep_task.cancel()
            self.players.pop(guild.id, None)
            if p.idle_task:
                p.idle_task.cancel()
            await self.clear_controller(p)
            await vc.disconnect()
            return True, "Left the voice channel"
        if action == "pause":
            if not vc.is_playing():
                return False, "Nothing is playing."
            await vc.pause(True)
            p.paused_at = time.monotonic()
            return True, "Paused"
        if action == "resume":
            if not vc.is_paused():
                return False, "Nothing is paused."
            await vc.pause(False)
            if p.paused_at:
                p.paused_total += time.monotonic() - p.paused_at
                p.paused_at = None
            return True, "Resumed"
        if action == "skip":
            if not p.current:
                return False, "Nothing is playing."
            p.force_next = True
            await vc.stop()
            return True, "Skipped"
        if action == "previous":
            if not p.history:
                return False, "History is empty."
            prev = p.history.pop()
            if p.current:
                p.queue.appendleft(p.current)
            p.current = prev
            await self.start_track(guild, announce=True)
            return True, "Pichla song"
        if action == "stop":
            p.queue.clear()
            p.current = None
            p.token += 1
            await vc.stop()
            await self.clear_controller(p)
            self._schedule_idle(guild, p)
            return True, "Stopped"
        if action == "shuffle":
            if len(p.queue) < 2:
                return False, "Need 2+ songs to shuffle."
            items = list(p.queue)
            random.shuffle(items)
            p.queue = deque(items)
            return True, "Queue shuffle ho gayi"
        if action == "loop":
            modes = ["off", "track", "queue"]
            p.loop = value if value in modes else modes[(modes.index(p.loop) + 1) % 3]
            return True, f"Loop: {p.loop}"
        if action == "autoplay":
            p.autoplay = not p.autoplay
            return True, f"Autoplay: {'ON' if p.autoplay else 'OFF'}"
        if action == "volume":
            v = to_int(value)
            if v is None or not 0 <= v <= 200:
                return False, "Keep the volume between 0 and 200."
            p.volume = v / 100
            await vc.set_volume(int(p.volume * 100))
            return True, f"Volume {v}%"
        if action in ("seek", "forward", "rewind", "replay"):
            if not p.current:
                return False, "Nothing is playing."
            try:
                num = float(value) if value not in (None, "") else (10 if action in ("forward", "rewind") else 0)
            except (TypeError, ValueError):
                return False, "Invalid time."
            target = {"seek": num, "forward": p.position + num, "rewind": p.position - num, "replay": 0}[action]
            try:
                return True, await self._web_seek(guild, p, target)
            except MusicError as e:
                return False, str(e)
        if action == "speed":
            try:
                v = float(value)
            except (TypeError, ValueError):
                return False, "Invalid speed."
            if not 0.5 <= v <= 2.0:
                return False, "Keep the speed between 0.5 and 2.0."
            pos = p.position
            p.speed = round(v, 2)
            if p.current:
                await self.restart_here(guild, p, pos)
            return True, f"Speed {p.speed}x"
        if action == "filter":
            key = str(value or "").lower()
            if key in ("", "reset", "off", "clear", "none"):
                chain, fs, label = "", 1.0, "off"
            elif key in FILTERS:
                (chain, fs), label = FILTERS[key], key
            else:
                return False, "No such filter."
            pos = p.position
            p.filter_name, p.filter_chain, p.fspeed = label, chain, fs
            if p.current:
                await self.restart_here(guild, p, pos)
            return True, f"Filter: {label}"
        if action in ("remove", "skipto"):
            n = to_int(value)
            if n is None or not 1 <= n <= len(p.queue):
                return False, f"Enter a number between 1 and {len(p.queue)}."
            if action == "remove":
                t = p.queue[n - 1]
                del p.queue[n - 1]
                return True, f"Removed: {t.title[:50]}"
            for _ in range(n - 1):
                p.queue.popleft()
            p.force_next = True
            await vc.stop()
            return True, f"Jumped to song #{n}"
        if action == "clear":
            p.queue.clear()
            return True, "Queue clear"
        return False, "Unknown action."

    # ----- playback engine ------------------------------------------------- #
    async def _track_failed(self, guild, p, e):
        """A song could not be loaded/played: skip it. After 3 failures in a row the queue is cleared."""
        p.fail_streak += 1
        title = p.current.title if p.current else "This song"
        if p.fail_streak >= 3:
            p.queue.clear()
            p.current = None
            p.fail_streak = 0
            await self.clear_controller(p)
            await safe_send(p.channel, embed=emb(f"⚠️ 3 songs failed in a row, so the queue was cleared.\n{friendly_err(e)}\nOwner: run the `doctor` command."))
            return
        await safe_send(p.channel, embed=emb(f"⚠️ `{title}` could not be played, skipping it.\n{friendly_err(e)}"))
        p.force_next = True
        await self.advance(guild)

    async def start_track(self, guild, position=0.0, announce=False):
        p = self.get_player(guild)
        vc = guild.voice_client
        if not vc or not p.current:
            return
        try:
            await resolve_track(p.current)
        except Exception as e:
            await self._track_failed(guild, p, e)
            return
        if p.idle_task:
            p.idle_task.cancel()
            p.idle_task = None
        p.token += 1
        p.play_tok = p.token
        p.last_error = None
        try:
            await vc.play(p.current.playable, start=int(position * 1000), volume=int(p.volume * 100),
                          filters=build_filters(p), paused=False, replace=True, add_history=False)
        except Exception as e:
            p.current = None
            if p.channel:
                await safe_send(p.channel, embed=emb(f"❌ Play error: {friendly_err(e)}"))
            return
        p.base = position
        p.started = time.monotonic()
        p.paused_at = None
        p.paused_total = 0.0
        p.votes.clear()
        p.fail_streak = 0
        p.auto_paused = False
        if vc.channel and not [m for m in vc.channel.members if not m.bot]:
            await vc.pause(True)  # nobody in the VC: auto-resume as soon as a member joins
            p.paused_at = time.monotonic()
            p.auto_paused = True
        if p.queue:
            asyncio.create_task(self._prefetch(p.queue[0]))
        if position == 0:
            plays = DATA["plays"].setdefault(str(guild.id), {})
            ent = plays.setdefault(p.current.webpage_url, {"title": p.current.title, "count": 0})
            ent["count"] += 1
            gs = DATA["gstats"].setdefault(str(guild.id), {"plays": 0, "days": {}})
            gs["plays"] += 1
            day = time.strftime("%Y-%m-%d")
            gs["days"][day] = gs["days"].get(day, 0) + 1
            if len(gs["days"]) > 60:
                for old_day in sorted(gs["days"])[:-45]:
                    gs["days"].pop(old_day, None)
            if len(plays) > 1000:  # keep data.json small: keep only the top 500
                DATA["plays"][str(guild.id)] = dict(sorted(plays.items(), key=lambda kv: kv[1]["count"], reverse=True)[:500])
            save_data()
        if announce:
            await self.announce(p)

    # ----- Lavalink events ------------------------------------------------- #
    @commands.Cog.listener()
    async def on_wavelink_node_ready(self, payload):
        node = getattr(payload, "node", None)
        clog("Lavalink", f"Node {getattr(node, 'identifier', 'main')} connected ({LAVALINK_URI})")

    @commands.Cog.listener()
    async def on_wavelink_websocket_closed(self, payload):
        """Discord closed the voice connection. Log the code (so the real cause is visible) and recover from stale sessions."""
        guild = getattr(payload.player, "guild", None)
        gid = guild.id if guild else "?"
        print(f"[voice] Discord voice closed guild={gid} code={payload.code} by_remote={payload.by_remote} reason={str(payload.reason)[:80]!r}")
        if payload.code == 4017:
            print("[voice] 4017 = DAVE encryption required -> update Lavalink to 4.2.0+ (docker pull ghcr.io/lavalink-devs/lavalink:4)")
            return
        vc = guild.voice_client if guild else None
        if payload.code in (4006, 4009, 4015) and vc and vc.channel:  # session invalid / timed out / voice server crashed
            fixes = self.__dict__.setdefault("_ws_fix", {})
            now = time.monotonic()
            if now - fixes.get(guild.id, 0) < 15:
                return
            fixes[guild.id] = now
            await asyncio.sleep(1)
            try:
                await guild.change_voice_state(channel=vc.channel, self_deaf=True)  # ask Discord for a fresh voice session
            except Exception as e:
                print("[voice] re-sync failed:", repr(e)[:120])

    @commands.Cog.listener()
    async def on_wavelink_track_exception(self, payload):
        guild = getattr(payload.player, "guild", None)
        p = self.players.get(guild.id) if guild else None
        exc = getattr(payload, "exception", None)
        if p:
            p.last_error = (exc.get("message") if isinstance(exc, dict) else str(exc)) or "Lavalink could not play this track"

    @commands.Cog.listener()
    async def on_wavelink_track_stuck(self, payload):
        guild = getattr(payload.player, "guild", None)
        p = self.players.get(guild.id) if guild else None
        if p and p.current and p.play_tok == p.token and guild.voice_client:
            await safe_send(p.channel, embed=emb(f"⚠️ `{p.current.title}` got stuck, skipping it."))
            p.force_next = True
            await guild.voice_client.stop()  # -> "stopped" event -> advance()

    @commands.Cog.listener()
    async def on_wavelink_track_end(self, payload):
        guild = getattr(payload.player, "guild", None)
        if guild is None:
            return
        reason = str(getattr(payload, "reason", "") or "").lower()
        if reason in ("replaced", "cleanup"):
            return
        p = self.players.get(guild.id)
        if not p or not p.current or p.play_tok != p.token or not guild.voice_client:
            return  # stale event (stop / leave / a newer song already started)
        if reason == "loadfailed":
            err, p.last_error = p.last_error or "Lavalink could not load this track", None
            await self._track_failed(guild, p, MusicError(err))
            return
        await self.advance(guild)

    def _schedule_idle(self, guild, p, delay=300):
        """Leave the VC after 5 min of silence (not in 24/7 mode)"""
        if p.idle_task:
            p.idle_task.cancel()
        p.idle_task = asyncio.create_task(self._idle_leave(guild, p, delay))

    async def _idle_leave(self, guild, p, delay):
        try:
            await asyncio.sleep(delay)
        except asyncio.CancelledError:
            return
        vc = guild.voice_client
        if not vc or p.current or guild.id in DATA["stay"]:
            return
        self.players.pop(guild.id, None)
        p.token += 1
        await safe_send(p.channel, embed=emb("💤 Nothing has been playing for a while, leaving the voice channel."))
        await vc.disconnect()

    async def _prefetch(self, track):
        """Pre-resolve the next song to reduce the gap"""
        try:
            await resolve_track(track)
        except Exception:
            pass

    async def advance(self, guild):
        p = self.get_player(guild)
        if not guild.voice_client:
            return
        prev = p.current
        if prev and p.loop == "track" and not p.force_next:
            await self.start_track(guild)
            return
        p.force_next = False
        if prev:
            p.history.append(prev)
            p.history = p.history[-50:]
            if p.loop == "queue":
                p.queue.append(prev)
        if p.queue:
            p.current = p.queue.popleft()
        elif p.autoplay and prev:
            p.current = await self.autoplay_pick(prev, p)
        else:
            p.current = None
        if not p.current:
            p.base = 0
            await self.clear_controller(p)
            await safe_send(p.channel, embed=emb("✅ Queue finished. `play` a new song."))
            self._schedule_idle(guild, p)
            return
        await self.start_track(guild, announce=True)

    async def announce(self, p):
        """Send the Now Playing message + control buttons (remove the old one)"""
        if not p.channel or not p.current:
            return
        if p.channel.guild.id in DATA["noannounce"]:
            return
        await self.clear_controller(p)
        view = PlayerView(self, p.channel.guild, p)
        msg = await safe_send(p.channel, embed=self.np_embed(p, "🎶 Now Playing"), view=view)
        if msg is not None:  # send failed (permission), so don't set the controller
            p.controller = (msg, view)

    async def clear_controller(self, p):
        if p and p.controller:
            msg, view = p.controller
            p.controller = None
            view.stop()
            try:
                await msg.delete()
            except discord.HTTPException:
                pass

    def queue_embed(self, p, page=1):
        per = 10
        pages = max(1, -(-len(p.queue) // per))
        page = min(max(page, 1), pages)
        desc = ""
        if p.current:
            desc += f"**Now:** {p.current.link}\n\n"
        for i, t in enumerate(list(p.queue)[(page - 1) * per: page * per], (page - 1) * per + 1):
            desc += f"`{i}.` {t.link} `[{fmt_time(t.duration) if t.duration else 'LIVE'}]`\n"
        total = sum((t.duration or 0) for t in p.queue)
        e = emb(desc or "The queue is empty.", "📜 Queue")
        e.set_footer(text=f"Page {page}/{pages} • {len(p.queue)} songs • {fmt_time(total)} total")
        return e, pages, page

    async def autoplay_pick(self, prev, p):
        import re as _re
        def _norm(s: str) -> str:
            s = (s or "").lower()
            s = _re.sub(r"[\(\[\{][^\)\]\}]*[\)\]\}]", " ", s)
            s = _re.sub(r"[^a-z0-9 ]+", " ", s)
            return " ".join(s.split())

        def _is_variant(title: str, blocked_titles: set[str]) -> bool:
            tl = (title or "").lower()
            bad_words = ("slowed", "reverb", "sped up", "speed up", "nightcore", "8d audio", "8d ", "bass boosted", "chipmunk", "pitch")
            if any(w in tl for w in bad_words):
                return True
            nt = _norm(title)
            if not nt or nt in blocked_titles:
                return True
            nt_words = set(nt.split())
            for bt in blocked_titles:
                bt_words = set(bt.split())
                if bt_words and len(nt_words & bt_words) / max(1, min(len(nt_words), len(bt_words))) >= 0.7:
                    return True
            return False

        seen_urls = {t.webpage_url for t in p.history} | {prev.webpage_url}
        blocked_titles = {_norm(t.title) for t in p.history if _norm(t.title)}
        if _norm(prev.title):
            blocked_titles.add(_norm(prev.title))

        artist = (prev.uploader or "").replace(" - Topic", "").replace("VEVO", "").strip()
        queries = [f"{artist} best songs", f"{artist} playlist mix"] if artist else [f"{prev.title} radio mix"]
        for q in queries:
            try:
                results = await search_tracks(q, self.bot.user, 10)
            except MusicError:
                continue
            for t in results:
                if t.webpage_url in seen_urls:
                    continue
                if _is_variant(t.title, blocked_titles):
                    continue
                return t
        return None

    def np_embed(self, p, title="🎶 Now Playing"):
        t = p.current
        e = emb(f"{t.link}\n`{t.uploader}`", title)
        e.add_field(name="Duration", value=fmt_time(t.duration) if t.duration else "LIVE")
        e.add_field(name="Requested by", value=t.requester.mention if t.requester else "Autoplay / Resumed")
        e.add_field(name="Loop", value=p.loop)
        e.add_field(name="Volume", value=f"{int(p.volume * 100)}%")
        e.add_field(
            name="Progress",
            value=f"`{fmt_time(p.position)}` {progress_bar(p.position, t.duration)} `{fmt_time(t.duration) if t.duration else 'LIVE'}`",
            inline=False,
        )
        if t.thumbnail:
            e.set_thumbnail(url=t.thumbnail)
        return e

    async def add_tracks(self, ctx, p, tracks):
        idle = not p.current
        if ctx.author:
            st = DATA["userstats"].setdefault(str(ctx.author.id), {"requests": 0})
            st["requests"] = st.get("requests", 0) + len(tracks)
            save_data()
        for t in tracks:
            p.queue.append(t)
        if idle:
            first = p.queue.popleft()
            p.current = first
            await self.start_track(ctx.guild, announce=True)
            if len(tracks) > 1:
                await ctx.send(embed=emb(f"➕ {len(tracks) - 1} more songs added to the queue."))
            elif ctx.interaction:
                await ctx.send(embed=emb(f"▶️ Playing: {first.link}"))
        elif len(tracks) == 1:
            await ctx.send(embed=emb(f"➕ Added to the queue (#{len(p.queue)}): {tracks[0].link}"))
        else:
            await ctx.send(embed=emb(f"➕ {len(tracks)} songs added to the queue."))

    # ----- commands -------------------------------------------------------- #
    @commands.hybrid_command(name="play", aliases=["p"])
    async def play(self, ctx, *, query: str = None):
        """Play a song or playlist: play <name or link>"""
        if query is None:
            if ctx.voice_client and ctx.voice_client.is_paused():
                return await ctx.invoke(self.resume)
            return await ctx.send(embed=emb(f"Use: `{px(ctx)}play <song name or link>`"))
        async with ctx.typing():
            p = await self.voice_check(ctx, join=True)
            if not p:
                return
            try:
                tracks = await fetch_tracks(query, ctx.author)
            except MusicError as e:
                return await ctx.send(embed=emb(f"❌ {e}"))
        await self.add_tracks(ctx, p, tracks)

    try:
        @play.autocomplete("query")
        async def play_autocomplete(self, interaction: discord.Interaction, current: str):
            """Search suggestions for /play"""
            key = current.strip().lower()
            if len(key) < 2 or URL_RE.match(key):
                return []
            if key in AC_CACHE:
                return AC_CACHE[key]
            try:
                res = await asyncio.wait_for(wavelink.Playable.search(current, source=LAVALINK_SEARCH, node=active_node()), 2.4)
            except Exception:
                return []
            out = []
            for e in _tracks_of(res):
                if e and e.title:
                    out.append(app_commands.Choice(name=e.title[:100], value=e.title[:100]))
            out = out[:5]
            if len(AC_CACHE) > 200:
                AC_CACHE.clear()
            AC_CACHE[key] = out
            return out
    except Exception as _e:  # autocomplete is optional, the bot keeps working without it
        print("[autocomplete] setup skip:", _e)

    @commands.hybrid_command(name="search")
    async def search(self, ctx, *, query: str):
        """Show the top 5 results, pick a song from the dropdown"""
        p = await self.voice_check(ctx, join=True)
        if not p:
            return
        async with ctx.typing():
            try:
                results = await search_tracks(query, ctx.author, 5)
            except MusicError as e:
                return await ctx.send(embed=emb(f"❌ {e}"))
        if not results:
            return await ctx.send(embed=emb("❌ Nothing found."))
        lines = [f"`{i}.` {t.link} `[{fmt_time(t.duration) if t.duration else 'LIVE'}]`" for i, t in enumerate(results, 1)]
        view = SearchView(self, ctx, p, results)
        view.message = await ctx.send(embed=emb("\n".join(lines) + "\n\nPick a song from the dropdown below (45 sec).", "🔎 Search results"), view=view)

    @commands.hybrid_command(name="join", aliases=["j", "connect"])
    async def join(self, ctx):
        """Summon the bot to your voice channel"""
        p = await self.voice_check(ctx, join=True)
        if p:
            await ctx.send(embed=emb(f"✅ Joined **{ctx.voice_client.channel.name}**"))

    @commands.hybrid_command(name="leave", aliases=["dc", "disconnect"])
    async def leave(self, ctx):
        """Leave the voice channel"""
        p = await self.voice_check(ctx)
        if not p:
            return
        p.token += 1
        if p.sleep_task:
            p.sleep_task.cancel()
        self.players.pop(ctx.guild.id, None)
        if p.idle_task:
            p.idle_task.cancel()
        await self.clear_controller(p)
        await ctx.voice_client.disconnect()
        await ctx.send(embed=emb("👋 Left the voice channel."))

    @commands.hybrid_command(name="pause")
    async def pause(self, ctx):
        """Pause the music"""
        p = await self.voice_check(ctx)
        if not p:
            return
        vc = ctx.voice_client
        if not vc.is_playing():
            return await ctx.send(embed=emb("❌ Nothing is playing."))
        await vc.pause(True)
        p.paused_at = time.monotonic()
        p.auto_paused = False
        await ctx.send(embed=emb("⏸️ Paused."))

    @commands.hybrid_command(name="resume", aliases=["unpause"])
    async def resume(self, ctx):
        """Resume the paused music"""
        p = await self.voice_check(ctx)
        if not p:
            return
        vc = ctx.voice_client
        if not vc.is_paused():
            return await ctx.send(embed=emb("❌ Nothing is paused."))
        await vc.pause(False)
        if p.paused_at:
            p.paused_total += time.monotonic() - p.paused_at
            p.paused_at = None
        await ctx.send(embed=emb("▶️ Resumed."))

    @commands.hybrid_command(name="skip", aliases=["s", "next"])
    async def skip(self, ctx):
        """Skip the current song"""
        p = await self.voice_check(ctx)
        if not p:
            return
        if not p.current:
            return await ctx.send(embed=emb("❌ Nothing is playing."))
        p.force_next = True
        await ctx.voice_client.stop()
        await ctx.send(embed=emb("⏭️ Skipped."))

    @commands.command(name="forceskip", aliases=["fs"])
    @commands.has_guild_permissions(manage_guild=True)
    async def forceskip(self, ctx):
        """Skip for users with Manage Server permission"""
        await ctx.invoke(self.skip)

    @commands.command(name="skipto", aliases=["st", "jump"])
    async def skipto(self, ctx, number: int):
        """Jump to a song number in the queue"""
        p = await self.voice_check(ctx)
        if not p:
            return
        if not 1 <= number <= len(p.queue):
            return await ctx.send(embed=emb(f"❌ Enter a number between 1 and {len(p.queue)}."))
        for _ in range(number - 1):
            p.queue.popleft()
        p.force_next = True
        await ctx.voice_client.stop()
        await ctx.send(embed=emb(f"⏭️ Jumped to song #{number}."))

    @commands.hybrid_command(name="previous", aliases=["prev", "back"])
    async def previous(self, ctx):
        """Play the previous song again"""
        p = await self.voice_check(ctx)
        if not p:
            return
        if not p.history:
            return await ctx.send(embed=emb("❌ History is empty."))
        prev = p.history.pop()
        if p.current:
            p.queue.appendleft(p.current)
        p.current = prev
        await self.start_track(ctx.guild, announce=True)
        if ctx.interaction:
            await ctx.send(embed=emb("⏮️ Pichla song."))

    @commands.hybrid_command(name="stop")
    async def stop(self, ctx):
        """Clear the queue and stop the music"""
        p = await self.voice_check(ctx)
        if not p:
            return
        p.queue.clear()
        p.current = None
        p.token += 1
        await ctx.voice_client.stop()
        await self.clear_controller(p)
        self._schedule_idle(ctx.guild, p)
        await ctx.send(embed=emb("⏹️ Stopped and queue cleared."))

    @commands.hybrid_command(name="queue", aliases=["q"])
    async def queue(self, ctx, page: int = 1):
        """View the queue (with pages)"""
        p = self.get_player(ctx.guild)
        if not p.current and not p.queue:
            return await ctx.send(embed=emb("📭 The queue is empty."))
        e, pages, page = self.queue_embed(p, page)
        if pages > 1:
            view = QueueView(self, ctx.guild, ctx.author.id, page)
            view.message = await ctx.send(embed=e, view=view)
        else:
            await ctx.send(embed=e)

    @commands.hybrid_command(name="nowplaying", aliases=["now", "current"])
    async def nowplaying(self, ctx):
        """What is playing now (with progress bar)"""
        p = self.get_player(ctx.guild)
        if not p.current:
            return await ctx.send(embed=emb("❌ Nothing is playing."))
        await ctx.send(embed=self.np_embed(p))

    @commands.hybrid_command(name="volume", aliases=["vol", "v"])
    async def volume(self, ctx, level: int = None):
        """View or change the volume (0-200)"""
        p = self.get_player(ctx.guild)
        if level is None:
            return await ctx.send(embed=emb(f"🔊 Volume: **{int(p.volume * 100)}%**"))
        if not await self.voice_check(ctx):
            return
        if not 0 <= level <= 200:
            return await ctx.send(embed=emb("❌ Keep the volume between 0 and 200."))
        p.volume = level / 100
        await ctx.voice_client.set_volume(int(p.volume * 100))
        await ctx.send(embed=emb(f"🔊 Volume **{level}%** set."))

    @commands.hybrid_command(name="loop", aliases=["repeat"])
    async def loop(self, ctx, mode: str = None):
        """loop off | track | queue (cycles through modes if none is given)"""
        p = await self.voice_check(ctx)
        if not p:
            return
        modes = ["off", "track", "queue"]
        if mode and mode.lower() in modes + ["song", "all", "none"]:
            mode = {"song": "track", "all": "queue", "none": "off"}.get(mode.lower(), mode.lower())
        else:
            mode = modes[(modes.index(p.loop) + 1) % 3]
        p.loop = mode
        await ctx.send(embed=emb(f"🔁 Loop: **{mode}**"))

    @commands.hybrid_command(name="shuffle", aliases=["mix"])
    async def shuffle(self, ctx):
        """Shuffle the queue"""
        p = await self.voice_check(ctx)
        if not p:
            return
        if len(p.queue) < 2:
            return await ctx.send(embed=emb("❌ You need 2+ songs in the queue to shuffle."))
        items = list(p.queue)
        random.shuffle(items)
        p.queue = deque(items)
        await ctx.send(embed=emb("🔀 Queue shuffle ho gayi."))

    @commands.hybrid_command(name="clearqueue", aliases=["cq", "clear"])
    async def clearqueue(self, ctx):
        """Clear the entire queue"""
        p = await self.voice_check(ctx)
        if not p:
            return
        n = len(p.queue)
        p.queue.clear()
        await ctx.send(embed=emb(f"🧹 {n} songs removed."))

    @commands.command(name="remove", aliases=["rm"])
    async def remove(self, ctx, number: int):
        p = await self.voice_check(ctx)
        if not p:
            return
        if not 1 <= number <= len(p.queue):
            return await ctx.send(embed=emb(f"❌ Enter a number between 1 and {len(p.queue)}."))
        items = list(p.queue)
        t = items.pop(number - 1)
        p.queue = deque(items)
        await ctx.send(embed=emb(f"🗑️ Removed: {t.link}"))

    @commands.command(name="move", aliases=["mv"])
    async def move(self, ctx, source: int, target: int):
        """Move a song from one position to another: move <from> <to>"""
        p = await self.voice_check(ctx)
        if not p:
            return
        n = len(p.queue)
        if not (1 <= source <= n and 1 <= target <= n):
            return await ctx.send(embed=emb(f"❌ Enter positions between 1 and {n}."))
        items = list(p.queue)
        t = items.pop(source - 1)
        items.insert(target - 1, t)
        p.queue = deque(items)
        await ctx.send(embed=emb(f"↕️ {t.link} is now at #{target}."))

    async def _seek_to(self, ctx, p, seconds):
        if not p.current:
            return await ctx.send(embed=emb("❌ Nothing is playing."))
        seconds = max(0, seconds)
        if p.current.duration and seconds >= p.current.duration:
            p.force_next = True
            await ctx.voice_client.stop()
            return await ctx.send(embed=emb("⏭️ The seek position was past the end of the song, so it skipped to the next one."))
        try:
            await self.seek_player(ctx.guild, p, seconds)
        except MusicError as e:
            return await ctx.send(embed=emb(f"❌ {e}"))
        await ctx.send(embed=emb(f"⏩ Position: `{fmt_time(seconds)}`"))

    @commands.hybrid_command(name="seek")
    async def seek(self, ctx, *, position: str):
        """seek 1:30 / 90 / 1m30s"""
        p = await self.voice_check(ctx)
        if not p:
            return
        secs = parse_time(position)
        if secs is None:
            return await ctx.send(embed=emb("❌ Invalid time. Example: `1:30`, `90`, `1m30s`"))
        await self._seek_to(ctx, p, secs)

    @commands.command(name="forward", aliases=["fwd"])
    async def forward(self, ctx, seconds: int = 10):
        p = await self.voice_check(ctx)
        if p:
            await self._seek_to(ctx, p, p.position + seconds)

    @commands.command(name="rewind", aliases=["rw"])
    async def rewind(self, ctx, seconds: int = 10):
        p = await self.voice_check(ctx)
        if p:
            await self._seek_to(ctx, p, p.position - seconds)

    @commands.command(name="replay", aliases=["rp"])
    async def replay(self, ctx):
        """Restart the current song"""
        p = await self.voice_check(ctx)
        if p:
            await self._seek_to(ctx, p, 0)

    @commands.hybrid_command(name="history", aliases=["h"])
    async def history(self, ctx):
        """Recently played songs"""
        p = self.get_player(ctx.guild)
        if not p.history:
            return await ctx.send(embed=emb("📭 History is empty."))
        lines = [f"`{i}.` {t.link}" for i, t in enumerate(reversed(p.history[-10:]), 1)]
        await ctx.send(embed=emb("\n".join(lines), "🕘 Recently played"))

    @commands.hybrid_command(name="autoplay", aliases=["ap"])
    async def autoplay(self, ctx):
        """Autoplay similar songs when the queue ends"""
        p = await self.voice_check(ctx)
        if not p:
            return
        p.autoplay = not p.autoplay
        await ctx.send(embed=emb(f"♾️ Autoplay: **{'ON' if p.autoplay else 'OFF'}**"))

    @commands.hybrid_command(name="speed")
    async def speed(self, ctx, value: float):
        """Speed 0.5 to 2.0 (1.0 is normal)"""
        p = await self.voice_check(ctx)
        if not p:
            return
        if not 0.5 <= value <= 2.0:
            return await ctx.send(embed=emb("❌ Keep the speed between 0.5 and 2.0."))
        pos = p.position
        p.speed = value
        if p.current:
            await self.restart_here(ctx.guild, p, pos)
        await ctx.send(embed=emb(f"⚡ Speed: **{value}x**"))

    @commands.command(name="sleep", aliases=["sleeptimer"])
    async def sleep(self, ctx, minutes: str):
        """sleep <minutes> or sleep off"""
        p = await self.voice_check(ctx)
        if not p:
            return
        if p.sleep_task:
            p.sleep_task.cancel()
            p.sleep_task = None
        if minutes.lower() in ("off", "cancel", "0"):
            return await ctx.send(embed=emb("😴 Sleep timer band."))
        if not minutes.isdigit():
            return await ctx.send(embed=emb("❌ Give the minutes as a number. Example: `sleep 30`"))
        mins = int(minutes)

        async def timer():
            await asyncio.sleep(mins * 60)
            gp = self.players.pop(ctx.guild.id, None)
            if gp:
                gp.token += 1
            if ctx.guild.voice_client:
                await ctx.guild.voice_client.disconnect()
            await ctx.send(embed=emb("😴 Sleep timer finished, music stopped."))

        p.sleep_task = asyncio.create_task(timer())
        await ctx.send(embed=emb(f"😴 **{mins} min** baad music band ho jayega."))

    @commands.command(name="grab", aliases=["save"])
    async def grab(self, ctx):
        """Send the current song's link by DM"""
        p = self.get_player(ctx.guild)
        if not p.current:
            return await ctx.send(embed=emb("❌ Nothing is playing."))
        try:
            await ctx.author.send(embed=self.np_embed(p, "💾 Saved song"))
            await ctx.send(embed=emb("📬 Check your DMs."))
        except discord.Forbidden:
            await ctx.send(embed=emb("❌ Your DMs are closed."))

    @commands.command(name="similar")
    async def similar(self, ctx):
        """Add 5 songs similar to the current song to the queue"""
        p = await self.voice_check(ctx, join=True)
        if not p:
            return
        if not p.current:
            return await ctx.send(embed=emb("❌ Play a song first."))
        async with ctx.typing():
            try:
                results = await search_tracks(f"{p.current.title} similar songs", ctx.author, 6)
            except MusicError as e:
                return await ctx.send(embed=emb(f"❌ {e}"))
        results = [t for t in results if t.webpage_url != p.current.webpage_url][:5]
        if not results:
            return await ctx.send(embed=emb("❌ No similar songs found."))
        await self.add_tracks(ctx, p, results)

    @commands.command(name="mood")
    async def mood(self, ctx, mood: str = None):
        """mood <chill|happy|sad|party|workout|focus|romantic|sleep>"""
        if not mood or mood.lower() not in MOODS:
            return await ctx.send(embed=emb("Moods: " + ", ".join(f"`{m}`" for m in MOODS)))
        p = await self.voice_check(ctx, join=True)
        if not p:
            return
        async with ctx.typing():
            try:
                results = await search_tracks(MOODS[mood.lower()], ctx.author, 8)
            except MusicError as e:
                return await ctx.send(embed=emb(f"❌ {e}"))
        if not results:
            return await ctx.send(embed=emb("❌ Nothing found."))
        await ctx.send(embed=emb(f"🎧 Adding **{mood.lower()}** mood songs..."))
        await self.add_tracks(ctx, p, results)

    @commands.command(name="artistradio", aliases=["ar"])
    async def artistradio(self, ctx, *, artist: str):
        """A mix of an artist's top songs"""
        p = await self.voice_check(ctx, join=True)
        if not p:
            return
        async with ctx.typing():
            try:
                results = await search_tracks(f"{artist} best songs", ctx.author, 10)
            except MusicError as e:
                return await ctx.send(embed=emb(f"❌ {e}"))
        if not results:
            return await ctx.send(embed=emb("❌ Nothing found."))
        random.shuffle(results)
        await ctx.send(embed=emb(f"📻 **{artist}** radio started."))
        await self.add_tracks(ctx, p, results)

    @commands.hybrid_command(name="lyrics", aliases=["ly"])
    async def lyrics(self, ctx, *, query: str = None):
        """lyrics or lyrics Artist - Title"""
        p = self.get_player(ctx.guild)
        text = query or (p.current.title if p.current else None)
        if not text:
            return await ctx.send(embed=emb(f"Use: `{px(ctx)}lyrics Artist - Title` (or play a song and omit the name)"))
        text = re.sub(r"[\(\[].*?[\)\]]", "", text)
        text = re.sub(r"(?i)\b(official|video|audio|lyrics?|hd|4k|mv)\b", "", text).strip()
        if " - " in text:
            artist, title = [x.strip() for x in text.split(" - ", 1)]
        elif p.current and not query:
            artist, title = p.current.uploader.replace(" - Topic", ""), text
        else:
            return await ctx.send(embed=emb("❌ Format: `lyrics Artist - Title`"))
        async with ctx.typing():
            try:
                async with aiohttp.ClientSession() as s:
                    async with s.get(
                        f"https://api.lyrics.ovh/v1/{quote(artist, safe='')}/{quote(title, safe='')}",
                        timeout=aiohttp.ClientTimeout(total=15),
                    ) as r:
                        data = await r.json() if r.status == 200 else {}
            except Exception:
                data = {}
        lyr = (data.get("lyrics") or "").strip()
        if not lyr:
            return await ctx.send(embed=emb(f"❌ Lyrics not found for **{artist} - {title}**. Try `lyrics Artist - Title`."))
        chunks = [lyr[i:i + 3900] for i in range(0, len(lyr), 3900)][:2]
        for i, c in enumerate(chunks):
            await ctx.send(embed=emb(c, f"📝 {artist} - {title}" if i == 0 else None))

    async def reconnect_resume(self, guild, p):
        """Leave and rejoin the voice channel, then continue the song from the same spot (used by forcefix + autofix)"""
        vc = guild.voice_client
        channel = vc.channel if vc and vc.channel else None
        if channel is None:  # no live connection: fall back to the 24/7 / home channel
            cid = DATA["vc_home"].get(str(guild.id)) or DATA["stay_vc"].get(str(guild.id))
            channel = guild.get_channel(int(cid)) if cid else None
        if channel is None:
            return False
        pos = p.position
        had = p.current is not None
        p.token += 1
        if vc:
            try:
                await asyncio.wait_for(vc.disconnect(force=True), 8)  # a dead node must not block us
            except Exception:
                try:
                    await guild.change_voice_state(channel=None)
                except Exception:
                    pass
        await asyncio.sleep(1.5)
        await vc_connect(channel)
        self.players[guild.id] = p  # the disconnect event removed the player; put it back
        if had:
            await self.start_track(guild, position=pos)
        return True

    @commands.command(name="forcefix", aliases=["fix"])
    async def forcefix(self, ctx):
        """Reconnect and resume from the same spot if the voice glitches"""
        p = await self.voice_check(ctx)
        if not p:
            return
        await self.reconnect_resume(ctx.guild, p)
        await ctx.send(embed=emb("🔧 Reconnected."))

    @commands.command(name="leavecleanup", aliases=["lc"])
    async def leavecleanup(self, ctx):
        """Remove queued songs of users who have left the VC"""
        p = await self.voice_check(ctx)
        if not p:
            return
        present = {m.id for m in ctx.voice_client.channel.members}
        before = len(p.queue)
        p.queue = deque(t for t in p.queue if t.requester is None or t.requester.id in present)
        await ctx.send(embed=emb(f"🧹 {before - len(p.queue)} songs removed."))

    # ----- extra music features -------------------------------------------- #
    async def restart_here(self, guild, p, pos):
        """Apply a changed filter/speed to the current song right now (Lavalink filters, no restart needed)"""
        vc = guild.voice_client
        if not vc or not p.current:
            return
        p.base = pos  # re-base the position clock, because the playback speed changes from here on
        p.started = time.monotonic()
        p.paused_total = 0.0
        p.paused_at = p.started if vc.is_paused() else None
        await vc.set_filters(build_filters(p))

    @commands.hybrid_command(name="playnext", aliases=["pn"])
    async def playnext(self, ctx, *, query: str):
        """Put a song at the front of the queue (plays next)"""
        async with ctx.typing():
            p = await self.voice_check(ctx, join=True)
            if not p:
                return
            try:
                tracks = await fetch_tracks(query, ctx.author)
            except MusicError as e:
                return await ctx.send(embed=emb(f"❌ {e}"))
        if not p.current:
            return await self.add_tracks(ctx, p, tracks)
        for t in reversed(tracks):
            p.queue.appendleft(t)
        if len(tracks) == 1:
            await ctx.send(embed=emb(f"⏭️ Agla song: {tracks[0].link}"))
        else:
            await ctx.send(embed=emb(f"⏭️ {len(tracks)} songs added to the front of the queue."))

    @commands.command(name="voteskip", aliases=["vs"])
    async def voteskip(self, ctx):
        """Vote to skip (more than half of the VC must agree)"""
        p = await self.voice_check(ctx)
        if not p:
            return
        if not p.current:
            return await ctx.send(embed=emb("❌ Nothing is playing."))
        listeners = {m.id for m in ctx.voice_client.channel.members if not m.bot}
        p.votes.add(ctx.author.id)
        need = len(listeners) // 2 + 1
        have = len(p.votes & listeners)
        if have >= need:
            p.votes.clear()
            p.force_next = True
            await ctx.voice_client.stop()
            return await ctx.send(embed=emb(f"⏭️ Vote pass ({have}/{need}) - skipped."))
        await ctx.send(embed=emb(f"🗳️ Vote counted: **{have}/{need}**"))

    @commands.command(name="247", aliases=["stay"])
    async def stay247(self, ctx):
        """24/7 mode: the bot won't leave even when alone in the VC"""
        if not (ctx.author.guild_permissions.manage_guild or await self.bot.is_owner(ctx.author)):
            return await ctx.send(embed=emb("❌ You need the **Manage Server** permission for 24/7 mode."))
        if vc_home_id(ctx.guild):
            return await ctx.send(embed=emb(f"🏠 A home voice channel (vcset) is set, so 24/7 is already ON. To turn it off, use `{px(ctx)}vcset off`."))
        p = await self.voice_check(ctx, join=True)
        if not p:
            return
        if ctx.guild.id in DATA["stay"]:
            DATA["stay"].remove(ctx.guild.id)
            DATA["stay_vc"].pop(str(ctx.guild.id), None)
            state = "OFF"
        else:
            DATA["stay"].append(ctx.guild.id)
            DATA["stay_vc"][str(ctx.guild.id)] = ctx.voice_client.channel.id
            state = "ON (comes back after a restart too)"
        save_data()
        await ctx.send(embed=emb(f"🕐 24/7 mode: **{state}**"))

    @commands.hybrid_command(name="top", aliases=["mostplayed", "leaderboard"])
    async def top(self, ctx):
        """Most played songs on this server"""
        plays = DATA["plays"].get(str(ctx.guild.id), {})
        ranked = sorted(plays.items(), key=lambda kv: kv[1]["count"], reverse=True)[:10]
        if not ranked:
            return await ctx.send(embed=emb("📭 No song has been played yet."))
        medals = ["🥇", "🥈", "🥉"]
        lines = [f"{medals[i] if i < 3 else f'`{i + 1}.`'} [{d['title']}]({u}) — **{d['count']}x**"
                 for i, (u, d) in enumerate(ranked)]
        await ctx.send(embed=emb("\n".join(lines), "🏆 Top played songs"))

    # ----- listeners ------------------------------------------------------- #
    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        guild = member.guild
        if member.id == self.bot.user.id:
            if before.channel and not after.channel:
                gp = self.players.pop(guild.id, None)
                if gp:
                    gp.token += 1
                    await self.clear_controller(gp)
                if vc_home_id(guild):
                    asyncio.create_task(self._home_return(guild))
            elif after.channel and before.channel != after.channel:
                hid = vc_home_id(guild)
                if hid and after.channel.id != hid:
                    asyncio.create_task(self._home_return(guild))
                await self._sync_pause(guild)
            return
        if member.bot:
            return
        vc = guild.voice_client
        if not vc or not vc.channel:
            return
        if before.channel != vc.channel and after.channel != vc.channel:
            return
        await self._sync_pause(guild)
        if before.channel == vc.channel and guild.id not in DATA["stay"] and not [m for m in vc.channel.members if not m.bot]:
            await asyncio.sleep(60)
            vc = guild.voice_client
            if vc and not [m for m in vc.channel.members if not m.bot]:
                gp = self.players.pop(guild.id, None)
                if gp:
                    gp.token += 1
                    await self.clear_controller(gp)
                    if gp.channel:
                        await safe_send(gp.channel, embed=emb("👋 Everyone left, leaving the voice channel."))
                await vc.disconnect()

    async def _sync_pause(self, guild):
        """No members in the VC (only the bot) -> song auto-pauses. A member joins -> auto-resumes."""
        vc = guild.voice_client
        if not vc or not vc.channel:
            return
        p = self.players.get(guild.id)
        humans = [m for m in vc.channel.members if not m.bot]
        if not humans:
            if vc.is_playing():
                await vc.pause(True)
                if p:
                    p.paused_at = time.monotonic()
                    p.auto_paused = True
        elif p and p.auto_paused:
            p.auto_paused = False
            if vc.is_paused():
                await vc.pause(False)
                if p.paused_at:
                    p.paused_total += time.monotonic() - p.paused_at
                    p.paused_at = None

    async def _home_return(self, guild):
        await asyncio.sleep(3)
        hid = vc_home_id(guild)
        if not hid:
            return
        ch = guild.get_channel(hid)
        if ch is None:
            vc_home_clear(guild)
            return
        await safe_rejoin(guild, ch)


# --------------------------------------------------------------------------- #
#  Owner cog
# --------------------------------------------------------------------------- #
class Owner(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_check(self, ctx):
        return await self.bot.is_owner(ctx.author)

    @commands.command(name="active")
    async def active(self, ctx):
        """Servers where music is currently playing"""
        music = self.bot.get_cog("Music")
        lines = []
        for gid, p in music.players.items():
            g = self.bot.get_guild(gid)
            if g and p.current:
                lines.append(f"**{g.name}** (`{gid}`) - {p.current.title}")
        await ctx.send(embed=emb("\n".join(lines) or "No active players.", f"🎵 Active players: {len(lines)}"))

    @commands.command(name="backup")
    async def backup(self, ctx):
        """Send the data.json (blacklist/noprefix/badges) file"""
        save_data()
        await ctx.send("💾 Backup:", file=discord.File(DATA_FILE))

    @commands.command(name="badge")
    async def badge(self, ctx, action: str = "list", user: discord.User = None, *, name: str = None):
        """badge add/remove/list [user] [name]"""
        action = action.lower()
        badges = DATA["badges"]
        if action == "list":
            if user:
                return await ctx.send(embed=emb(", ".join(badges.get(str(user.id), [])) or "No badges.", f"Badges: {user}"))
            lines = [f"<@{uid}>: {', '.join(b)}" for uid, b in badges.items() if b]
            return await ctx.send(embed=emb("\n".join(lines) or "Nobody has a badge.", "Badges"))
        if not user or not name:
            return await ctx.send(embed=emb(f"Use: `{px(ctx)}badge add/remove @user <badge name>`"))
        cur = badges.setdefault(str(user.id), [])
        if action == "add":
            if name not in cur:
                cur.append(name)
            save_data()
            await ctx.send(embed=emb(f"✅ {user.mention} received the badge **{name}**."))
        elif action == "remove":
            if name in cur:
                cur.remove(name)
            save_data()
            await ctx.send(embed=emb(f"✅ Removed the badge **{name}** from {user.mention}."))
        else:
            await ctx.send(embed=emb("Action: add / remove / list"))

    @commands.command(name="blacklist", aliases=["bl"])
    async def blacklist(self, ctx, action: str = "list", user: discord.User = None):
        """blacklist add/remove/list [user]"""
        action = action.lower()
        bl = DATA["blacklist"]
        if action == "list":
            return await ctx.send(embed=emb("\n".join(f"<@{u}> (`{u}`)" for u in bl) or "The blacklist is empty.", "🚫 Blacklist"))
        if not user:
            return await ctx.send(embed=emb(f"Use: `{px(ctx)}blacklist add/remove <user>`"))
        if action == "add":
            if user.id in OWNER_IDS:
                return await ctx.send(embed=emb("❌ You can't blacklist an owner."))
            if user.id not in bl:
                bl.append(user.id)
            save_data()
            await ctx.send(embed=emb(f"🚫 {user.mention} has been blacklisted."))
        elif action == "remove":
            if user.id in bl:
                bl.remove(user.id)
            save_data()
            await ctx.send(embed=emb(f"✅ {user.mention} has been removed from the blacklist."))
        else:
            await ctx.send(embed=emb("Action: add / remove / list"))

    @commands.command(name="branding")
    async def branding(self, ctx, what: str = None, *, value: str = None):
        """branding name <text> | avatar <url/attachment> | status <online/idle/dnd/invisible> | activity <playing/listening/watching> <text>"""
        what = (what or "").lower()
        try:
            if what == "name" and value:
                await self.bot.user.edit(username=value)
                return await ctx.send(embed=emb(f"✅ Name: **{value}**"))
            if what == "avatar":
                url = value or (ctx.message.attachments[0].url if ctx.message.attachments else None)
                if not url:
                    return await ctx.send(embed=emb("❌ Provide a URL or attach an image."))
                async with aiohttp.ClientSession() as s:
                    async with s.get(url) as r:
                        img = await r.read()
                await self.bot.user.edit(avatar=img)
                return await ctx.send(embed=emb("✅ Avatar changed."))
            if what == "status" and value:
                st = {"online": discord.Status.online, "idle": discord.Status.idle,
                      "dnd": discord.Status.dnd, "invisible": discord.Status.invisible}.get(value.lower())
                if not st:
                    return await ctx.send(embed=emb("Status: online / idle / dnd / invisible"))
                await self.bot.change_presence(status=st, activity=self.bot.activity)
                return await ctx.send(embed=emb(f"✅ Status: **{value.lower()}**"))
            if what == "activity" and value:
                kind, _, text = value.partition(" ")
                types = {"playing": discord.ActivityType.playing, "listening": discord.ActivityType.listening,
                         "watching": discord.ActivityType.watching}
                if kind.lower() not in types or not text:
                    return await ctx.send(embed=emb("Use: `branding activity <playing/listening/watching> <text>`"))
                await self.bot.change_presence(activity=discord.Activity(type=types[kind.lower()], name=text))
                return await ctx.send(embed=emb("✅ Activity set."))
        except discord.HTTPException as e:
            return await ctx.send(embed=emb(f"❌ Discord error: `{e}`"))
        await ctx.send(embed=emb("Use: `branding name|avatar|status|activity ...`"))

    @commands.command(name="getinv", aliases=["gi"])
    async def getinv(self, ctx, guild_id: int):
        """Create an invite for a server"""
        g = self.bot.get_guild(guild_id)
        if not g:
            return await ctx.send(embed=emb("❌ Server not found (the bot is not there)."))
        for ch in g.text_channels:
            if ch.permissions_for(g.me).create_instant_invite:
                try:
                    inv = await ch.create_invite(max_age=3600, max_uses=1)
                    return await ctx.send(embed=emb(f"🔗 **{g.name}**: {inv.url}"))
                except discord.HTTPException:
                    continue
        await ctx.send(embed=emb("❌ No permission to create an invite there."))

    @commands.command(name="leaveserver", aliases=["ls", "leaveguild"])
    async def leaveserver(self, ctx, guild_id: int):
        g = self.bot.get_guild(guild_id)
        if not g:
            return await ctx.send(embed=emb("❌ Server not found."))
        name = g.name
        await g.leave()
        await ctx.send(embed=emb(f"👋 Left **{name}**."))

    @commands.command(name="mutual")
    async def mutual(self, ctx, user: discord.User):
        """Servers in common with a user"""
        gs = [g for g in self.bot.guilds if g.get_member(user.id)]
        await ctx.send(embed=emb("\n".join(f"**{g.name}** (`{g.id}`)" for g in gs) or "No common servers.",
                                 f"Mutual servers: {user} ({len(gs)})"))

    @commands.command(name="node", aliases=["doctor", "diag"])
    async def node(self, ctx):
        """Lavalink music server health check"""
        music = self.bot.get_cog("Music")
        lines = health_lines()
        try:
            n = active_node()
            lines.append(f"🎛️ Lavalink node `{n.identifier}` • players: {len(n.players)}")
        except Exception:
            pass
        link = getattr(self.bot, "_link", None)
        lines.append(f"🖥️ Dashboard link: {link.status_line() if link else 'not started'}")
        lines.append(f"📡 Latency {round(self.bot.latency * 1000)} ms • Voice: {len(self.bot.voice_clients)} • Players: {len(music.players)}")
        await ctx.send(embed=emb("\n".join(lines), "🛰️ Music health check"))

    @commands.command(name="np", aliases=["nopaccess", "noprefix", "nop"])
    async def np(self, ctx, action: str = "list", user: discord.User = None, duration: str = None):
        """No-prefix access: np add <user> [7d/1m/3m/6m/1y/3y/lifetime] | np remove <user> | np check <user> | np list"""
        action = action.lower()
        npl = DATA["noprefix"]
        for u in list(npl):  # drop expired ones
            if u in npl:
                np_active(u)
        if action == "list":
            lines = [f"<@{u}> (`{u}`) — {fmt_expiry(DATA['np_exp'].get(str(u)))}" for u in npl]
            return await ctx.send(embed=emb("\n".join(lines) or "Nobody has no-prefix access.", "No-prefix users"))
        if not user or action not in ("add", "remove", "check"):
            return await ctx.send(embed=emb(f"Use: `{px(ctx)}np add <user> <duration>`\nDurations: {DUR_HELP}\n"
                                            f"`{px(ctx)}np remove <user>` • `{px(ctx)}np check <user>` • `{px(ctx)}np list`"))
        uid = str(user.id)
        if action == "add":
            key = parse_duration(duration) if duration else "lifetime"
            if key is None:
                return await ctx.send(embed=emb(f"❌ Invalid duration. Use: {DUR_HELP}"))
            if user.id in npl:
                new = extend_expiry(DATA["np_exp"].get(uid, 0), key)  # no entry = Lifetime
            else:
                npl.append(user.id)
                new = extend_expiry(time.time(), key) if key != "lifetime" else 0
            if new:
                DATA["np_exp"][uid] = new
            else:
                DATA["np_exp"].pop(uid, None)
            save_data()
            await ctx.send(embed=emb(f"✅ {user.mention} can run commands without a prefix.\n"
                                     f"**Added:** {DURATIONS[key][1]}\n**Ends:** {fmt_expiry(new)}"))
        elif action == "remove":
            if user.id in npl:
                npl.remove(user.id)
            DATA["np_exp"].pop(uid, None)
            save_data()
            await ctx.send(embed=emb(f"✅ Removed no-prefix access from {user.mention}."))
        else:  # check
            if np_active(user.id):
                msg = f"✅ {user.mention} has no-prefix access.\n**Ends:** {fmt_expiry(DATA['np_exp'].get(uid))}"
            else:
                msg = f"❌ {user.mention} has no no-prefix access."
            await ctx.send(embed=emb(msg))

    @commands.command(name="lavalink", aliases=["ll", "lavanode"])
    async def lavalink_cmd(self, ctx, what: str = None, value: str = None):
        """Main Lavalink + automatic backup: lavalink | auto on/off | check | find | main"""
        cfg = DATA["lavalink_auto"]
        w, v = (what or "").lower(), (value or "").lower()
        if w == "auto" and v in ("on", "off"):
            cfg["on"] = v == "on"
            save_data()
        elif w == "check":
            async with ctx.typing():
                st, pr = await ll_health(_node("main"))
                LL["main"] = (st, pr, time.time())
        elif w == "find":
            async with ctx.typing():
                ok = await ll_failover("forced by the owner", exclude_active=False)
            await ctx.send(embed=emb("✅ Switched to the best backup server." if ok else "❌ No usable backup server found right now."))
        elif w == "main":
            if LL["active"] == "main":
                await ctx.send(embed=emb("Already on the main Lavalink."))
            else:
                async with ctx.typing():
                    await ll_switch_back("forced by the owner")
        elif w:
            return await ctx.send(embed=emb(f"Use: `{px(ctx)}lavalink` • `auto on/off` • `check` • `find` • `main`"))
        st, pr, ts = LL["main"]
        icon = {"ok": "✅ healthy", "bad": "⚠️ unstable", "down": "❌ down", "?": "❔ not checked yet"}[st]
        try:
            act = active_node()
            act_line = "main" if act.identifier == "main" else f"BACKUP `{act.identifier}` ({str(act.uri)})"
        except Exception:
            act_line = "none connected"
        cands = "\n".join(f"• {c['uri']} — {c['ms']} ms, load pen. {int(c['pen'])}" + (" (your backup)" if c.get("trusted") else "") for c in LL["cands"]) or "—"
        log = "\n".join(LL["log"]) or "Nothing yet."
        await ctx.send(embed=emb(f"**Auto Lavalink:** {'✅ on' if cfg['on'] else '❌ off'}\n**Main** ({LAVALINK_URI}): {icon}"
                                 + (f" — {', '.join(pr)}" if pr else "") + f"\n**Using now:** {act_line}\n\n"
                                 f"**Best backups found last time**\n{cands}\n\n**Recent actions**\n{log}", "🎛️ Lavalink"))

    @commands.command(name="autofix", aliases=["af"])
    async def autofix(self, ctx, what: str = None, value: str = None):
        """Auto-repair of voice glitches: autofix | autofix on/off | autofix restart on/off | autofix quiet on/off"""
        cfg = DATA["autofix"]
        w, v = (what or "").lower(), (value or "").lower()
        yes = {"on": True, "off": False, "true": True, "false": False, "1": True, "0": False}
        if w in yes:
            cfg["on"] = yes[w]
        elif w in ("restart", "quiet") and v in yes:
            cfg[w] = yes[v]
        elif w:
            return await ctx.send(embed=emb(f"Use: `{px(ctx)}autofix` • `on/off` • `restart on/off` • `quiet on/off`"))
        if w:
            save_data()
        mark = lambda b: "✅ on" if b else "❌ off"
        log = "\n".join(_AF_LOG) or "Nothing had to be fixed yet."
        await ctx.send(embed=emb(f"**Auto-fix:** {mark(cfg['on'])}\n**Restart as last resort:** {mark(cfg['restart'])} (max once per hour)\n"
                                 f"**Quiet (no messages):** {mark(cfg['quiet'])}\n\n**Recent actions**\n{log}", "🔧 Auto-fix"))

    @commands.command(name="gencode", aliases=["gc", "generatecode"])
    async def gencode(self, ctx, duration: str = None, count: int = 1):
        """Generate premium redeem codes: gencode <7d/1m/3m/6m/1y/3y/lifetime> [how many, max 25]"""
        key = parse_duration(duration)
        if key is None:
            return await ctx.send(embed=emb(f"Use: `{px(ctx)}gencode <duration> [count]`\nDurations: {DUR_HELP}"))
        count = max(1, min(count, 25))
        codes = []
        for _ in range(count):
            c = make_code()
            DATA["codes"][c] = {"dur": key, "by": ctx.author.id, "at": int(time.time())}
            codes.append(c)
        save_data()
        body = "\n".join(f"`{c}`" for c in codes)
        e = emb(f"{body}\n\n**Duration:** {DURATIONS[key][1]}\nRedeem with `{px(ctx)}redeem <code>` (each code works once).",
                f"🎟️ {count} premium code{'s' if count > 1 else ''}")
        try:
            await ctx.author.send(embed=e)  # codes go to your DM, not the public channel
            if ctx.guild:
                await ctx.send(embed=emb(f"✅ {count} code(s) ({DURATIONS[key][1]}) sent to your DM."))
        except discord.HTTPException:
            await ctx.send(embed=e)
            await ctx.send(embed=emb("⚠️ Your DMs are closed, so the codes were posted here. Delete this message."), delete_after=20)

    @commands.command(name="codes", aliases=["listcodes"])
    async def codes(self, ctx):
        """List unused premium codes and how many were redeemed"""
        codes = DATA["codes"]
        if not codes:
            return await ctx.send(embed=emb(f"No unused codes. Redeemed so far: **{len(DATA['codes_used'])}**"))
        lines = [f"`{c}` — {DURATIONS.get(i['dur'], (0, i['dur']))[1]}" for c, i in list(codes.items())[:30]]
        more = f"\n…and {len(codes) - 30} more" if len(codes) > 30 else ""
        try:
            await ctx.author.send(embed=emb("\n".join(lines) + more, f"🎟️ Unused codes ({len(codes)})"))
            await ctx.send(embed=emb(f"✅ {len(codes)} unused code(s) sent to your DM. Redeemed so far: **{len(DATA['codes_used'])}**"))
        except discord.HTTPException:
            await ctx.send(embed=emb(f"⚠️ Open your DMs to see the codes. Unused: **{len(codes)}**"))

    @commands.command(name="premiumlist", aliases=["premiumservers"])
    async def premiumlist(self, ctx):
        """List premium servers"""
        lines = []
        for gid, exp in DATA["premium_guilds"].items():
            g = self.bot.get_guild(int(gid))
            lines.append(f"**{g.name if g else 'Unknown server'}** (`{gid}`) — {fmt_expiry(exp)}")
        await ctx.send(embed=emb("\n".join(lines) or "No premium servers.", f"💎 Premium servers ({len(lines)})"))

    @commands.command(name="premiumremove", aliases=["unpremium"])
    async def premiumremove(self, ctx, server_id: int = None):
        """Remove premium from a server: premiumremove <server id>"""
        sid = server_id or (ctx.guild.id if ctx.guild else None)
        if sid is None or DATA["premium_guilds"].pop(str(sid), None) is None:
            return await ctx.send(embed=emb("❌ That server is not premium."))
        save_data()
        g = self.bot.get_guild(sid)
        if g:
            try:
                await reset_server_profile(g)
            except Exception as e:
                print("[premium] profile reset failed:", repr(e)[:120])
        await ctx.send(embed=emb(f"✅ Premium removed from server `{sid}`."))

    @commands.command(name="delcode", aliases=["revokecode"])
    async def delcode(self, ctx, code: str = None):
        """Delete an unused premium code: delcode <code>"""
        code = (code or "").strip().upper()
        if code not in DATA["codes"]:
            return await ctx.send(embed=emb("❌ Unused code not found."))
        DATA["codes"].pop(code)
        save_data()
        await ctx.send(embed=emb("✅ Code deleted."))

    @commands.command(name="reload", aliases=["rd"])
    async def reload(self, ctx):
        """Reload data.json (blacklist, noprefix, badges)"""
        DATA.clear()
        DATA.update(load_data())
        await ctx.send(embed=emb("🔄 Data reloaded."))

    @commands.command(name="restart")
    async def restart(self, ctx):
        await ctx.send(embed=emb("🔁 Restarting... (the queue will resume afterwards)"))
        save_data()
        save_queues()
        os.execv(sys.executable, [sys.executable] + sys.argv)

    @commands.command(name="serverlist", aliases=["sl", "servers"])
    async def serverlist(self, ctx, page: int = 1):
        gs = sorted(self.bot.guilds, key=lambda g: g.member_count or 0, reverse=True)
        per = 15
        pages = max(1, -(-len(gs) // per))
        page = min(max(page, 1), pages)
        lines = [f"`{i}.` **{g.name}** (`{g.id}`) - {g.member_count} members"
                 for i, g in enumerate(gs[(page - 1) * per: page * per], (page - 1) * per + 1)]
        e = emb("\n".join(lines) or "No servers.", f"Servers ({len(gs)})")
        e.set_footer(text=f"Page {page}/{pages}")
        await ctx.send(embed=e)

    @commands.command(name="sync")
    async def sync_cmd(self, ctx):
        """Sync slash commands (/play etc.) to Discord"""
        try:
            synced = await self.bot.tree.sync()
        except discord.HTTPException as e:
            return await ctx.send(embed=emb(f"❌ Sync fail: `{e}`"))
        await ctx.send(embed=emb(f"🔄 **{len(synced)}** slash commands synced. They will show up on Discord in 1-2 min."))

    @commands.command(name="icons")
    async def icons_cmd(self, ctx, action: str = "sync"):
        """Your custom emojis: icons sync (reload + upload PNGs from icons/) | icons list (show names)"""
        action = action.lower()
        if action == "list":
            if not CUSTOM_ICONS:
                return await ctx.send(embed=emb("No custom emojis loaded yet. Run `icons sync`."))
            lines = [f"{v} `{k}`" for k, v in sorted(CUSTOM_ICONS.items())]
            for i in range(0, len(lines), 40):
                await ctx.send(embed=emb("\n".join(lines[i:i + 40]), "Your emojis (name used by the bot)" if i == 0 else None))
            return
        if action not in ("sync", "reset", "regen"):
            return await ctx.send(embed=emb("Use: `icons sync` or `icons list`"))
        msg = await ctx.send(embed=emb("⏳ Loading your emojis..."))
        n = await load_icons(self.bot, regen=(action == "regen"), reset=(action in ("reset", "regen")))
        await msg.edit(embed=emb(f"{icon('icons')} **{n}** custom icons ready." if n else "❌ Could not load your emojis (check the console)."))

    @commands.command(name="team")
    async def team(self, ctx):
        """List of bot owners"""
        ids = OWNER_IDS or {self.bot.owner_id} if (OWNER_IDS or self.bot.owner_id) else set()
        lines = []
        for uid in ids:
            try:
                u = await self.bot.fetch_user(uid)
                lines.append(f"{u.mention} - {u} (`{uid}`)")
            except discord.HTTPException:
                lines.append(f"`{uid}`")
        await ctx.send(embed=emb("\n".join(lines) or "No owner set.", "👑 Team"))


# --------------------------------------------------------------------------- #
#  Custom icons
#  The bot generates PNGs in the icons/ folder itself (using Pillow) and uploads them as Discord's
#  "application emojis". If you want your own PNGs, put them in icons/ as
#  <command>.png and run the owner command `icons reset`.
# --------------------------------------------------------------------------- #
CAT_ORDER = ["Music", "Filters", "Favourites", "Info", "Utility", "Fun", "Config", "Premium", "Owner"]

# --------------------------------------------------------------------------- #
#  Icons: ONLY your own emojis (Discord application emojis). No normal emojis.
#  Add your emojis in Discord Developer Portal > your app > Emojis, using the
#  names in ICON_SPEC below (e.g. `play`, `pause`, `skip`, `err`, `ok`).
#  A prefix like `au_` or `gv_` before the name also works (au_play = play).
#  You can also drop PNG files named <name>.png in the icons/ folder and the
#  bot uploads them for you. The bot never generates icons by itself.
# --------------------------------------------------------------------------- #
CUSTOM_ICONS = {}
ICON_PREFIXES = ("au_", "gv_", "icon_", "emoji_")
ICON_ALIASES = {
    "voldown": ("voldown", "volume_down", "volumedown", "vol_down", "volume"),
    "help_title": ("help_title", "info", "infofill", "userinfo"),
    "cat_music": ("cat_music", "music", "note"),
    "cat_filters": ("cat_filters", "filters", "filter", "equalizer", "waves"),
    "cat_favourites": ("cat_favourites", "favourites", "favorites", "like", "heart"),
    "cat_info": ("cat_info", "info", "userinfo"),
    "cat_utility": ("cat_utility", "utility", "utilities", "star"),
    "cat_config": ("cat_config", "config", "settings", "gear"),
    "cat_owner": ("cat_owner", "owner", "crown"),
    "cat_premium": ("cat_premium", "premium", "crown", "star"),
    "np": ("np", "nopaccess", "lock"),
    "redeem": ("redeem", "premium", "star"),
    "premium": ("premium", "star"),
    "gencode": ("gencode", "premium", "star"),
    "autofix": ("autofix", "forcefix", "gear"),
    "lavalink": ("lavalink", "node", "gear"),
    "premiumlist": ("premiumlist", "premium", "star"),
    "perks": ("perks", "premium", "star"),
    "bpfp": ("bpfp", "avatar", "star"), "bbanner": ("bbanner", "star"), "bbio": ("bbio", "star"),
    "bnameplate": ("bnameplate", "prefix", "star"), "bdeco": ("bdeco", "star"),
    "premiumremove": ("premiumremove", "premium", "star"),
    "cat_fun": ("cat_fun", "fun", "smiley"),
    "news": ("news", "note"),
}


def icon(name):
    """Your own emoji for `name`; empty string if you haven't added one (never a normal emoji)."""
    for n in ICON_ALIASES.get(name, (name,)):
        v = CUSTOM_ICONS.get(n)
        if v:
            return v
    return ""


def cat_icon(cog_name):
    return icon("cat_" + cog_name.lower())


def pe(text):
    return discord.PartialEmoji.from_str(text) if text else None


# Normal emoji used in message texts -> your emoji names to try (first one you have wins).
# If none of the names exists, the normal emoji is simply removed from the message.
UNI_ICON = {
    "❌": ("err", "error", "cross", "x", "remove"), "✅": ("ok", "success", "check", "voteskip"),
    "⚠": ("warn", "warning", "alert"), "ℹ": ("info", "userinfo"),
    "🎵": ("note", "music", "cat_music"), "🎶": ("note", "music", "cat_music"), "🎧": ("headphones", "mood", "note"),
    "⏭": ("skip", "next"), "📭": ("empty", "inbox"), "🔊": ("volume", "speaker"), "🔈": ("volume", "speaker"),
    "🔉": ("voldown", "volume"), "🔁": ("loop", "repeat"), "🔀": ("shuffle",), "👑": ("crown", "cat_owner"),
    "🏠": ("home", "vcset"), "🎚": ("filter", "equalizer"), "💖": ("like", "heart"), "💗": ("like", "heart"),
    "🎛": ("dj",), "👋": ("leave", "wave"), "😴": ("sleep", "moon"), "💤": ("sleep", "moon"),
    "💾": ("save", "playlist"), "🚫": ("blacklist", "ban"), "📊": ("poll", "stats", "chart"),
    "💡": ("bulb", "tip", "info"), "➕": ("add", "plus"), "⏹": ("stop",), "🧹": ("leavecleanup", "clean"),
    "🗑": ("clearqueue", "trash"), "⏩": ("forward", "ff"), "⏪": ("rewind", "rw"), "⏮": ("previous", "prev"),
    "🕐": ("clock", "history"), "🕘": ("clock", "history"), "⏱": ("clock", "seek"), "⏳": ("clock", "loading"),
    "🔄": ("reload", "sync", "loop"), "📥": ("requestchannel", "inbox"), "📤": ("backup", "box"),
    "💔": ("unlike", "heart_slash"), "📂": ("playlist", "folder"), "🏓": ("ping", "wifi"),
    "📣": ("announce", "speaker"), "🎱": ("8ball",), "📜": ("queue", "list"), "🔎": ("search",),
    "⏸": ("pause",), "↕": ("move", "updown"), "♾": ("autoplay", "infinite"), "⚡": ("speed", "bolt", "forceskip"),
    "📻": ("artistradio", "radio"), "📝": ("lyrics", "note"), "🔧": ("forcefix", "gear"),
    "🗳": ("voteskip", "vote", "check"), "🏆": ("top", "trophy", "star"), "🔗": ("link", "getinv"),
    "🛰": ("node", "wifi"), "📨": ("invite", "plane"), "🛟": ("support", "lifebuoy"), "🖼": ("avatar",),
    "👤": ("avatar", "user"), "🏷": ("prefix", "tag"), "🚪": ("leaveserver", "door"), "🪙": ("coinflip", "coin"),
    "🎲": ("roll", "dice"), "🤔": ("choose", "question"), "❓": ("question", "help"), "🪪": ("profile",), "🔴": ("live", "dot"),
    "🔘": ("dot",), "📬": ("mail", "grab"), "📡": ("node", "wifi"), "🥇": ("gold1", "first"),
    "🥈": ("gold2", "second"), "🥉": ("gold3", "third"), "⭐": ("star",), "✨": ("sparkle", "star"),
    "🔒": ("lock",), "🔓": ("unlock", "nopaccess"), "🎤": ("mic", "lyrics"), "🎉": ("cat_fun", "party"),
    "▶": ("play",), "⏯": ("resume", "play"), "🔃": ("sync", "reload"), "♻": ("restart", "loop"),
    "🔇": ("mute", "volume"), "🌊": ("cat_filters", "waves"), "⚙": ("gear", "cat_config"),
}
_EMOJI_RX = re.compile(
    "(?:" + "|".join(re.escape(k) for k in sorted(UNI_ICON, key=len, reverse=True))
    + "|[\U0001F300-\U0001FAFF\u23E9-\u23F3\u23F8-\u23FA\u2B50\u2B55\u2705\u274C\u2728\u2753\u2754])\ufe0f?( ?)"
)


def E(text):
    """Swap any normal emoji inside a message text for your own emoji (or drop it)."""
    if not isinstance(text, str) or not text:
        return text

    def rep(m):
        ch = m.group(0).replace("\ufe0f", "").rstrip(" ")
        for k in UNI_ICON.get(ch, ()):
            v = CUSTOM_ICONS.get(k)
            if v:
                return v + m.group(1)
        return ""

    return _EMOJI_RX.sub(rep, text)


_TEXT_KEYS = {"content", "title", "description", "label", "placeholder", "text"}


def _e_walk(o):
    if isinstance(o, dict):
        for k, v in list(o.items()):
            if k == "emoji":
                continue
            if isinstance(v, str):
                if k in _TEXT_KEYS or (k in ("name", "value") and "inline" in o):
                    o[k] = E(v)
            else:
                _e_walk(v)
    elif isinstance(o, list):
        for v in o:
            _e_walk(v)


def _e_form(form):
    for f in form or ():
        try:
            if f.get("name") == "payload_json" and isinstance(f.get("value"), str):
                d = json.loads(f["value"])
                _e_walk(d)
                f["value"] = json.dumps(d)
        except Exception:
            pass


def _install_emoji_filter():
    """Every message/embed/button text goes through E() right before it is sent to Discord."""
    import discord.http as _dh
    from discord.webhook import async_ as _wa
    _orig_http = _dh.HTTPClient.request
    _orig_hook = _wa.AsyncWebhookAdapter.request

    async def http_request(self, route, *, files=None, form=None, **kw):
        try:
            if isinstance(kw.get("json"), (dict, list)):
                _e_walk(kw["json"])
            _e_form(form)
        except Exception:
            pass
        return await _orig_http(self, route, files=files, form=form, **kw)

    async def hook_request(self, route, session, *, payload=None, multipart=None, **kw):
        try:
            if isinstance(payload, (dict, list)):
                _e_walk(payload)
            _e_form(multipart)
        except Exception:
            pass
        return await _orig_hook(self, route, session, payload=payload, multipart=multipart, **kw)

    _dh.HTTPClient.request = http_request
    _wa.AsyncWebhookAdapter.request = hook_request


try:
    _install_emoji_filter()
except Exception as _e:
    print(f"[icons] Could not install the emoji filter ({_e}). Normal emojis may appear.")


ICON_DIR = Path(__file__).with_name("icons")

# name -> (glyph, color)
ICON_SPEC = {
    # Music
    "play": ("play", "cyan"), "search": ("search", "cyan"), "join": ("door_in", "green"),
    "leave": ("door", "red"), "pause": ("pause", "blue"), "resume": ("play", "green"),
    "skip": ("next", "cyan"), "forceskip": ("bolt", "orange"), "skipto": ("target", "cyan"),
    "previous": ("prev", "blue"), "stop": ("stop", "red"), "queue": ("list", "blue"),
    "nowplaying": ("disc", "cyan"), "volume": ("speaker", "cyan"), "loop": ("loop", "cyan"),
    "shuffle": ("shuffle", "blue"), "clearqueue": ("trash", "red"), "remove": ("x", "red"),
    "move": ("updown", "blue"), "seek": ("clock", "cyan"), "forward": ("ff", "cyan"),
    "rewind": ("rw", "cyan"), "replay": ("loop", "green"), "history": ("clock", "blue"),
    "autoplay": ("infinite", "cyan"), "speed": ("bolt", "cyan"), "sleep": ("moon", "purple"),
    "grab": ("download", "green"), "similar": ("venn", "cyan"), "mood": ("smiley", "orange"),
    "artistradio": ("wifi", "pink"), "lyrics": ("mic", "cyan"), "forcefix": ("gear", "orange"),
    "leavecleanup": ("sparkle", "teal"), "playnext": ("next", "green"), "voteskip": ("check", "green"),
    "247": ("text247", "blue"), "top": ("star", "gold"),
    # Filters / Favourites / Playlist
    "filter": ("equalizer", "purple"), "like": ("heart", "pink"), "unlike": ("heart_slash", "pink"),
    "showliked": ("heart_list", "pink"), "playliked": ("heart_play", "pink"), "playlist": ("list_note", "orange"),
    # Info / Utility
    "ping": ("wifi", "green"), "stats": ("chart", "green"), "uptime": ("clock", "green"),
    "invite": ("plane", "green"), "support": ("lifebuoy", "green"),
    "avatar": ("avatar", "teal"), "userinfo": ("info", "teal"), "serverinfo": ("server", "teal"),
    # Config
    "help": ("book", "slate"), "help_title": ("infofill", "cyan_plain"), "prefix": ("tag", "slate"),
    # Owner
    "active": ("pulse", "gold"), "backup": ("box", "gold"), "badge": ("star", "gold"),
    "blacklist": ("ban", "red"), "branding": ("palette", "gold"), "getinv": ("link", "gold"),
    "leaveserver": ("door", "gold"), "mutual": ("venn", "gold"), "node": ("wifi", "gold"),
    "nopaccess": ("lock", "gold"), "np": ("lock", "gold"), "reload": ("loop", "gold"), "restart": ("loop", "red"),
    "serverlist": ("server", "gold"), "team": ("users", "gold"), "icons": ("palette", "purple"),
    "dj": ("disc", "purple"), "sync": ("loop", "gold"), "announce": ("speaker", "slate"),
    "musicchannel": ("speaker", "slate"), "requestchannel": ("list_note", "slate"), "defaultvolume": ("speaker", "slate"),
    "8ball": ("ball", "purple"), "coinflip": ("coin", "gold"), "roll": ("dice", "red"), "choose": ("question", "orange"),
    "poll": ("chart", "orange"), "profile": ("avatar", "teal"), "cat_fun": ("smiley", "orange"),
    # Categories
    "cat_music": ("note", "cyan"), "cat_filters": ("waves", "teal"), "news": ("note", "tile"), "cat_favourites": ("heart", "pink"),
    "cat_info": ("info", "green"), "cat_utility": ("star", "teal"), "cat_config": ("gear", "slate"),
    "cat_owner": ("crown", "gold"),
}


async def load_icons(bot, regen=False, reset=False):
    """Loads YOUR application emojis (Developer Portal > Emojis) and any PNGs you put in icons/."""
    try:
        existing = {e.name: e for e in await bot.fetch_application_emojis()}
    except Exception as ex:
        print(f"[icons] Could not fetch application emojis ({ex}). Messages will have no icons.")
        return 0
    CUSTOM_ICONS.clear()
    for name, e in existing.items():
        key = name.lower()
        for pre in ICON_PREFIXES:
            if key.startswith(pre):
                key = key[len(pre):]
                break
        CUSTOM_ICONS[key] = str(e)
        CUSTOM_ICONS.setdefault(name.lower(), str(e))
    uploaded = 0
    if ICON_DIR.is_dir():
        for path in sorted(ICON_DIR.glob("*.png")):
            key = path.stem
            if key in CUSTOM_ICONS or not re.fullmatch(r"\w{2,32}", key):
                continue
            for attempt in range(3):
                try:
                    e = await bot.create_application_emoji(name=key, image=path.read_bytes())
                    CUSTOM_ICONS[key] = str(e)
                    uploaded += 1
                    await asyncio.sleep(0.5)
                    break
                except discord.HTTPException as ex:
                    print(f"[icons] {key} upload failed (try {attempt + 1}): {ex}")
                    if "maximum" in str(ex).lower():
                        break
                    await asyncio.sleep(2 + attempt * 3)
    wanted = list(ICON_SPEC) + ["err", "ok", "warn", "info"]
    missing = [k for k in wanted if k not in CUSTOM_ICONS]
    if missing:
        print(f"[icons] No emoji with these names yet (nothing is shown for them): {', '.join(missing)}")
    print(f"[icons] Ready: {len(CUSTOM_ICONS)} of your emojis ({uploaded} newly uploaded).")
    return len(CUSTOM_ICONS)


def chunk_join(parts, sep="  ", limit=1000):
    out, cur = [], ""
    for part in parts:
        if cur and len(cur) + len(sep) + len(part) > limit:
            out.append(cur)
            cur = part
        else:
            cur = f"{cur}{sep}{part}" if cur else part
    if cur:
        out.append(cur)
    return out


def fmt_uptime(sec):
    d, r = divmod(int(sec), 86400)
    h, r = divmod(r, 3600)
    m, s = divmod(r, 60)
    return " ".join(x for x in (f"{d}d" if d else "", f"{h}h" if h else "", f"{m}m" if m else "", f"{s}s") if x)


# --------------------------------------------------------------------------- #
#  Interactive views: Now Playing controller, Queue pages, Search dropdown
# --------------------------------------------------------------------------- #
class PlayerView(discord.ui.View):
    """Control buttons under the Now Playing message"""

    def __init__(self, music, guild, p):
        super().__init__(timeout=None)
        self.music, self.guild = music, guild
        S = discord.ButtonStyle
        paused = bool(guild.voice_client and guild.voice_client.is_paused())
        self.btn_prev = self._add(pe(icon("previous")), S.secondary, 0, self.h_prev)
        self.btn_pp = self._add(pe(icon("resume" if paused else "pause")), S.primary, 0, self.h_pause)
        self.btn_skip = self._add(pe(icon("skip")), S.secondary, 0, self.h_skip)
        self.btn_stop = self._add(pe(icon("stop")), S.danger, 0, self.h_stop)
        self.btn_loop = self._add(pe(icon("loop")), S.success if p.loop != "off" else S.secondary, 0, self.h_loop)
        self.btn_shuf = self._add(pe(icon("shuffle")), S.secondary, 1, self.h_shuffle)
        self.btn_vd = self._add(pe(icon("voldown")), S.secondary, 1, self.h_voldown)
        self.btn_vu = self._add(pe(icon("volume")), S.secondary, 1, self.h_volup)
        self.btn_like = self._add(pe(icon("like")), S.secondary, 1, self.h_like, control=False)
        self.btn_q = self._add(pe(icon("queue")), S.secondary, 1, self.h_queue, control=False)

    def _add(self, emoji, style, row, handler, control=True):
        b = discord.ui.Button(emoji=emoji, style=style, row=row)

        async def cb(interaction, _h=handler, _c=control):
            await self._handle(interaction, _h, _c)

        b.callback = cb
        self.add_item(b)
        return b

    async def _handle(self, interaction, handler, control=True):
        vc = self.guild.voice_client
        user = interaction.user
        if not vc or not getattr(user, "voice", None) or user.voice.channel != vc.channel:
            return await interaction.response.send_message(embed=emb("❌ Join my voice channel first."), ephemeral=True)
        if control and not dj_allowed(user, self.guild, vc):
            return await interaction.response.send_message(
                embed=emb(f"🎛️ This control is for <@&{DATA['dj'].get(str(self.guild.id))}> (DJ) only."), ephemeral=True)
        await interaction.response.defer()
        await handler(interaction, self.music.get_player(self.guild), vc)

    async def _note(self, interaction, text):
        await interaction.followup.send(embed=emb(text), ephemeral=True)

    async def h_prev(self, interaction, p, vc):
        if not p.history:
            return await self._note(interaction, "❌ History is empty.")
        prev = p.history.pop()
        if p.current:
            p.queue.appendleft(p.current)
        p.current = prev
        await self.music.start_track(self.guild, announce=True)

    async def h_pause(self, interaction, p, vc):
        if vc.is_playing():
            await vc.pause(True)
            p.paused_at = time.monotonic()
            self.btn_pp.emoji = pe(icon("resume"))
        elif vc.is_paused():
            await vc.pause(False)
            if p.paused_at:
                p.paused_total += time.monotonic() - p.paused_at
                p.paused_at = None
            self.btn_pp.emoji = pe(icon("pause"))
        else:
            return await self._note(interaction, "❌ Nothing is playing.")
        await interaction.edit_original_response(view=self)

    async def h_skip(self, interaction, p, vc):
        if not p.current:
            return await self._note(interaction, "❌ Nothing is playing.")
        p.force_next = True
        await vc.stop()

    async def h_stop(self, interaction, p, vc):
        p.queue.clear()
        p.current = None
        p.token += 1
        await vc.stop()
        await self.music.clear_controller(p)
        self.music._schedule_idle(self.guild, p)
        await self._note(interaction, "⏹️ Stopped and queue cleared.")

    async def h_loop(self, interaction, p, vc):
        modes = ["off", "track", "queue"]
        p.loop = modes[(modes.index(p.loop) + 1) % 3]
        self.btn_loop.style = discord.ButtonStyle.success if p.loop != "off" else discord.ButtonStyle.secondary
        await interaction.edit_original_response(view=self)
        await self._note(interaction, f"🔁 Loop: **{p.loop}**")

    async def h_shuffle(self, interaction, p, vc):
        if len(p.queue) < 2:
            return await self._note(interaction, "❌ You need 2+ songs in the queue to shuffle.")
        items = list(p.queue)
        random.shuffle(items)
        p.queue = deque(items)
        await self._note(interaction, "🔀 Queue shuffle ho gayi.")

    async def _vol(self, interaction, p, vc, delta):
        p.volume = min(2.0, max(0.0, round(p.volume + delta, 2)))
        await vc.set_volume(int(p.volume * 100))
        await self._note(interaction, f"🔊 Volume: **{int(p.volume * 100)}%**")

    async def h_voldown(self, interaction, p, vc):
        await self._vol(interaction, p, vc, -0.1)

    async def h_volup(self, interaction, p, vc):
        await self._vol(interaction, p, vc, 0.1)

    async def h_like(self, interaction, p, vc):
        if not p.current:
            return await self._note(interaction, "❌ Nothing is playing.")
        liked = DATA["liked"].setdefault(str(interaction.user.id), [])
        if any(d["url"] == p.current.webpage_url for d in liked):
            return await self._note(interaction, "💖 This is already liked.")
        if len(liked) >= 200:
            return await self._note(interaction, "❌ Liked list full (200).")
        liked.append(track_to_dict(p.current))
        save_data()
        await self._note(interaction, f"💖 Liked: {p.current.link}")

    async def h_queue(self, interaction, p, vc):
        e, _, _ = self.music.queue_embed(p, 1)
        await interaction.followup.send(embed=e, ephemeral=True)


class QueueView(discord.ui.View):
    def __init__(self, music, guild, author_id, page):
        super().__init__(timeout=120)
        self.music, self.guild, self.author_id, self.page, self.message = music, guild, author_id, page, None
        self.prev_btn.disabled = page <= 1

    async def interaction_check(self, interaction):
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("This menu belongs to another user. Run your own `queue`.", ephemeral=True)
            return False
        return True

    async def _update(self, interaction):
        e, pages, self.page = self.music.queue_embed(self.music.get_player(self.guild), self.page)
        self.prev_btn.disabled = self.page <= 1
        self.next_btn.disabled = self.page >= pages
        await interaction.response.edit_message(embed=e, view=self)

    @discord.ui.button(emoji="◀️", style=discord.ButtonStyle.secondary)
    async def prev_btn(self, interaction, button):
        self.page -= 1
        await self._update(interaction)

    @discord.ui.button(emoji="▶️", style=discord.ButtonStyle.secondary)
    async def next_btn(self, interaction, button):
        self.page += 1
        await self._update(interaction)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


class SearchView(discord.ui.View):
    def __init__(self, music, ctx, p, results):
        super().__init__(timeout=45)
        self.music, self.ctx, self.p, self.results, self.message = music, ctx, p, results, None
        opts = [discord.SelectOption(
            label=t.title[:100], value=str(i),
            description=f"{t.uploader[:60]} • {fmt_time(t.duration) if t.duration else 'LIVE'}"[:100],
            emoji=pe(icon("play"))) for i, t in enumerate(results)]
        self.select = discord.ui.Select(placeholder="🎵 Pick a song...", options=opts)
        self.select.callback = self.on_select
        self.add_item(self.select)

    async def interaction_check(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("This search isn't yours.", ephemeral=True)
            return False
        return True

    async def on_select(self, interaction):
        t = self.results[int(self.select.values[0])]
        await interaction.response.edit_message(embed=emb(f"✅ Selected: {t.link}"), view=None)
        self.stop()
        await self.music.add_tracks(self.ctx, self.p, [t])

    async def on_timeout(self):
        self.select.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


# --------------------------------------------------------------------------- #
#  Help (dropdown menu + custom icons)
# --------------------------------------------------------------------------- #
CMD_INFO = {
    'play': ('Play a song/playlist', ['p']),
    'search': ('Top 5 results, pick from a dropdown', []),
    'join': ('Summon to your VC', ['j', 'connect']),
    'leave': ('Leave the VC', ['dc', 'disconnect']),
    'pause': ('Pause', []),
    'resume': ('Resume', ['unpause']),
    'skip': ('Skip', ['s', 'next']),
    'forceskip': ('Skip for users with Manage Server', ['fs']),
    'skipto': ('Jump to a queue number', ['st', 'jump']),
    'previous': ('Pichla song', ['prev', 'back']),
    'stop': ('Queue clear + stop', []),
    'queue': ('Queue (pages)', ['q']),
    'nowplaying': ('Now playing', ['now', 'current']),
    'volume': ('Volume 0-200', ['vol', 'v']),
    'loop': ('off / track / queue', ['repeat']),
    'shuffle': ('Queue shuffle', ['mix']),
    'clearqueue': ('Queue clear', ['cq', 'clear']),
    'remove': ('Remove a song from the queue', ['rm']),
    'move': ('Change a song position', ['mv']),
    'seek': ('Seek to a time (1:30 / 90 / 1m30s)', []),
    'forward': ('Aage jao', ['fwd']),
    'rewind': ('Peeche jao', ['rw']),
    'replay': ('Replay the song from the start', ['rp']),
    'history': ('Recently played songs', ['h']),
    'autoplay': ('Similar songs when the queue ends', ['ap']),
    'speed': ('Speed 0.5 to 2.0', []),
    'sleep': ('Sleep timer', ['sleeptimer']),
    'grab': ('Song link by DM', ['save']),
    'similar': ('5 milte-julte songs', []),
    'mood': ('chill/happy/sad/party/workout/focus/romantic/sleep', []),
    'artistradio': ('Mix of an artist top songs', ['ar']),
    'lyrics': ('Lyrics', ['ly']),
    'forcefix': ('Voice glitch fix', ['fix']),
    'leavecleanup': ('Remove songs of people who left the VC', ['lc']),
    'playnext': ('Song sabse aage daalo', ['pn']),
    'voteskip': ('Skip by vote', ['vs']),
    '247': ('24/7 mode', ['stay']),
    'top': ('Most played songs on the server', ['mostplayed', 'leaderboard']),
    'filter': ('bassboost, nightcore, vaporwave, 8d, karaoke, treble, vibrato, tremolo, reset', ['filters', 'fx']),
    'like': ('Add the current song to your liked list', ['fav', 'heart']),
    'unlike': ('Remove from your liked list', ['unfav']),
    'showliked': ('View your liked songs', ['liked', 'favs']),
    'playliked': ('Play your liked songs (shuffle option)', ['pliked']),
    'playlist': ('save / load / list / show / delete', ['pl']),
    'ping': ('Latency', []),
    'stats': ('Bot stats', ['botinfo']),
    'uptime': ('Uptime', []),
    'invite': ('Bot invite link', ['inv']),
    'support': ('Support server link', []),
    'avatar': ('Avatar bada', ['av', 'pfp']),
    'userinfo': ('User info', ['ui', 'whois']),
    'profile': ('Music profile', ['me', 'stats_me']),
    'serverinfo': ('Server info', ['si', 'guildinfo']),
    '8ball': ('Magic 8-ball', ['eightball']),
    'coinflip': ('Heads/Tails', ['flip', 'coin']),
    'roll': ('Dice (max 20)', ['dice']),
    'choose': ('Pick one of the options', ['pick']),
    'poll': ('Poll (max 9 options)', []),
    'prefix': ('Server prefix', ['setprefix']),
    'announce': ('Now Playing message on/off', []),
    'dj': ('DJ role set/remove', []),
    'musicchannel': ('Music in one channel only', ['mc']),
    'requestchannel': ('Song request channel', ['rc']),
    'defaultvolume': ('Default volume (1-150)', ['defvol']),
    'active': ('Servers where music is currently playing', []),
    'backup': ('Send data.json', []),
    'badge': ('badge add/remove/list', []),
    'blacklist': ('blacklist add/remove/list', ['bl']),
    'branding': ('name / avatar / status / activity', []),
    'getinv': ('Server invite', ['gi']),
    'leaveserver': ('Server chhodo', ['ls', 'leaveguild']),
    'mutual': ('Common servers', []),
    'node': ('Lavalink health check', ['doctor', 'diag']),
    'np': ('No-prefix: add/remove/check/list + duration (7d 1m 3m 6m 1y 3y lifetime)', ['nopaccess', 'noprefix', 'nop']),
    'autofix': ('Auto-repair of voice glitches (on/off, restart, quiet)', ['af']),
    'lavalink': ('Main Lavalink + automatic backup server (auto on/off, check, find, main)', ['ll', 'lavanode']),
    'gencode': ('Generate premium codes: gencode <duration> [count]', ['gc']),
    'codes': ('Unused premium codes (sent to DM)', []),
    'delcode': ('Delete an unused code', []),
    'redeem': ('Activate premium for this server with a code', ['claim']),
    'premium': ('Premium status of this server', ['prem', 'pstatus']),
    'bpfp': ('💎 Bot profile picture for this server only', ['botpfp']),
    'bbanner': ('💎 Bot banner for this server only', ['botbanner']),
    'bbio': ('💎 Bot bio for this server only', ['botbio']),
    'bnameplate': ('💎 Styled display name (neon...) for this server', ['botnameplate', 'bname']),
    'bdeco': ('💎 Avatar decoration for this server', ['botdeco']),
    'perks': ('Premium features', ['premiumfeatures', 'pfeatures', 'features']),
    'premiumlist': ('List premium servers', ['premiumservers']),
    'premiumremove': ('Remove premium from a server', ['unpremium']),
    'reload': ('data.json reload', ['rd']),
    'restart': ('Bot restart', []),
    'serverlist': ('Server list', ['sl', 'servers']),
    'sync': ('Slash commands sync', []),
    'icons': ('Custom icons sync/reset/regen', []),
    'team': ('List of owners', []),
    "help": ("Open this help panel", ["commands", "cmds"]),
}
HELP_PER_PAGE = 24  # video: 27 commands -> 24 on page 1, 3 on page 2


class HelpLayout(discord.ui.LayoutView):
    """Auralis help panel (Components V2 container):
    module dropdown -> command list (pages) -> command dropdown -> details, Home / Close"""

    def __init__(self, helper, cat=None, cmd=None):
        super().__init__(timeout=180)
        self.helper = helper
        self.ctx = helper.context
        self.author_id = self.ctx.author.id
        self.message = None
        self.cat = cat
        self.cmd = cmd
        self.page = 0
        self.expired = False
        if cat and cmd:
            cog = self.ctx.bot.get_cog(cat)
            names = helper.names_for(cog) if cog else []
            if cmd in names:
                self.page = names.index(cmd) // HELP_PER_PAGE
        self.build()

    # ---- state ----
    def names(self):
        cog = self.ctx.bot.get_cog(self.cat) if self.cat else None
        return self.helper.names_for(cog) if cog else []

    def total_pages(self):
        return max(1, -(-len(self.names()) // HELP_PER_PAGE))

    def _btn(self, label, cb, style=discord.ButtonStyle.secondary, disabled=False):
        b = discord.ui.Button(label=label, style=style, disabled=disabled or self.expired)
        b.callback = cb
        return b

    def build(self):
        self.clear_items()
        h, ctx = self.helper, self.ctx
        bot_ = ctx.bot
        pre = px(ctx)
        cogs = h.sorted_cogs()
        if self.cat and bot_.get_cog(self.cat) is None:
            self.cat = self.cmd = None
        bname = bot_.user.name if bot_.user else "Z7 Esports"
        total = sum(len(h.names_for(c)) for c in cogs)
        self.page = max(0, min(self.page, self.total_pages() - 1))

        # ---------- header + body ----------
        if self.cmd:
            command = bot_.get_command(self.cmd)
            desc, aliases = h.info_for(self.cmd, command)
            modname = self.cat or "Config"
            al = ", ".join(f"`{a}`" for a in aliases) if aliases else "—"
            head = f"## {icon(self.cmd)} {self.cmd}\n> **Module** {modname} • **Aliases** {al}"
            sig = f" {command.signature}" if command and command.signature else ""
            body = f"{desc}\n\n**Usage**\n`{pre}{self.cmd}{sig}`"
        elif self.cat:
            names = self.names()
            pages = self.total_pages()
            chunk = names[self.page * HELP_PER_PAGE:(self.page + 1) * HELP_PER_PAGE]
            head = (f"## {cat_icon(self.cat)} {self.cat}\n"
                    f"> **Commands** `{len(names)}` • **Page** `{self.page + 1}/{pages}`")
            body = "__**Commands**__\n" + ", ".join(f"**`{n}`**" for n in chunk)
            if self.cat == "Owner":
                body += "\n-# Only for bot owners."
        else:
            head = (f"## {icon('help_title') or HELP_EMOJI} {BRAND} Help\n"
                    f"> **Prefix**  `{guild_prefix(ctx.guild)}`   •   **Commands**  `{total}`   •   **Modules**  `{len(cogs)}`")
            body = (f"-# Browse every command by module below.\n"
                    f"-# Tip: use `{pre}help <command>` for full details on any command.")

        box = discord.ui.Container()
        title = discord.ui.TextDisplay(head)
        if bot_.user and self.cat is None and self.cmd is None:  # avatar only on Home (same as the video)
            box.add_item(discord.ui.Section(title, accessory=discord.ui.Thumbnail(bot_.user.display_avatar.url)))
        else:
            box.add_item(title)
        if self.cat is None and self.cmd is None:
            box.add_item(discord.ui.Separator())
        box.add_item(discord.ui.TextDisplay(body))
        if self.cat is not None and self.cmd is None:
            box.add_item(discord.ui.Separator())

        # ---------- dropdowns ----------
        if self.cat is None:
            opts = [discord.SelectOption(label=c.qualified_name, value=c.qualified_name,
                                         description=f"{len(h.names_for(c))} commands",
                                         emoji=pe(cat_icon(c.qualified_name))) for c in cogs]
            sel = discord.ui.Select(placeholder="Choose a module...", options=opts, disabled=self.expired)
            sel.callback = lambda i, s=sel: self.pick_module(i, s)
            row = discord.ui.ActionRow()
            row.add_item(sel)
            box.add_item(row)
        elif self.cmd is None:
            cmds = {c.name: c for c in self.ctx.bot.get_cog(self.cat).get_commands()}
            chunk = self.names()[self.page * HELP_PER_PAGE:(self.page + 1) * HELP_PER_PAGE]
            opts = []
            for n in chunk:
                d, _ = h.info_for(n, cmds.get(n))
                opts.append(discord.SelectOption(label=n, value=n, description=d[:100], emoji=pe(icon(n))))
            sel = discord.ui.Select(placeholder="Select a command or sub-module...", options=opts,
                                    disabled=self.expired)
            sel.callback = lambda i, s=sel: self.pick_command(i, s)
            row = discord.ui.ActionRow()
            row.add_item(sel)
            box.add_item(row)

        # ---------- buttons ----------
        row = discord.ui.ActionRow()
        if self.cat is None:
            if bot_.user:
                perms = discord.Permissions(connect=True, speak=True, send_messages=True, embed_links=True,
                                            attach_files=True, read_message_history=True,
                                            use_external_emojis=True, add_reactions=True)
                url = discord.utils.oauth_url(bot_.user.id, permissions=perms,
                                              scopes=("bot", "applications.commands"))
                row.add_item(discord.ui.Button(label="Invite", url=url))
            if SUPPORT_URL:
                row.add_item(discord.ui.Button(label="Support", url=SUPPORT_URL))
            if len(row.children):
                box.add_item(row)
        else:
            if self.cmd is None:
                pages = self.total_pages()
                row.add_item(self._btn("Previous", self.on_prev, disabled=self.page <= 0))
                row.add_item(self._btn("Next", self.on_next, disabled=self.page >= pages - 1))
                box.add_item(row)
                row = discord.ui.ActionRow()
            else:
                row.add_item(self._btn("Back", self.on_back))
            row.add_item(self._btn("Home", self.on_home, discord.ButtonStyle.primary))
            row.add_item(self._btn("Close", self.on_close, discord.ButtonStyle.danger))
            box.add_item(row)

        # ---------- footer ----------
        box.add_item(discord.ui.Separator())
        foot = f"-# Requested by {ctx.author.mention}"
        if self.cat is None and self.cmd is None:
            foot += f"\n-# Powered by {BRAND}"
        box.add_item(discord.ui.TextDisplay(foot))
        self.add_item(box)

    # ---- callbacks ----
    async def refresh(self, interaction):
        self.build()
        await interaction.response.edit_message(view=self)

    async def pick_module(self, interaction, sel):
        self.cat, self.cmd, self.page = sel.values[0], None, 0
        await self.refresh(interaction)

    async def pick_command(self, interaction, sel):
        self.cmd = sel.values[0]
        await self.refresh(interaction)

    async def on_prev(self, interaction):
        self.page -= 1
        await self.refresh(interaction)

    async def on_next(self, interaction):
        self.page += 1
        await self.refresh(interaction)

    async def on_back(self, interaction):
        self.cmd = None
        await self.refresh(interaction)

    async def on_home(self, interaction):
        self.cat = self.cmd = None
        self.page = 0
        await self.refresh(interaction)

    async def on_close(self, interaction):
        await interaction.response.defer()
        try:
            await interaction.message.delete()
        except discord.HTTPException:
            pass
        self.stop()

    async def interaction_check(self, interaction):
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("This menu belongs to another user. Run your own `help`.", ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        self.expired = True
        if self.message:
            try:
                self.build()
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


class AuralisHelp(commands.HelpCommand):
    def __init__(self):
        super().__init__(command_attrs={"help": "Open the Z7 Esports help panel", "aliases": ["commands", "cmds"]})

    def sorted_cogs(self):
        cogs = [c for c in self.context.bot.cogs.values() if c.get_commands()]
        cogs.sort(key=lambda c: CAT_ORDER.index(c.qualified_name) if c.qualified_name in CAT_ORDER else 99)
        return cogs

    def names_for(self, cog):
        names = [c.name for c in cog.get_commands()]
        if cog.qualified_name == "Config":
            names.append("help")
        return names

    @staticmethod
    def info_for(name, cmd=None):
        desc, aliases = CMD_INFO.get(name, (None, None))
        if desc is None:
            desc = ((cmd.help if cmd else None) or "—").splitlines()[0]
        if aliases is None:
            aliases = list(cmd.aliases) if cmd else []
        return desc, aliases

    async def _send(self, view):
        view.message = await self.get_destination().send(
            view=view, allowed_mentions=discord.AllowedMentions.none())

    async def send_bot_help(self, mapping):
        await self._send(HelpLayout(self))

    async def send_cog_help(self, cog):
        await self._send(HelpLayout(self, cat=cog.qualified_name))

    async def send_command_help(self, command):
        cat = command.cog_name or "Config"
        await self._send(HelpLayout(self, cat=cat, cmd=command.name))

    async def send_error_message(self, error):
        await self.get_destination().send(embed=emb(f"❌ {error}"))


# --------------------------------------------------------------------------- #
#  Filters cog
# --------------------------------------------------------------------------- #
# name -> (Lavalink filter spec, speed multiplier used for the progress bar)
FILTERS = {
    "bassboost": ({"equalizer": [(0, 0.25), (1, 0.25), (2, 0.2), (3, 0.15), (4, 0.1)]}, 1.0),
    "nightcore": ({"timescale": {"speed": 1.25, "pitch": 1.25}}, 1.25),
    "vaporwave": ({"timescale": {"speed": 0.8, "pitch": 0.8}}, 0.8),
    "8d": ({"rotation": {"rotation_hz": 0.125}}, 1.0),
    "karaoke": ({"karaoke": {"level": 1.0, "mono_level": 1.0, "filter_band": 220.0, "filter_width": 100.0}}, 1.0),
    "treble": ({"equalizer": [(10, 0.2), (11, 0.2), (12, 0.25), (13, 0.25), (14, 0.25)]}, 1.0),
    "vibrato": ({"vibrato": {"frequency": 6.0, "depth": 0.5}}, 1.0),
    "tremolo": ({"tremolo": {"frequency": 5.0, "depth": 0.6}}, 1.0),
}


class Filters(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def cog_check(self, ctx):
        return ctx.guild is not None

    @commands.hybrid_command(name="filter", aliases=["filters", "fx"])
    async def filter_cmd(self, ctx, name: str = None):
        """Audio effect: filter <bassboost|nightcore|vaporwave|8d|karaoke|treble|vibrato|tremolo|reset>"""
        music = self.bot.get_cog("Music")
        if name is None:
            p = music.get_player(ctx.guild)
            lines = [f"{'✅' if p.filter_name == k else '▫️'} `{k}`" for k in FILTERS]
            return await ctx.send(embed=emb("\n".join(lines) + f"\n\nUse: `{px(ctx)}filter <name>` or `{px(ctx)}filter reset`", "🎚️ Filters"))
        p = await music.voice_check(ctx)
        if not p:
            return
        key = name.lower()
        if key in ("reset", "off", "clear", "none"):
            chain, fs, label = "", 1.0, "off"
        elif key in FILTERS:
            chain, fs = FILTERS[key]
            label = key
        else:
            return await ctx.send(embed=emb("❌ No such filter. Type just `filter` to see the list."))
        pos = p.position
        p.filter_name, p.filter_chain, p.fspeed = label, chain, fs
        if p.current:
            await music.restart_here(ctx.guild, p, pos)
        await ctx.send(embed=emb(f"🎚️ Filter: **{label}**"))


# --------------------------------------------------------------------------- #
#  Favourites + Playlists cog
# --------------------------------------------------------------------------- #
def track_to_dict(t):
    return {"title": t.title, "url": t.webpage_url, "duration": t.duration, "uploader": t.uploader}


def dict_to_track(d, requester):
    return Track(d["title"], d["url"], d.get("duration"), None, d.get("uploader", "Unknown"), requester)


class Favourites(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def cog_check(self, ctx):
        return ctx.guild is not None

    @commands.hybrid_command(name="like", aliases=["fav", "heart"])
    async def like(self, ctx):
        """Save the current song to your liked list"""
        p = self.bot.get_cog("Music").get_player(ctx.guild)
        if not p.current:
            return await ctx.send(embed=emb("❌ Nothing is playing."))
        liked = DATA["liked"].setdefault(str(ctx.author.id), [])
        if any(d["url"] == p.current.webpage_url for d in liked):
            return await ctx.send(embed=emb("💖 This is already liked."))
        if len(liked) >= 200:
            return await ctx.send(embed=emb("❌ Liked list is full (200). `unlike` some songs."))
        liked.append(track_to_dict(p.current))
        save_data()
        await ctx.send(embed=emb(f"💖 Liked: {p.current.link}"))

    @commands.command(name="unlike", aliases=["unfav"])
    async def unlike(self, ctx, number: int = None):
        """Remove from your liked list: unlike (current song) or unlike <number>"""
        liked = DATA["liked"].setdefault(str(ctx.author.id), [])
        if number is None:
            p = self.bot.get_cog("Music").get_player(ctx.guild)
            if not p.current:
                return await ctx.send(embed=emb(f"Use: `{px(ctx)}unlike <number>` or `{px(ctx)}unlike` while a song is playing"))
            before = len(liked)
            liked[:] = [d for d in liked if d["url"] != p.current.webpage_url]
            save_data()
            msg = "💔 Removed from your liked list." if len(liked) < before else "❌ This song wasn't liked."
            return await ctx.send(embed=emb(msg))
        if not 1 <= number <= len(liked):
            return await ctx.send(embed=emb(f"❌ Enter a number between 1 and {len(liked)}."))
        d = liked.pop(number - 1)
        save_data()
        await ctx.send(embed=emb(f"💔 Removed: **{d['title']}**"))

    @commands.hybrid_command(name="showliked", aliases=["liked", "favs"])
    async def showliked(self, ctx, page: int = 1):
        """List of your liked songs"""
        liked = DATA["liked"].get(str(ctx.author.id), [])
        if not liked:
            return await ctx.send(embed=emb(f"📭 Your liked list is empty. Type `{px(ctx)}like` while a song is playing."))
        per = 10
        pages = -(-len(liked) // per)
        page = min(max(page, 1), pages)
        lines = [f"`{i}.` [{d['title']}]({d['url']})" for i, d in enumerate(liked[(page - 1) * per: page * per], (page - 1) * per + 1)]
        e = emb("\n".join(lines), f"💗 {ctx.author.display_name}'s liked songs")
        e.set_footer(text=f"Page {page}/{pages} • {len(liked)} songs")
        await ctx.send(embed=e)

    @commands.hybrid_command(name="playliked", aliases=["pliked"])
    async def playliked(self, ctx, mode: str = None):
        """Play your liked songs (playliked shuffle = random order)"""
        liked = DATA["liked"].get(str(ctx.author.id), [])
        if not liked:
            return await ctx.send(embed=emb("📭 Your liked list is empty."))
        music = self.bot.get_cog("Music")
        p = await music.voice_check(ctx, join=True)
        if not p:
            return
        tracks = [dict_to_track(d, ctx.author) for d in liked]
        if mode and mode.lower() in ("shuffle", "random", "s"):
            random.shuffle(tracks)
        await music.add_tracks(ctx, p, tracks)

    @commands.command(name="playlist", aliases=["pl"])
    async def playlist(self, ctx, action: str = "list", name: str = None):
        """Your playlists: playlist save|load|list|show|delete <name>"""
        action = action.lower()
        pls = DATA["playlists"].setdefault(str(ctx.author.id), {})
        music = self.bot.get_cog("Music")
        if action == "list":
            if not pls:
                return await ctx.send(embed=emb(f"📭 No playlists. Build a queue and type `{px(ctx)}playlist save <name>`."))
            lines = [f"📂 **{n}** — {len(v)} songs" for n, v in pls.items()]
            return await ctx.send(embed=emb("\n".join(lines), "Tumhari playlists"))
        if not name:
            return await ctx.send(embed=emb(f"Use: `{px(ctx)}playlist {action} <name>`"))
        name = name.lower()[:30]
        if action == "save":
            p = music.get_player(ctx.guild)
            tracks = ([p.current] if p.current else []) + list(p.queue)
            if not tracks:
                return await ctx.send(embed=emb("❌ You need a queue/song to save."))
            if name not in pls and len(pls) >= 25:
                return await ctx.send(embed=emb("❌ Maximum 25 playlists."))
            pls[name] = [track_to_dict(t) for t in tracks[:100]]
            save_data()
            return await ctx.send(embed=emb(f"💾 **{name}** saved ({len(pls[name])} songs)."))
        if name not in pls:
            return await ctx.send(embed=emb(f"❌ `{name}` playlist not found."))
        if action in ("load", "play"):
            p = await music.voice_check(ctx, join=True)
            if not p:
                return
            await music.add_tracks(ctx, p, [dict_to_track(d, ctx.author) for d in pls[name]])
        elif action == "show":
            lines = [f"`{i}.` [{d['title']}]({d['url']})" for i, d in enumerate(pls[name][:25], 1)]
            more = f"\n… +{len(pls[name]) - 25} more" if len(pls[name]) > 25 else ""
            await ctx.send(embed=emb("\n".join(lines) + more, f"📂 {name}"))
        elif action in ("delete", "remove"):
            del pls[name]
            save_data()
            await ctx.send(embed=emb(f"🗑️ **{name}** delete ho gayi."))
        else:
            await ctx.send(embed=emb("Action: save / load / list / show / delete"))


# --------------------------------------------------------------------------- #
#  Info cog
# --------------------------------------------------------------------------- #
class Info(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="ping")
    async def ping(self, ctx):
        """Bot speed (latency)"""
        t = time.perf_counter()
        msg = await ctx.send(embed=emb("🏓 Pinging..."))
        api = (time.perf_counter() - t) * 1000
        e = emb(title="🏓 Pong!")
        e.add_field(name="Websocket", value=f"{round(self.bot.latency * 1000)} ms")
        e.add_field(name="API", value=f"{round(api)} ms")
        await msg.edit(embed=e)

    @commands.hybrid_command(name="stats", aliases=["botinfo"])
    async def stats(self, ctx):
        """Bot stats (servers, users, uptime)"""
        music = self.bot.get_cog("Music")
        e = emb(title="📊 Bot stats")
        e.add_field(name="Servers", value=str(len(self.bot.guilds)))
        e.add_field(name="Users", value=str(sum(g.member_count or 0 for g in self.bot.guilds)))
        e.add_field(name="Playing now", value=str(sum(1 for pl in music.players.values() if pl.current)))
        e.add_field(name="Commands", value=str(len(self.bot.commands)))
        e.add_field(name="Uptime", value=fmt_uptime(time.time() - START_TIME))
        e.add_field(name="Ping", value=f"{round(self.bot.latency * 1000)} ms")
        e.add_field(name="Python", value=platform.python_version())
        e.add_field(name="discord.py", value=discord.__version__)
        await ctx.send(embed=e)

    @commands.hybrid_command(name="uptime")
    async def uptime(self, ctx):
        """How long the bot has been running"""
        await ctx.send(embed=emb(f"⏱️ Uptime: **{fmt_uptime(time.time() - START_TIME)}**"))

    @commands.hybrid_command(name="invite", aliases=["inv"])
    async def invite(self, ctx):
        """Link to add the bot to your server"""
        perms = discord.Permissions(connect=True, speak=True, send_messages=True, embed_links=True,
                                    attach_files=True, read_message_history=True, use_external_emojis=True,
                                    add_reactions=True)
        url = discord.utils.oauth_url(self.bot.user.id, permissions=perms, scopes=("bot", "applications.commands"))
        await ctx.send(embed=emb(f"📨 [Add me to your server]({url})"))

    @commands.hybrid_command(name="support")
    async def support(self, ctx):
        """Support server link"""
        if not SUPPORT_URL:
            return await ctx.send(embed=emb("ℹ️ Support link is not set. Add `SUPPORT_URL=...` to `.env`."))
        await ctx.send(embed=emb(f"🛟 [Join the support server]({SUPPORT_URL})"))


# --------------------------------------------------------------------------- #
#  Utility cog
# --------------------------------------------------------------------------- #
class Premium(commands.Cog):
    """Premium belongs to the SERVER: redeem a code from the owner inside the server, check its status"""

    def __init__(self, bot):
        self.bot = bot
        self._fails = {}  # user_id -> [timestamps of wrong codes]

    @commands.command(name="redeem", aliases=["claim"])
    @commands.guild_only()
    async def redeem(self, ctx, code: str = None):
        """Activate premium for THIS server: redeem <code>"""
        try:  # hide the code from the channel
            await ctx.message.delete()
        except discord.HTTPException:
            pass
        if not code:
            return await ctx.send(embed=emb(f"Use: `{px(ctx)}redeem <code>`"), delete_after=15)
        now = time.time()
        fails = [t for t in self._fails.get(ctx.author.id, []) if now - t < 600]
        if len(fails) >= 5:
            return await ctx.send(embed=emb("⛔ Too many wrong codes. Try again in 10 minutes."), delete_after=15)
        code = code.strip().upper()
        info = DATA["codes"].get(code)
        if not info:
            fails.append(now)
            self._fails[ctx.author.id] = fails
            return await ctx.send(embed=emb("❌ Invalid or already used code."), delete_after=15)
        key = info["dur"]
        gid = str(ctx.guild.id)
        new = extend_expiry(DATA["premium_guilds"].get(gid), key)  # stacks on active premium
        DATA["premium_guilds"][gid] = new
        DATA["codes"].pop(code, None)
        DATA["codes_used"][code] = {"dur": key, "user": ctx.author.id, "guild": ctx.guild.id, "at": int(now)}
        save_data()
        self._fails.pop(ctx.author.id, None)
        await ctx.send(embed=emb(f"💎 **{ctx.guild.name} is now Premium!**\n**Added:** {DURATIONS[key][1]}\n"
                                 f"**Ends:** {fmt_expiry(new)}\n**Activated by:** {ctx.author.mention}\n\n"
                                 f"Check anytime with `{px(ctx)}premium`.", "🎟️ Code redeemed"))

    # ----- premium perks: the bot's own profile in THIS server ------------------- #
    async def _gate(self, ctx):
        """Only a server Administrator (or the bot owner) may customise the bot's profile in this server."""
        if ctx.author.guild_permissions.administrator or await self.bot.is_owner(ctx.author):
            return True
        await ctx.send(embed=emb("❌ Only a server **Administrator** can customise the bot's profile in this server."))
        return False

    async def _image(self, ctx):
        """Image bytes from an attachment (or from the message you reply to)"""
        att = ctx.message.attachments[0] if ctx.message.attachments else None
        ref = ctx.message.reference.resolved if ctx.message.reference else None
        if att is None and isinstance(ref, discord.Message) and ref.attachments:
            att = ref.attachments[0]
        if att is None:
            raise ValueError("Attach an image to your message (or reply to a message that has one).")
        if att.size > MAX_IMG:
            raise ValueError("Image is too big (max 8 MB).")
        data = await att.read()
        try:
            from PIL import Image
            im = Image.open(io.BytesIO(data))
            fmt = im.format
            im.verify()
        except Exception:
            raise ValueError("That is not a valid image.")
        if fmt not in ("PNG", "JPEG", "GIF", "WEBP"):
            raise ValueError("Use a PNG, JPG, GIF or WEBP image.")
        return data, {"PNG": "png", "JPEG": "jpg", "GIF": "gif", "WEBP": "webp"}[fmt]

    async def _run(self, ctx, coro):
        """Run a profile change and show Discord's error if it fails"""
        try:
            await coro
            return True
        except ValueError as e:
            await ctx.send(embed=emb(f"❌ {e}"))
        except discord.Forbidden:
            await ctx.send(embed=emb("❌ I don't have permission for that in this server (for the name I need **Change Nickname**)."))
        except discord.HTTPException as e:
            await ctx.send(embed=emb(f"❌ Discord refused: `{(e.text or str(e))[:200]}`\n(Discord limits how often a profile can be changed. Try again in a bit.)"))
        return False

    @staticmethod
    def _mark(pf, field, on=True):
        mark = pf.setdefault("set", [])
        if on and field not in mark:
            mark.append(field)
        if not on and field in mark:
            mark.remove(field)

    @commands.command(name="bpfp", aliases=["botpfp"])
    @commands.guild_only()
    async def bpfp(self, ctx, action: str = None):
        """💎 Bot profile picture for THIS server only: bpfp (attach an image) | bpfp reset"""
        if not await self._gate(ctx):
            return
        pf = bprofile(ctx.guild)
        reset = (action or "").lower() in ("reset", "off", "default", "remove")

        async def work():
            BPROFILE_DIR.mkdir(exist_ok=True)
            if not reset:
                data, ext = await self._image(ctx)  # validate BEFORE touching the old picture
            for f in BPROFILE_DIR.glob(f"{ctx.guild.id}_pfp.*"):
                f.unlink(missing_ok=True)
            if reset:
                pf["pfp"] = None
            else:
                name = f"{ctx.guild.id}_pfp.{ext}"
                (BPROFILE_DIR / name).write_bytes(data)
                pf["pfp"] = name
            await apply_bot_avatar(ctx.guild)
        if await self._run(ctx, work()):
            await ctx.send(embed=emb("✅ The bot's profile picture in this server is back to default." if reset else
                                     "✅ New profile picture set **for this server only**."
                                     + (f" (decoration `{pf['deco']}` is on top)" if pf.get("deco") else "")))

    @commands.command(name="bbanner", aliases=["botbanner"])
    @commands.guild_only()
    async def bbanner(self, ctx, action: str = None):
        """💎 Bot banner for THIS server only: bbanner (attach an image) | bbanner reset"""
        if not await self._gate(ctx):
            return
        pf = bprofile(ctx.guild)
        reset = (action or "").lower() in ("reset", "off", "default", "remove")

        async def work():
            if reset:
                await ctx.guild.me.edit(banner=None)
            else:
                data, _ = await self._image(ctx)
                await ctx.guild.me.edit(banner=data)
            self._mark(pf, "banner", not reset)
            save_data()
        if await self._run(ctx, work()):
            await ctx.send(embed=emb("✅ Banner removed." if reset else "✅ Banner set **for this server only**."))

    @commands.command(name="bbio", aliases=["botbio"])
    @commands.guild_only()
    async def bbio(self, ctx, *, text: str = None):
        """💎 Bot bio (About me) for THIS server only: bbio <text> | bbio reset"""
        if not await self._gate(ctx):
            return
        if not text:
            return await ctx.send(embed=emb(f"Use: `{px(ctx)}bbio <text>` or `{px(ctx)}bbio reset`"))
        pf = bprofile(ctx.guild)
        reset = text.strip().lower() in ("reset", "off", "default", "remove")
        if not reset and len(text) > 400:
            return await ctx.send(embed=emb("❌ Bio is too long."))

        async def work():
            await ctx.guild.me.edit(bio=None if reset else text.strip())
            self._mark(pf, "bio", not reset)
            save_data()
        if await self._run(ctx, work()):
            await ctx.send(embed=emb("✅ Bio removed." if reset else "✅ Bio set **for this server only**."))

    @commands.command(name="bnameplate", aliases=["botnameplate", "bname"])
    @commands.guild_only()
    async def bnameplate(self, ctx, style: str = None, *, text: str = None):
        """💎 Styled display name (neon etc.) for THIS server only: bnameplate <style> <name> | bnameplate list | bnameplate reset"""
        if not await self._gate(ctx):
            return
        p = px(ctx)
        key = (style or "").lower()
        if key == "list" or not style:
            demo = "Auralis"
            lines = [f"`{k}` → {style_name(k, demo)}" for k in NAME_STYLES]
            return await ctx.send(embed=emb("\n".join(lines) + f"\n\nUse: `{p}bnameplate <style> <name>`\nExample: `{p}bnameplate neon Auralis`\n`{p}bnameplate reset` = normal name",
                                            "🏷️ Display name styles"))
        pf = bprofile(ctx.guild)
        if key in ("reset", "off", "default", "remove"):
            async def work_r():
                await ctx.guild.me.edit(nick=None)
                self._mark(pf, "nick", False)
                save_data()
            if await self._run(ctx, work_r()):
                await ctx.send(embed=emb("✅ Display name is back to normal in this server."))
            return
        if key not in NAME_STYLES or not text:
            return await ctx.send(embed=emb(f"Use: `{p}bnameplate <style> <name>` — see `{p}bnameplate list`"))
        nick = style_name(key, text.strip())
        if len(nick) > 32:
            return await ctx.send(embed=emb(f"❌ Too long: **{len(nick)}**/32 characters. Use a shorter name."))

        async def work():
            await ctx.guild.me.edit(nick=nick)
            self._mark(pf, "nick")
            save_data()
        if await self._run(ctx, work()):
            await ctx.send(embed=emb(f"✅ Display name in this server: **{nick}**"))

    @commands.command(name="bdeco", aliases=["botdeco"])
    @commands.guild_only()
    async def bdeco(self, ctx, preset: str = None):
        """💎 Decoration around the bot's avatar for THIS server only: bdeco <style> | bdeco custom (attach a PNG frame) | bdeco off"""
        if not await self._gate(ctx):
            return
        p = px(ctx)
        key = (preset or "").lower()
        if key in ("", "list"):
            return await ctx.send(embed=emb(" • ".join(f"`{k}`" for k in DECO_PRESETS)
                                            + f"\n\n`{p}bdeco <style>` • `{p}bdeco off`\n"
                                              f"`{p}bdeco custom` + attach your own **transparent PNG frame** (any decoration art you made or own) "
                                              f"— it is placed around the avatar like a Discord decoration.\n"
                                              f"Tip: set a picture first with `{p}bpfp`.", "✨ Avatar decorations"))
        pf = bprofile(ctx.guild)
        if key in ("off", "reset", "remove", "none"):
            async def work_off():
                pf["deco"] = None
                for f in BPROFILE_DIR.glob(f"{ctx.guild.id}_deco.*"):
                    f.unlink(missing_ok=True)
                pf["deco_file"] = None
                await apply_bot_avatar(ctx.guild)
            if await self._run(ctx, work_off()):
                await ctx.send(embed=emb("✅ Decoration removed."))
            return
        if key == "custom":
            async def work_c():
                data, ext = await self._image(ctx)
                from PIL import Image
                im = Image.open(io.BytesIO(data))
                if im.mode not in ("RGBA", "LA") and "transparency" not in im.info:
                    raise ValueError("Your frame needs a **transparent** background (PNG with an empty middle), otherwise it would cover the avatar.")
                BPROFILE_DIR.mkdir(exist_ok=True)
                for f in BPROFILE_DIR.glob(f"{ctx.guild.id}_deco.*"):
                    f.unlink(missing_ok=True)
                name = f"{ctx.guild.id}_deco.{ext}"
                (BPROFILE_DIR / name).write_bytes(data)
                pf["deco"], pf["deco_file"] = "custom", name
                await apply_bot_avatar(ctx.guild)
            async with ctx.typing():
                ok = await self._run(ctx, work_c())
            if ok:
                await ctx.send(embed=emb("✅ Your custom decoration is on the bot's avatar **in this server only**."))
            return
        if key not in DECO_PRESETS:
            return await ctx.send(embed=emb(f"❌ No such style. Options: {', '.join(f'`{k}`' for k in DECO_PRESETS)}, `custom`"))

        async def work():
            pf["deco"] = key
            await apply_bot_avatar(ctx.guild)
        async with ctx.typing():
            ok = await self._run(ctx, work())
        if ok:
            await ctx.send(embed=emb(f"✅ Decoration **{key}** added to the bot's avatar **in this server only**."))

    @commands.command(name="perks", aliases=["premiumfeatures", "pfeatures", "features"])
    async def perks(self, ctx):
        """Premium features"""
        on = bool(ctx.guild and guild_premium(ctx.guild.id))
        p = px(ctx)
        e = emb(("💎 This server is **Premium**." if on else "🔒 This server is not premium.")
                + "\nCustomise the bot **only in this server** (Administrator only):", "💎 Premium features")
        e.add_field(name="🖼️ Profile", value=f"`{p}bpfp` — profile picture\n`{p}bbanner` — banner\n`{p}bbio` — bio / About me", inline=False)
        e.add_field(name="🏷️ Name", value=f"`{p}bnameplate <style> <name>` — styled display name (neon, glow, royal…) • `{p}bnameplate list`", inline=False)
        e.add_field(name="✨ Decoration", value=f"`{p}bdeco <style>` — decoration around the avatar • `{p}bdeco custom` = your own PNG frame • `{p}bdeco list`", inline=False)
        e.set_footer(text=f"{p}premium = server status • {p}redeem <code> = activate")
        await ctx.send(embed=e)

    @commands.command(name="premium", aliases=["prem", "pstatus"])
    async def premium(self, ctx, server_id: int = None):
        """Premium status of this server (owner can check any server by ID)"""
        guild = ctx.guild
        if server_id and (server_id != (guild.id if guild else None)) and await self.bot.is_owner(ctx.author):
            guild = self.bot.get_guild(server_id)
            if guild is None:
                return await ctx.send(embed=emb("❌ I am not in that server."))
        if guild is None:
            return await ctx.send(embed=emb("Use this command inside a server."))
        if guild_premium(guild.id):
            exp = DATA["premium_guilds"].get(str(guild.id))
            lines = ["**Status:** 💎 Active"]
            if exp:
                days = max(1, math.ceil((exp - time.time()) / DAY))
                lines.append(f"**Ends:** {fmt_expiry(exp)}\n**Remaining:** {days} day{'s' if days != 1 else ''}")
            else:
                lines.append("**Ends:** ♾️ Lifetime")
            hist = [i for _, i in sorted(enumerate(i for i in DATA["codes_used"].values() if i.get("guild") == guild.id),
                                         key=lambda t: (t[1].get("at", 0), t[0]), reverse=True)]  # newest first
            if hist:
                last = hist[0]
                lines.append(f"\n**Activated by:** <@{last['user']}>\n**Plan:** {DURATIONS.get(last['dur'], (0, last['dur']))[1]}"
                             f"\n**On:** <t:{last['at']}:F>")
                if len(hist) > 1:
                    lines.append("\n**History**\n" + "\n".join(
                        f"• <@{i['user']}> — {DURATIONS.get(i['dur'], (0, i['dur']))[1]} — <t:{i['at']}:d>" for i in hist[:5]))
            else:
                lines.append("\n**Activated by:** set by the owner")
            lines.append(f"\nSee all perks: `{px(ctx)}perks`")
            e = emb("\n".join(lines), f"Premium • {guild.name}")
        else:
            e = emb(f"**Status:** ❌ Not active\n\nGet a code from the owner and activate it in this server with "
                    f"`{px(ctx)}redeem <code>`.\nSee what you get: `{px(ctx)}perks`", f"Premium • {guild.name}")
        await ctx.send(embed=e)


class Utility(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def cog_check(self, ctx):
        return ctx.guild is not None

    @commands.hybrid_command(name="avatar", aliases=["av", "pfp"])
    async def avatar(self, ctx, user: discord.User = None):
        """View someone's avatar enlarged"""
        user = user or ctx.author
        a = user.display_avatar
        e = emb(f"[PNG]({a.with_format('png').with_size(1024).url})  •  [WEBP]({a.with_format('webp').with_size(1024).url})",
                f"🖼️ {user.display_name}")
        e.set_image(url=a.with_size(1024).url)
        await ctx.send(embed=e)

    @commands.hybrid_command(name="userinfo", aliases=["ui", "whois"])
    async def userinfo(self, ctx, member: discord.Member = None):
        """User info (join date, roles, badges)"""
        m = member or ctx.author
        roles = [r.mention for r in reversed(m.roles) if r != ctx.guild.default_role][:10]
        e = discord.Embed(title=f"👤 {m}", color=m.color if m.color.value else COLOR)
        e.set_thumbnail(url=m.display_avatar.url)
        e.add_field(name="ID", value=str(m.id))
        e.add_field(name="Account bana", value=f"<t:{int(m.created_at.timestamp())}:R>")
        if m.joined_at:
            e.add_field(name="Server join", value=f"<t:{int(m.joined_at.timestamp())}:R>")
        e.add_field(name="Roles", value=" ".join(roles) or "None", inline=False)
        badges = DATA["badges"].get(str(m.id), [])
        if badges:
            e.add_field(name="Badges", value=", ".join(badges), inline=False)
        await ctx.send(embed=e)

    @commands.hybrid_command(name="profile", aliases=["me", "stats_me"])
    async def profile(self, ctx, member: discord.Member = None):
        """Your (or someone's) music profile: requests, liked songs, playlists, badges"""
        m = member or ctx.author
        uid = str(m.id)
        e = discord.Embed(title=f"🪪 {m.display_name}", color=m.color if m.color.value else COLOR)
        e.set_thumbnail(url=m.display_avatar.url)
        e.add_field(name="Songs requested", value=str(DATA["userstats"].get(uid, {}).get("requests", 0)))
        e.add_field(name="Liked songs", value=str(len(DATA["liked"].get(uid, []))))
        e.add_field(name="Playlists", value=str(len(DATA["playlists"].get(uid, {}))))
        badges = DATA["badges"].get(uid, [])
        e.add_field(name="Badges", value=", ".join(badges) if badges else "None", inline=False)
        await ctx.send(embed=e)

    @commands.hybrid_command(name="serverinfo", aliases=["si", "guildinfo"])
    async def serverinfo(self, ctx):
        """Server info"""
        g = ctx.guild
        e = discord.Embed(title=f"🏠 {g.name}", color=COLOR)
        if g.icon:
            e.set_thumbnail(url=g.icon.url)
        e.add_field(name="Owner", value=f"<@{g.owner_id}>")
        e.add_field(name="Members", value=str(g.member_count))
        e.add_field(name="Channels", value=f"{len(g.text_channels)} text • {len(g.voice_channels)} voice")
        e.add_field(name="Roles", value=str(len(g.roles)))
        e.add_field(name="Boosts", value=f"{g.premium_subscription_count} (Level {g.premium_tier})")
        e.add_field(name="Bana", value=f"<t:{int(g.created_at.timestamp())}:R>")
        e.set_footer(text=f"ID: {g.id}")
        await ctx.send(embed=e)


# --------------------------------------------------------------------------- #
#  Fun cog
# --------------------------------------------------------------------------- #
EIGHT = ["Yes, definitely!", "Not sure, ask again.", "Not in my opinion.", "Definitely not!", "Looks like yes.",
         "Hard to say right now.", "All signs say yes.", "Don't get your hopes up.", "Absolutely!", "Ask again later."]


class Fun(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="8ball", aliases=["eightball"])
    async def eightball(self, ctx, *, question: str):
        """Ask the magic 8-ball a question"""
        await ctx.send(embed=emb(f"❓ **{question[:200]}**\n🎱 {random.choice(EIGHT)}", "🎱 Magic 8-ball"))

    @commands.hybrid_command(name="coinflip", aliases=["flip", "coin"])
    async def coinflip(self, ctx):
        """Flip a coin: Heads or Tails"""
        await ctx.send(embed=emb(f"🪙 **{random.choice(['Heads', 'Tails'])}**", "Coin flip"))

    @commands.hybrid_command(name="roll", aliases=["dice"])
    async def roll(self, ctx, sides: int = 6, count: int = 1):
        """Roll dice: roll <sides> <how many> (max 20 dice)"""
        if not (2 <= sides <= 1000 and 1 <= count <= 20):
            return await ctx.send(embed=emb("❌ Keep sides between 2-1000 and count between 1-20."))
        rolls = [random.randint(1, sides) for _ in range(count)]
        extra = f"\nTotal: **{sum(rolls)}**" if count > 1 else ""
        await ctx.send(embed=emb(f"🎲 d{sides} x{count}: **{', '.join(map(str, rolls))}**{extra}", "Dice roll"))

    @commands.hybrid_command(name="choose", aliases=["pick"])
    async def choose(self, ctx, *, options: str):
        """Pick one of the options: choose pizza | burger | biryani"""
        opts = [o.strip() for o in re.split(r"[|,]", options) if o.strip()]
        if len(opts) < 2:
            return await ctx.send(embed=emb("❌ Give at least 2 options, separated by `|` or `,`."))
        await ctx.send(embed=emb(f"🤔 My pick: **{random.choice(opts)[:200]}**", "Choose"))

    @commands.command(name="poll")
    @commands.guild_only()
    async def poll(self, ctx, *, text: str):
        """Create a poll: poll Question | option 1 | option 2 (max 9 options)"""
        parts = [x.strip() for x in text.split("|") if x.strip()]
        if len(parts) < 3 or len(parts) > 10:
            return await ctx.send(embed=emb(f"Use: `{px(ctx)}poll Question | option 1 | option 2` (2 to 9 options)"))
        q, opts = parts[0], parts[1:]
        nums = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣"]
        msg = await ctx.send(embed=emb("\n".join(f"{nums[i]} {o[:100]}" for i, o in enumerate(opts)), f"📊 {q[:200]}"))
        for i in range(len(opts)):
            try:
                await msg.add_reaction(nums[i])
            except discord.HTTPException:
                break


# --------------------------------------------------------------------------- #
#  Config cog (prefix)
# --------------------------------------------------------------------------- #
class Config(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="vcset", aliases=["homevc", "sethomevc"])
    @commands.guild_only()
    async def vcset(self, ctx, *, channel: str = None):
        """The bot's own voice channel (24/7): vcset <voice channel / link> | vcset off | vcset (view)"""
        cur = vc_home_id(ctx.guild)
        if channel is None:
            if cur:
                msg = f"🏠 Home voice channel: <#{cur}>\nTo change: `{px(ctx)}vcset <voice channel or link>`\nTo remove: `{px(ctx)}vcset off`"
            else:
                msg = f"🏠 No home voice channel is set right now.\nTo set: `{px(ctx)}vcset <voice channel or link>`"
            return await ctx.send(embed=emb(msg))
        if not (ctx.author.guild_permissions.manage_guild or await self.bot.is_owner(ctx.author)):
            return await ctx.send(embed=emb("❌ You need the **Manage Server** permission to set a home voice channel."))
        if channel.strip().lower() in ("off", "remove", "reset", "clear", "none", "disable"):
            if vc_home_clear(ctx.guild):
                return await ctx.send(embed=emb("✅ Home voice channel removed. The bot will now leave normally (when alone)."))
            return await ctx.send(embed=emb("No home voice channel was set."))
        ch, err = parse_vc_arg(ctx.guild, channel)
        if err:
            return await ctx.send(embed=emb(f"❌ {err}"))
        err = await vc_home_set(ctx.guild, ch)
        if err:
            return await ctx.send(embed=emb(f"❌ {err}"))
        await ctx.send(embed=emb(f"✅ Home voice channel set: {ch.mention}\nThe bot will now always stay here (even after a restart). This is set for this server only."))

    @commands.command(name="prefix", aliases=["setprefix"])
    @commands.guild_only()
    async def prefix(self, ctx, new: str = None):
        """View/change the server prefix: prefix <new> or prefix reset"""
        cur = guild_prefix(ctx.guild)
        if new is None:
            return await ctx.send(embed=emb(f"🏷️ Current prefix: **{cur}**\nTo change: `{px(ctx)}prefix <new>`"))
        if not (ctx.author.guild_permissions.manage_guild or await self.bot.is_owner(ctx.author)):
            return await ctx.send(embed=emb("❌ You need the **Manage Server** permission to change the prefix."))
        if new.lower() in ("reset", "default"):
            DATA["prefixes"].pop(str(ctx.guild.id), None)
            new = PREFIX
        elif len(new) > 5:
            return await ctx.send(embed=emb("❌ Keep the prefix to 5 characters or fewer."))
        else:
            DATA["prefixes"][str(ctx.guild.id)] = new
        save_data()
        await ctx.send(embed=emb(f"✅ This server's prefix is now **{new}**.\nExample: `{new}{' ' if new[-1:].isalnum() else ''}play despacito`"))

    @commands.command(name="announce")
    @commands.guild_only()
    async def announce_cmd(self, ctx, state: str = None):
        """Now Playing message on/off: announce on | announce off"""
        gid = ctx.guild.id
        off = gid in DATA["noannounce"]
        if state is None:
            return await ctx.send(embed=emb(f"📣 Now Playing message: **{'OFF' if off else 'ON'}**\nTo change: `{px(ctx)}announce on` or `off`"))
        if not (ctx.author.guild_permissions.manage_guild or await self.bot.is_owner(ctx.author)):
            return await ctx.send(embed=emb("❌ You need the **Manage Server** permission for this."))
        if state.lower() in ("on", "enable", "yes"):
            if off:
                DATA["noannounce"].remove(gid)
            msg = "📣 Now Playing message **ON**."
        elif state.lower() in ("off", "disable", "no"):
            if not off:
                DATA["noannounce"].append(gid)
            msg = "🔇 Now Playing message **OFF** (buttons won't show either)."
        else:
            return await ctx.send(embed=emb(f"Use: `{px(ctx)}announce on` or `off`"))
        save_data()
        await ctx.send(embed=emb(msg))

    @commands.command(name="dj")
    @commands.guild_only()
    async def dj(self, ctx, action: str = None, role: discord.Role = None):
        """DJ role: dj set @role | dj remove (only DJs can skip/stop/change volume, etc.)"""
        rid = DATA["dj"].get(str(ctx.guild.id))
        if action is None:
            if rid:
                return await ctx.send(embed=emb(f"🎛️ DJ role: <@&{rid}>\nOnly DJs / Manage Server users can use skip, stop, volume, loop, filter, etc. Everyone else can use `voteskip`."))
            return await ctx.send(embed=emb(f"🎛️ No DJ role is set (everyone can control playback).\nTo set: `{px(ctx)}dj set @role`"))
        if not (ctx.author.guild_permissions.manage_guild or await self.bot.is_owner(ctx.author)):
            return await ctx.send(embed=emb("❌ You need the **Manage Server** permission to change the DJ role."))
        action = action.lower()
        if action == "set" and role:
            DATA["dj"][str(ctx.guild.id)] = role.id
            save_data()
            return await ctx.send(embed=emb(f"✅ DJ role: {role.mention}"))
        if action in ("remove", "off", "reset", "clear"):
            DATA["dj"].pop(str(ctx.guild.id), None)
            save_data()
            return await ctx.send(embed=emb("✅ DJ role removed, everyone can control playback now."))
        await ctx.send(embed=emb(f"Use: `{px(ctx)}dj set @role` or `{px(ctx)}dj remove`"))

    async def _channel_arg(self, ctx, target):
        try:
            return await commands.TextChannelConverter().convert(ctx, target)
        except commands.BadArgument:
            return None

    @commands.command(name="musicchannel", aliases=["mc"])
    @commands.guild_only()
    async def musicchannel(self, ctx, target: str = None):
        """Restrict music commands to one channel: musicchannel #channel | musicchannel off"""
        cid = DATA["musicch"].get(str(ctx.guild.id))
        if target is None:
            return await ctx.send(embed=emb(f"🎵 Music channel: {f'<#{cid}>' if cid else 'not set (works in every channel)'}\nSet: `{px(ctx)}musicchannel #channel` • Remove: `{px(ctx)}musicchannel off`"))
        if not (ctx.author.guild_permissions.manage_guild or await self.bot.is_owner(ctx.author)):
            return await ctx.send(embed=emb("❌ You need the **Manage Server** permission for this."))
        if target.lower() in ("off", "reset", "remove", "none"):
            DATA["musicch"].pop(str(ctx.guild.id), None)
            save_data()
            return await ctx.send(embed=emb("✅ Music channel lock removed."))
        ch = await self._channel_arg(ctx, target)
        if not ch:
            return await ctx.send(embed=emb("❌ Channel not found. Mention a `#channel`."))
        DATA["musicch"][str(ctx.guild.id)] = ch.id
        save_data()
        await ctx.send(embed=emb(f"✅ Music commands will now only work in {ch.mention} (Manage Server users can use them anywhere)."))

    @commands.command(name="requestchannel", aliases=["rc"])
    @commands.guild_only()
    async def requestchannel(self, ctx, target: str = None):
        """Song request channel: just type a song name/link there and the bot plays it"""
        cid = DATA["reqch"].get(str(ctx.guild.id))
        if target is None:
            return await ctx.send(embed=emb(f"📥 Request channel: {f'<#{cid}>' if cid else 'not set'}\nSet: `{px(ctx)}requestchannel #channel` • Remove: `{px(ctx)}requestchannel off`"))
        if not (ctx.author.guild_permissions.manage_guild or await self.bot.is_owner(ctx.author)):
            return await ctx.send(embed=emb("❌ You need the **Manage Server** permission for this."))
        if target.lower() in ("off", "reset", "remove", "none"):
            DATA["reqch"].pop(str(ctx.guild.id), None)
            save_data()
            return await ctx.send(embed=emb("✅ Request channel removed."))
        ch = await self._channel_arg(ctx, target)
        if not ch:
            return await ctx.send(embed=emb("❌ Channel not found. Mention a `#channel`."))
        DATA["reqch"][str(ctx.guild.id)] = ch.id
        save_data()
        await ctx.send(embed=emb(f"✅ {ch.mention} is now the request channel. Just type a song name or link there."))

    @commands.command(name="defaultvolume", aliases=["defvol"])
    @commands.guild_only()
    async def defaultvolume(self, ctx, level: int = None):
        """Default volume for new players (1-150): defaultvolume <number>"""
        cur = DATA["defvol"].get(str(ctx.guild.id), 100)
        if level is None:
            return await ctx.send(embed=emb(f"🔈 Default volume: **{cur}%**\nChange: `{px(ctx)}defaultvolume <1-150>`"))
        if not (ctx.author.guild_permissions.manage_guild or await self.bot.is_owner(ctx.author)):
            return await ctx.send(embed=emb("❌ You need the **Manage Server** permission for this."))
        if not 1 <= level <= 150:
            return await ctx.send(embed=emb("❌ Keep it between 1 and 150."))
        DATA["defvol"][str(ctx.guild.id)] = level
        save_data()
        await ctx.send(embed=emb(f"✅ Default volume **{level}%** (applies from the next player)."))

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return
        if message.content.strip() in (f"<@{self.bot.user.id}>", f"<@!{self.bot.user.id}>"):
            g = guild_prefix(message.guild)
            sp = " " if g[-1:].isalnum() else ""
            await message.channel.send(embed=emb(f"My prefix: **{g}**\n`{g}{sp}help` for commands."))
            return
        # song request channel: any message = a play request
        rid = DATA["reqch"].get(str(message.guild.id))
        if rid and message.channel.id == rid and message.author.id not in DATA["blacklist"]:
            ctx = await self.bot.get_context(message)
            query = message.content.strip()
            if ctx.valid or not query:
                return
            try:
                await ctx.invoke(self.bot.get_cog("Music").play, query=query)
            except Exception as e:
                print("[request channel]", repr(e))
            try:
                await message.delete()
            except discord.HTTPException:
                pass


# --------------------------------------------------------------------------- #
#  Bot setup
# --------------------------------------------------------------------------- #
async def get_prefix(bot, message):
    """The prefix is case-insensitive; letter-based prefixes need a space after them (G play)."""
    content = message.content
    base = guild_prefix(message.guild)
    mentions = [f"<@{bot.user.id}>", f"<@!{bot.user.id}>"]
    for cand in [base] + mentions:
        pat = re.escape(cand) + (r"\s+" if (cand == base and cand[-1:].isalnum()) else r"\s*")
        m = re.match(pat, content, re.I)
        if m:
            return [m.group(0)]
    if np_active(message.author.id):
        return [""]
    return [base]



def to_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


# The website + dashboard is NOT part of the bot any more: see the dashboard/ folder.
# bridge.py is the small link that lets the dashboard talk to this bot (set DASHBOARD_LINK_URL / DASHBOARD_LINK_KEY in .env).


intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.voice_states = True

class AuralisBot(commands.Bot):
    async def close(self):
        try:
            save_queues()  # save the queues before shutting down
        except Exception as e:
            print("[queues] save fail:", e)
        link = getattr(self, "_link", None)
        if link is not None:
            link.stop()
        await super().close()


bot = AuralisBot(
    command_prefix=get_prefix,
    intents=intents,
    owner_ids=OWNER_IDS or None,
    case_insensitive=True,
    help_command=AuralisHelp(),
)


@bot.check
async def not_blacklisted(ctx):
    if ctx.author.id in DATA["blacklist"] and not await bot.is_owner(ctx.author):
        if ctx.interaction:
            await ctx.send("🚫 You are blacklisted.", ephemeral=True)
        return False
    return True


_last_cmd = {}


@bot.check
async def cooldown_check(ctx):
    """Anti-spam: a 1.5 sec gap between each user's commands (not applied to owners)"""
    if await bot.is_owner(ctx.author):
        return True
    now = time.monotonic()
    if now - _last_cmd.get(ctx.author.id, 0) < 1.5:
        if ctx.interaction:
            await ctx.send("⏳ Slow down!", ephemeral=True)
        return False
    _last_cmd[ctx.author.id] = now
    if len(_last_cmd) > 5000:
        _last_cmd.clear()
    return True


STATUS_INTERVAL = 30  # seconds (don't go below 20s because of Discord's rate limit)


def status_list():
    """Live status messages (the next one shows every 30 sec)"""
    music = bot.get_cog("Music")
    playing = sum(1 for pl in music.players.values() if pl.current) if music else 0
    users = sum(g.member_count or 0 for g in bot.guilds)
    P = PREFIX
    return [
        (discord.ActivityType.listening, f"{P} help"),
        (discord.ActivityType.listening, f"{P} play <name/url>"),
        (discord.ActivityType.watching, f"{len(bot.guilds)} servers • {users} users"),
        (discord.ActivityType.playing, f"🎚️ {P} filter bassboost"),
        (discord.ActivityType.listening, f"Music in {playing} server(s) 🎵" if playing else f"{P} like • {P} playlist"),
        (discord.ActivityType.playing, f"{P} 247 • {P} voteskip"),
    ]


@tasks.loop(seconds=STATUS_INTERVAL)
async def rotate_status():
    items = status_list()
    kind, text = items[rotate_status.current_loop % len(items)]
    await bot.change_presence(activity=discord.Activity(type=kind, name=text))


@rotate_status.before_loop
async def before_rotate_status():
    await bot.wait_until_ready()


@bot.check
async def dj_check(ctx):
    if not ctx.guild or ctx.command is None or ctx.command.name not in DJ_COMMANDS:
        return True
    if dj_allowed(ctx.author, ctx.guild, ctx.voice_client):
        return True
    await ctx.send(embed=emb(f"🎛️ This command is for <@&{DATA['dj'].get(str(ctx.guild.id))}> (DJ) only. Use `voteskip` to skip."))
    return False


@bot.check
async def premium_check(ctx):
    if not PREMIUM_ONLY or not ctx.guild or ctx.command is None or ctx.command.name not in PREMIUM_ONLY:
        return True
    if guild_premium(ctx.guild.id) or await bot.is_owner(ctx.author):
        return True
    await ctx.send(embed=emb(f"💎 `{ctx.command.name}` is a **Premium** feature. Get a code from the owner and activate it with "
                             f"`{px(ctx)}redeem <code>`."))
    return False


MUSIC_COGS = {"Music", "Filters", "Favourites"}


@bot.check
async def music_channel_check(ctx):
    if not ctx.guild or ctx.command is None or ctx.command.cog_name not in MUSIC_COGS:
        return True
    cid = DATA["musicch"].get(str(ctx.guild.id))
    if not cid or ctx.channel.id == cid or ctx.author.guild_permissions.manage_guild:
        return True
    if ctx.interaction:
        await ctx.send(f"🎵 Music commands only work in <#{cid}>.", ephemeral=True)
    else:
        await ctx.send(embed=emb(f"🎵 Music commands only work in <#{cid}>."), delete_after=8)
    return False


async def auto_sync_slash():
    """Sync slash commands only if they changed (to avoid rate limits)"""
    sig = hashlib.md5(json.dumps(sorted((c.name, c.description) for c in bot.tree.get_commands())).encode()).hexdigest()
    if DATA.get("slash_sig") == sig:
        return
    try:
        synced = await bot.tree.sync()
        DATA["slash_sig"] = sig
        save_data()
        print(f"[slash] {len(synced)} slash commands synced.")
    except Exception as e:
        print("[slash] sync fail:", e)


def save_queues():
    """Save running queues to queues.json (for auto-resume after a restart)"""
    music = bot.get_cog("Music")
    out = {}
    if music:
        for gid, p in music.players.items():
            g = bot.get_guild(gid)
            vc = g.voice_client if g else None
            if not vc or not p.current:
                continue
            out[str(gid)] = {
                "vc": vc.channel.id, "text": p.channel.id if p.channel else None,
                "pos": p.position, "paused": vc.is_paused(), "loop": p.loop, "volume": p.volume,
                "speed": p.speed, "filter": p.filter_name, "autoplay": p.autoplay,
                "current": track_to_dict(p.current), "queue": [track_to_dict(t) for t in list(p.queue)[:100]],
            }
    try:
        _atomic_write(QUEUE_FILE, json.dumps(out))
    except Exception as e:
        print("[queues] save fail:", e)


@tasks.loop(seconds=20)
async def save_queues_loop():
    save_queues()


async def resume_queues():
    """Resume the music that was playing before the restart (if someone is listening in the VC)"""
    try:
        data = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return
    music = bot.get_cog("Music")
    for gid, st in data.items():
        try:
            guild = bot.get_guild(int(gid))
            if not guild or guild.voice_client:
                continue
            ch = guild.get_channel(st["vc"])
            if not ch or not [m for m in ch.members if not m.bot]:
                continue
            await vc_connect(ch)
            p = music.get_player(guild)
            p.channel = guild.get_channel(st.get("text")) if st.get("text") else None
            p.loop, p.volume, p.speed, p.autoplay = st.get("loop", "off"), st.get("volume", 1.0), st.get("speed", 1.0), st.get("autoplay", False)
            fl = FILTERS.get(st.get("filter"))
            if fl:
                p.filter_name, (p.filter_chain, p.fspeed) = st["filter"], fl
            p.queue = deque(dict_to_track(d, None) for d in st.get("queue", []))
            p.current = dict_to_track(st["current"], None)
            await music.start_track(guild, position=st.get("pos", 0), announce=True)
            if st.get("paused") and guild.voice_client and guild.voice_client.is_playing():
                await guild.voice_client.pause(True)
                p.paused_at = time.monotonic()
            print(f"[resume] {guild.name}: {p.current.title}")
            await asyncio.sleep(1)
        except Exception as e:
            print(f"[resume] {gid} fail:", repr(e))


async def startup_voice():
    if not await wait_for_lavalink(20) and DATA["lavalink_auto"]["on"]:
        await ll_failover("main Lavalink is offline at startup")
    await resume_queues()
    await rejoin_247()
    if not save_queues_loop.is_running():
        save_queues_loop.start()


async def log_error(ctx, error):
    if not LOG_CHANNEL_ID:
        return
    ch = bot.get_channel(LOG_CHANNEL_ID)
    if not ch:
        return
    tb = "".join(traceback.format_exception(type(error), error, error.__traceback__))[-1500:]
    e = discord.Embed(title=f"⚠️ Error: {ctx.command}", color=0xED4245,
                      description=f"Server: **{ctx.guild}** • User: **{ctx.author}**\n```py\n{tb}```")
    try:
        await ch.send(embed=e)
    except discord.HTTPException:
        pass


async def log_event(title, guild, color):
    if not LOG_CHANNEL_ID:
        return
    ch = bot.get_channel(LOG_CHANNEL_ID)
    if not ch:
        return
    e = discord.Embed(title=title, color=color,
                      description=f"**{guild.name}** (`{guild.id}`)\nMembers: **{guild.member_count}**\nOwner: <@{guild.owner_id}>\nTotal servers: **{len(bot.guilds)}**")
    try:
        await ch.send(embed=e)
    except discord.HTTPException:
        pass


@bot.event
async def on_guild_join(guild):
    await log_event("✅ Server joined", guild, 0x57F287)
    ch = guild.system_channel
    if not (ch and ch.permissions_for(guild.me).send_messages):
        ch = next((c for c in guild.text_channels if c.permissions_for(guild.me).send_messages), None)
    if ch:
        sp = " " if PREFIX[-1:].isalnum() else ""
        try:
            await ch.send(embed=emb(
                f"Thanks for adding me! 🎵\nPrefix: **{PREFIX}**  •  `{PREFIX}{sp}help` to see all commands\n"
                f"Start music: `{PREFIX}{sp}play <name/url>` or `/play`\nTo change the prefix: `{PREFIX}{sp}prefix <new>`",
                "👋 Z7 Esports"))
        except discord.HTTPException:
            pass


@bot.event
async def on_guild_remove(guild):
    await log_event("❌ Server left", guild, 0xED4245)


# --------------------------------------------------------------------------- #
#  Home voice channel (vcset): the bot always stays in this VC of this server
# --------------------------------------------------------------------------- #
def vc_home_id(guild):
    cid = DATA.get("vc_home", {}).get(str(guild.id))
    return int(cid) if cid else None


def vc_home_clear(guild):
    gid = str(guild.id)
    had = DATA.setdefault("vc_home", {}).pop(gid, None) is not None
    if had:
        if guild.id in DATA["stay"]:
            DATA["stay"].remove(guild.id)
        DATA["stay_vc"].pop(gid, None)
        save_data()
    return had


async def vc_home_set(guild, ch):
    """Set the home VC and join it now. Returns an error string on failure, None on success."""
    if ch.guild.id != guild.id:
        return "Only a voice channel from this server can be set."
    perms = ch.permissions_for(guild.me)
    if not (perms.view_channel and perms.connect and perms.speak):
        return f"I need View Channel, Connect and Speak permissions in {ch.mention}."
    vc = guild.voice_client
    try:
        if vc is None:
            await vc_connect(ch)
        elif vc.channel.id != ch.id:
            if vc.is_playing() or vc.is_paused():
                return "Music is currently playing in another voice channel. `stop` it first, then run vcset."
            await vc.move_to(ch)
    except Exception as e:
        return f"Could not join: {str(e)[:150]}"
    gid = str(guild.id)
    DATA.setdefault("vc_home", {})[gid] = ch.id
    if guild.id not in DATA["stay"]:
        DATA["stay"].append(guild.id)
    DATA["stay_vc"][gid] = ch.id
    save_data()
    return None


def parse_vc_arg(guild, text):
    """(voice_channel, error). Mention / ID / channel link / name. A link or ID from another server is rejected."""
    text = (text or "").strip()
    m = re.search(r"discord(?:app)?\.com/channels/(\d+)/(\d+)", text)
    cid = None
    if m:
        if int(m.group(1)) != guild.id:
            return None, "This link is from another server. Only a voice channel from this server can be set."
        cid = int(m.group(2))
    else:
        m = re.fullmatch(r"<#(\d+)>|(\d{15,25})", text)
        if m:
            cid = int(m.group(1) or m.group(2))
    if cid is not None:
        ch = guild.get_channel(cid)
    else:
        ch = discord.utils.find(lambda c: c.name.lower() == text.lower(), list(guild.voice_channels) + list(guild.stage_channels))
    if ch is None or not isinstance(ch, (discord.VoiceChannel, discord.StageChannel)):
        return None, "No such voice channel found in this server. Provide a voice channel mention, ID or link."
    return ch, None


@tasks.loop(seconds=45)
async def home_watch():
    """Servers with a home VC: bring the bot back if it got kicked out for any reason"""
    for gid in list(DATA["premium_guilds"]):
        guild_premium(gid)  # drop expired premium
    for gid in list(DATA["bprofile"]):  # premium ended -> the bot's profile in that server goes back to normal
        g = bot.get_guild(int(gid))
        if g and not guild_premium(g.id):
            try:
                await reset_server_profile(g)
            except Exception as e:
                print(f"[premium] profile reset failed {gid}:", repr(e)[:120])
    for gid, cid in list(DATA.get("vc_home", {}).items()):
        guild = bot.get_guild(int(gid))
        if not guild:
            continue
        ch = guild.get_channel(int(cid))
        if ch is None:
            vc_home_clear(guild)  # the channel was deleted
            continue
        await safe_rejoin(guild, ch)


async def rejoin_247():
    """Rejoin the voice channels of 24/7-mode servers after a restart"""
    for gid, cid in list(DATA["stay_vc"].items()):
        guild = bot.get_guild(int(gid))
        ch = guild.get_channel(cid) if guild else None
        if not ch or guild.voice_client:
            continue
        if await safe_rejoin(guild, ch):
            print(f"[247] rejoined {guild.name} / {ch.name}")


# --------------------------------------------------------------------------- #
#  AUTOFIX: the bot repairs voice glitches by itself (what you used to do with the restart command)
#   1. voice connection is down / playback froze (Lavalink stopped sending updates) -> reconnect + resume the song
#   2. Discord shows the bot in a VC but the bot has no connection ("ghost" session)  -> clear it
#   3. a server keeps breaking after 3 fixes in 10 min -> tell the channel; if 2 servers do -> restart the bot
#      (queues are saved and resume; at most ONE automatic restart per hour, so it can never restart-loop)
#  Owner: !autofix  |  !autofix on/off  |  !autofix restart on/off  |  !autofix quiet on/off
# --------------------------------------------------------------------------- #
AF_MAX_FIXES, AF_WINDOW = 3, 600
AF_RESTART_STAMP = Path(__file__).with_name(".autofix_restart")
_AF = {}
_AF_LOG = deque(maxlen=15)
_AF_GAVE_UP = deque()  # (timestamp, guild_id)


def af_log(msg):
    print("[autofix]", msg)
    _AF_LOG.append(f"<t:{int(time.time())}:T> {msg}")


def _af(gid):
    return _AF.setdefault(gid, {"strikes": [], "bad": 0, "dead_since": None, "ghost": 0, "gave_up": 0.0})


async def autofix_restart_if_needed():
    if not DATA["autofix"]["restart"]:
        return
    now = time.time()
    while _AF_GAVE_UP and now - _AF_GAVE_UP[0][0] > 900:
        _AF_GAVE_UP.popleft()
    if len({g for _, g in _AF_GAVE_UP}) < 2:
        return  # one broken server is not worth restarting everybody
    try:
        last = float(AF_RESTART_STAMP.read_text())
    except (OSError, ValueError):
        last = 0.0
    if now - last < 3600:
        af_log("restart needed but one already happened in the last hour: skipping")
        return
    try:
        AF_RESTART_STAMP.write_text(str(now))
    except OSError:
        return  # cannot remember it -> better not restart (avoids loops)
    af_log("several servers could not be repaired: restarting the bot (queues will resume)")
    save_data()
    save_queues()
    await asyncio.sleep(1)
    os.execv(sys.executable, [sys.executable] + sys.argv)


async def autofix_repair(music, guild, p, why):
    st = _af(guild.id)
    now = time.time()
    st["strikes"] = [t for t in st["strikes"] if now - t < AF_WINDOW]
    quiet = DATA["autofix"]["quiet"]
    if len(st["strikes"]) >= AF_MAX_FIXES:
        if now - st["gave_up"] > AF_WINDOW:
            st["gave_up"] = now
            _AF_GAVE_UP.append((now, guild.id))
            af_log(f"{guild.name}: still broken after {AF_MAX_FIXES} fixes ({why})")
            if not quiet:
                await safe_send(p.channel, embed=emb("⚠️ Auto-fix could not repair the voice here. Try `forcefix`."), delete_after=60)
            await autofix_restart_if_needed()
        return
    st["strikes"].append(now)
    st["bad"] = 0
    af_log(f"{guild.name}: {why} -> reconnecting")
    try:
        ok = await music.reconnect_resume(guild, p)
    except Exception as e:
        af_log(f"{guild.name}: reconnect failed: {repr(e)[:100]}")
        return
    if ok and not quiet:
        await safe_send(p.channel, embed=emb("🔧 Auto-fix: the voice glitch was repaired, music is playing again."), delete_after=20)


async def autofix_check(music, guild, p):
    vc = guild.voice_client
    st = _af(guild.id)
    if vc is None or p.current is None:
        st["bad"], st["dead_since"] = 0, None
        return
    now = time.monotonic()
    problem = None
    if not getattr(vc, "connected", True):
        st["dead_since"] = st["dead_since"] or now
        if now - st["dead_since"] > 12:
            problem = "the voice connection was down"
    else:
        st["dead_since"] = None
        paused = bool(getattr(vc, "paused", False) or p.paused_at or p.auto_paused)
        if not paused and now - p.started > 30:
            last = getattr(vc, "_last_update", None)
            if last is None or (time.monotonic_ns() - last) / 1e9 > 25:
                problem = "playback froze (Lavalink stopped sending updates)"
            elif not vc.playing:
                problem = "a song is loaded but nothing is playing"
    if not problem:
        st["bad"] = 0
        return
    st["bad"] += 1
    if st["bad"] >= 2:  # must be seen twice in a row (about 20-40 s) so a normal song change never triggers it
        await autofix_repair(music, guild, p, problem)


@tasks.loop(seconds=20)
async def autofix_watch():
    if not DATA["autofix"]["on"]:
        return
    music = bot.get_cog("Music")
    if not music:
        return
    for gid, p in list(music.players.items()):
        guild = bot.get_guild(gid)
        if guild and music.players.get(gid) is p:
            try:
                await autofix_check(music, guild, p)
            except Exception as e:
                print("[autofix] check failed:", repr(e)[:150])
    for guild in bot.guilds:  # "ghost" session: Discord thinks we are in a VC, but we have no connection
        st = _af(guild.id)
        me = guild.me
        if me and me.voice and me.voice.channel and guild.voice_client is None:
            st["ghost"] += 1
            if st["ghost"] >= 2:
                st["ghost"] = 0
                try:
                    await guild.change_voice_state(channel=None)
                    af_log(f"{guild.name}: cleared a ghost voice session")
                except Exception as e:
                    print("[autofix] ghost clear failed:", repr(e)[:100])
        else:
            st["ghost"] = 0


@tasks.loop(seconds=30)
async def lavalink_watch():
    """If your main Lavalink was offline at startup, keep trying to connect to it"""
    if _node("main") is None:
        await lavalink_connect()


@bot.event
async def setup_hook():
    for cog in (Music, Filters, Favourites, Info, Utility, Fun, Config, Premium, Owner):
        await bot.add_cog(cog(bot))
    try:
        from types import SimpleNamespace
        from database import Database
        if not hasattr(bot, "config"):
            bot.config = SimpleNamespace(
                owner_ids=tuple(globals().get("OWNER_IDS", ()) or ()),
                ss_default_required_count=int(os.getenv("SS_DEFAULT_REQUIRED_COUNT", "4")),
                ss_default_target_keyword=os.getenv("SS_DEFAULT_TARGET_KEYWORD", "z7esports.in"),
                ss_ela_suspicious_threshold=float(os.getenv("SS_ELA_SUSPICIOUS_THRESHOLD", "18.5")),
                ss_phash_max_distance=int(os.getenv("SS_PHASH_MAX_DISTANCE", "6")),
            )
        if not hasattr(bot, "db"):
            from pathlib import Path
            bot.db = Database(Path(os.getenv("DATABASE_PATH", "data/nexus.db")))
            await bot.db.connect()
        await bot.load_extension("cogs.ss_verification")
    except Exception as e:
        print("[ss_verification] could not load:", repr(e))
    try:
        await bot.load_extension("cogs.tickets")
    except Exception as e:
        print("[tickets] could not load:", repr(e))
    await lavalink_connect()
    if not lavalink_watch.is_running():
        lavalink_watch.start()
    try:
        import bridge
        bot._link = bridge.start(bot, globals())  # link to the separate dashboard (does nothing if DASHBOARD_LINK_URL is empty)
    except Exception as e:
        print("[link] could not start the dashboard link:", repr(e))


@bot.event
async def on_ready():
    enforce_branding()
    clog("Bot", f"Logged in as {bot.user}")
    clog("Bot", f"Serving {len(bot.guilds)} guilds")
    clog("Bot", f"Default prefix: {PREFIX}")
    if not rotate_status.is_running():
        rotate_status.start()
    if not home_watch.is_running():
        home_watch.start()
    if not autofix_watch.is_running():
        autofix_watch.start()
    if not lavalink_quality_watch.is_running():
        lavalink_quality_watch.start()
    if not getattr(bot, "_voice_started", False):
        bot._voice_started = True
        asyncio.create_task(startup_voice())
    if not getattr(bot, "_slash_started", False):
        bot._slash_started = True
        await auto_sync_slash()
    if not getattr(bot, "_icons_started", False):
        bot._icons_started = True
        asyncio.create_task(load_icons(bot))


@bot.event
async def on_command_error(ctx, error):
    error = getattr(error, "original", error)
    if isinstance(error, commands.MissingPermissions):
        return await ctx.send(embed=emb("❌ You don't have permission."))
    if isinstance(error, (commands.CommandNotFound, commands.CheckFailure)):
        return
    if isinstance(error, commands.MissingRequiredArgument):
        return await ctx.send(embed=emb(f"❌ `{error.param.name}` is missing. Use: `{px(ctx)}help {ctx.command}`"))
    if isinstance(error, (commands.BadArgument, commands.BadUnionArgument)):
        return await ctx.send(embed=emb(f"❌ Invalid argument. See `{px(ctx)}help {ctx.command}`."))
    print(f"[error in {ctx.command}]", repr(error))
    await log_error(ctx, error)
    try:
        await ctx.send(embed=emb(f"⚠️ Error: `{str(error)[:200]}`"))
    except discord.HTTPException:
        pass


if __name__ == "__main__":
    print_banner()
    if not TOKEN:
        clog("Startup", "TOKEN is missing. Set TOKEN=... in the .env file.", _RED)
        sys.exit(1)
    clog("Startup", f"Lavalink: {LAVALINK_URI} (search: {LAVALINK_SEARCH}) • wavelink {getattr(wavelink, '__version__', '?')} • discord.py {discord.__version__}")
    try:
        bot.run(TOKEN)
    except KeyboardInterrupt:
        pass
    finally:
        clog("Shutdown", "Received stop signal, shutting down gracefully")
        clog("Bot", "Starting cleanup...", _ORANGE)
        clog("Bot", "Cleanup completed")
        clog("Shutdown", "Bot shut down successfully")
