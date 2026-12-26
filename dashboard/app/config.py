"""Dashboard settings. Everything comes from dashboard/.env (see .env.example).

Needs no extra packages: .env is read by a tiny built-in parser.
"""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # the dashboard/ folder
ENV_FILE = Path(os.environ.get("DASHBOARD_ENV") or ROOT / ".env")
DATA_DIR = ROOT / "data"
STATIC_DIR = ROOT / "static"
ICON_DIR = STATIC_DIR / "icons"


def load_env(path=ENV_FILE):
    """KEY=VALUE lines (comments with #, optional quotes). Real environment variables win."""
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except OSError:
        return
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key, val = key.strip(), val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        elif " #" in val:
            val = val.split(" #", 1)[0].strip()
        os.environ.setdefault(key, val)


load_env()


def _first(*names, default=""):
    for n in names:
        v = os.environ.get(n)
        if v is not None and v.strip():
            return v.strip()
    return default


def norm_url(v):
    """'music.example.com/' -> 'https://music.example.com' (people forget the https://)"""
    v = (v or "").strip().rstrip("/")
    if v and not re.match(r"https?://", v, re.I):
        v = "https://" + v
    return v


def _digits(v):
    return re.sub(r"\D", "", v or "")


# ---- required -------------------------------------------------------------
PUBLIC_URL = norm_url(_first("PUBLIC_URL", "DOMAIN", "DASHBOARD_URL"))   # your domain, e.g. https://music.example.com
CLIENT_ID = _digits(_first("DISCORD_CLIENT_ID", "CLIENT_ID"))            # Developer Portal > General Information > Application ID
CLIENT_SECRET = _first("DISCORD_CLIENT_SECRET", "CLIENT_SECRET")         # Developer Portal > OAuth2 > Client Secret
LINK_KEY = _first("LINK_KEY", "DASHBOARD_LINK_KEY", "BRIDGE_KEY")        # shared password between bot and dashboard

# ---- optional -------------------------------------------------------------
HOST = _first("HOST", "WEB_HOST", default="0.0.0.0")
PORT = int(_digits(_first("PORT", "SERVER_PORT", "DASHBOARD_PORT", "WEB_PORT")) or 8080)
SUPPORT_URL = _first("SUPPORT_URL")
BOT_NAME = _first("BOT_NAME", default="Auralis")
_cf = re.search(r"eyJ[A-Za-z0-9_=+/\-]{20,}", _first("CLOUDFLARE_TUNNEL_TOKEN", "CF_TUNNEL_TOKEN"))
CF_TOKEN = _cf.group(0) if _cf else ""                                    # pasting the whole 'cloudflared ... eyJ...' command also works
OWNER_IDS_FALLBACK = {int(x) for x in re.findall(r"\d+", _first("OWNER_IDS"))}   # normally the bot tells the dashboard who the owners are
_tp = _first("TRUST_PROXY").lower()
# Behind Cloudflare / nginx / Caddy the real visitor IP is in a header. Trusted by default when a domain or tunnel is used.
TRUST_PROXY = (_tp in ("1", "true", "yes", "on")) if _tp else bool(CF_TOKEN or PUBLIC_URL.startswith("https://"))
SESSION_DAYS = int(_digits(_first("SESSION_DAYS")) or 7)

HTTPS = PUBLIC_URL.startswith("https://")


def redirect_uri(base=None):
    return (base or PUBLIC_URL) + "/callback"


def bridge_ws_url():
    """What the bot's DASHBOARD_LINK_URL should point to (for the hints we print)"""
    return (PUBLIC_URL or f"http://127.0.0.1:{PORT}")


def problems():
    """[(level, text)] - plain-language list of what is missing. level: 'error' | 'warn'"""
    out = []
    if not LINK_KEY:
        out.append(("error", "LINK_KEY is missing. Run `python configure.py` (it makes one), or set any long random text. "
                             "The bot's .env must have the SAME value as DASHBOARD_LINK_KEY."))
    elif len(LINK_KEY) < 16:
        out.append(("warn", "LINK_KEY is short. Use 24+ random characters (`python configure.py` makes a good one)."))
    if not CLIENT_ID:
        out.append(("error", "DISCORD_CLIENT_ID is missing (Discord Developer Portal > General Information > Application ID)."))
    if not CLIENT_SECRET:
        out.append(("error", "DISCORD_CLIENT_SECRET is missing (Developer Portal > OAuth2 > Reset Secret). Login will not work without it."))
    if not PUBLIC_URL:
        out.append(("warn", "PUBLIC_URL is empty. Put your domain there (https://music.example.com). Without it, login only works "
                            "when you open the site with the same address you added in Discord's Redirects."))
    elif not HTTPS:
        out.append(("warn", "PUBLIC_URL is not https. It works, but cookies are less safe and Discord login can fail behind a proxy."))
    return out
