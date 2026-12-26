"""Website + dashboard (aiohttp). All bot data comes through hub.call(...)."""
import json
import re
import secrets
import time
from urllib.parse import urlencode

import aiohttp
from aiohttp import web

from . import config, ui
from .hub import BridgeDown, BridgeError, Hub

DISCORD_API = "https://discord.com/api/v10"
SESSION_COOKIE, STATE_COOKIE = "gv_session", "gv_state"
SESSION_TTL = config.SESSION_DAYS * 86400
SESSIONS = {}   # token -> {"user","guilds","csrf","exp","is_owner"}
RATE = {}       # (bucket, ip) -> [window_start, count]
SESSION_FILE = config.DATA_DIR / "sessions.json"

hub = Hub(config.LINK_KEY)
AUDIT_FILE = config.DATA_DIR / "audit.jsonl"
PROTO = 3   # must match bridge.PROTO in the bot


def audit(uid, name, gid, what, ok):
    """Who changed what from the dashboard (kept in data/audit.jsonl, rotated at ~1 MB)"""
    try:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        if AUDIT_FILE.exists() and AUDIT_FILE.stat().st_size > 1_000_000:
            AUDIT_FILE.replace(AUDIT_FILE.with_suffix(".old"))
        with open(AUDIT_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": int(time.time()), "uid": uid, "user": name, "gid": gid, "what": what[:200], "ok": bool(ok)}) + "\n")
    except OSError:
        pass


def audit_tail(n=30):
    try:
        lines = AUDIT_FILE.read_text(encoding="utf-8").splitlines()[-n:]
        return [json.loads(l) for l in reversed(lines)]
    except Exception:
        return []


# --------------------------------------------------------------------------- #
#  Sessions (kept on disk, so a dashboard restart does not log everybody out)
# --------------------------------------------------------------------------- #
def load_sessions():
    try:
        data = json.loads(SESSION_FILE.read_text(encoding="utf-8"))
        now = time.time()
        SESSIONS.update({k: v for k, v in data.items() if v.get("exp", 0) > now})
    except Exception:
        pass


def save_sessions():
    try:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = SESSION_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(SESSIONS), encoding="utf-8")
        try:
            tmp.chmod(0o600)
        except OSError:
            pass
        tmp.replace(SESSION_FILE)
    except OSError:
        pass


def get_session(request):
    s = SESSIONS.get(request.cookies.get(SESSION_COOKIE, ""))
    if not s or s["exp"] < time.time():
        return None
    s["is_owner"] = int(s["user"]["id"]) in hub.owner_ids()
    return s


def new_session(user, guilds):
    now = time.time()
    for k in [k for k, v in SESSIONS.items() if v["exp"] < now]:
        SESSIONS.pop(k, None)
    if len(SESSIONS) > 5000:
        SESSIONS.clear()
    token = secrets.token_urlsafe(32)
    SESSIONS[token] = {"user": user, "guilds": guilds, "csrf": secrets.token_urlsafe(24), "exp": now + SESSION_TTL}
    save_sessions()
    return token


# --------------------------------------------------------------------------- #
#  Helpers
# --------------------------------------------------------------------------- #
def client_id():
    return config.CLIENT_ID or str(hub.meta.get("id") or "")


def is_https(request):
    return (config.HTTPS or request.scheme == "https"
            or (config.TRUST_PROXY and request.headers.get("X-Forwarded-Proto", "").lower() == "https"))


def base_url(request):
    return config.PUBLIC_URL or f"{'https' if is_https(request) else request.scheme}://{request.host}"


def client_ip(request):
    if config.TRUST_PROXY:
        for h in ("CF-Connecting-IP", "X-Real-IP"):
            v = request.headers.get(h)
            if v:
                return v.strip()
        fwd = request.headers.get("X-Forwarded-For", "")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.remote or "?"


def rate_ok(bucket, request, limit, per=60):
    key = (bucket, client_ip(request))
    now = time.time()
    w = RATE.get(key)
    if not w or now - w[0] > per:
        RATE[key] = [now, 1]
        if len(RATE) > 5000:
            RATE.clear()
        return True
    w[1] += 1
    return w[1] <= limit


def site():
    return {"name": hub.meta.get("name") or config.BOT_NAME,
            "support": hub.meta.get("support_url") or config.SUPPORT_URL,
            "invite": ui.invite_url(client_id()),
            "prefix": hub.meta.get("prefix") or "!"}


def html_resp(text, status=200):
    return web.Response(text=text, status=status, content_type="text/html", charset="utf-8")


def page(title, msg, btn=None, status=200):
    return html_resp(ui.simple_page(title, msg, site(), btn), status)


def jerr(msg, status=400):
    return web.json_response({"ok": False, "message": msg}, status=status)


def has_manage(g):
    perms = int(g.get("permissions") or 0)
    return bool(g.get("owner")) or bool(perms & 0x20) or bool(perms & 0x8)


async def bot_call(op, **args):
    """(data, error_message)"""
    try:
        return await hub.call(op, **args), None
    except BridgeDown as e:
        return None, str(e)
    except BridgeError as e:
        return None, str(e)


async def manageable(session):
    """Servers the user can manage, with an in_bot flag"""
    out = [dict(g) for g in session["guilds"] if has_manage(g)]
    present = set()
    if hub.online:
        data, _ = await _cached_ids()
        present = set(data or [])
    for g in out:
        g["in_bot"] = g["id"] in present
    if session.get("is_owner") and hub.online:
        allg, _ = await _cached_all()
        have = {g["id"] for g in out}
        for g in allg or []:
            if g["id"] not in have:
                out.append({**g, "owner": False, "permissions": "0", "in_bot": True})
    out.sort(key=lambda g: (not g["in_bot"], (g["name"] or "").lower()))
    return out


async def _cached_ids():
    try:
        d = await hub.cached("ids", 15, "guild_ids")
        return d["ids"], None
    except (BridgeDown, BridgeError) as e:
        return None, str(e)


async def _cached_all():
    try:
        d = await hub.cached("all", 15, "all_guilds")
        return d["guilds"], None
    except (BridgeDown, BridgeError) as e:
        return None, str(e)


def guild_allowed(session, gid):
    """Quick check on the dashboard side. The bot checks again with the user id (the bot has the final say)."""
    if not re.fullmatch(r"\d{5,25}", str(gid)):
        return "bad guild id"
    if session.get("is_owner"):
        return None
    for x in session["guilds"]:
        if x["id"] == str(gid) and has_manage(x):
            return None
    return "You don't have the Manage Server permission on this server."


# --------------------------------------------------------------------------- #
#  Middleware
# --------------------------------------------------------------------------- #
@web.middleware
async def mw(request, handler):
    try:
        resp = await handler(request)
    except web.HTTPException:
        raise
    except Exception as e:  # a single bug must never take the whole site down
        print("[web] error:", request.path, repr(e))
        resp = page("Something went wrong", "Something went wrong. Please try again in a bit.", status=500)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    if is_https(request):
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return resp


# --------------------------------------------------------------------------- #
#  Public website
# --------------------------------------------------------------------------- #
def stats():
    st = hub.stats or {}
    return {"servers": st.get("servers", 0), "users": st.get("users", 0), "plays": st.get("plays", 0), "commands": st.get("commands", 0)}


async def w_home(request):
    s = site()
    return html_resp(ui.site_page(s, get_session(request), f"{s['name']} — Discord music bot", ui.home_body(s, stats()), "home",
                                  "Discord music bot powered by Lavalink, with filters, playlists, DJ roles and a web dashboard."))


async def w_commands(request):
    s = site()
    return html_resp(ui.site_page(s, get_session(request), f"Commands — {s['name']}",
                                  ui.commands_body(s, hub.meta.get("commands") or [], s["prefix"]), "commands", "Every command, searchable."))


def make_legal(kind):
    async def handler(request):
        s = site()
        title, body = ui.legal_body(kind, s)
        return html_resp(ui.site_page(s, get_session(request), f"{title} — {s['name']}", body))
    return handler


async def w_icons(request):
    name = request.match_info["name"]
    if not re.fullmatch(r"[\w\-]+\.png", name):
        raise web.HTTPNotFound()
    path = config.ICON_DIR / name
    if not path.is_file():
        raise web.HTTPNotFound()
    resp = web.FileResponse(path)
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


async def api_stats(request):
    return web.json_response({"ok": True, **stats(), "name": site()["name"]})


async def w_health(request):
    return web.Response(text="ok")


async def w_health_json(request):
    return web.json_response({"ok": True, "bot_online": hub.online})


# --------------------------------------------------------------------------- #
#  Discord OAuth2 login
# --------------------------------------------------------------------------- #
async def w_login(request):
    if not rate_ok("login", request, 20):
        return page("Slow down", "Too many requests. Please try again in a bit.", status=429)
    if not config.CLIENT_SECRET or not client_id():
        return page("Dashboard login is not set up",
                    "Owner: set DISCORD_CLIENT_ID and DISCORD_CLIENT_SECRET in dashboard/.env, then add "
                    f"{base_url(request)}/callback as a Redirect URL in the Discord Developer Portal (OAuth2).")
    state = secrets.token_urlsafe(16)
    url = "https://discord.com/oauth2/authorize?" + urlencode({
        "client_id": client_id(), "response_type": "code", "scope": "identify guilds",
        "redirect_uri": base_url(request) + "/callback", "state": state, "prompt": "none"})
    resp = web.Response(status=302, headers={"Location": url})
    resp.set_cookie(STATE_COOKIE, state, max_age=600, httponly=True, samesite="Lax", secure=is_https(request))
    return resp


async def w_callback(request):
    if not rate_ok("login", request, 20):
        return page("Slow down", "Too many requests.", status=429)
    code, state = request.query.get("code"), request.query.get("state")
    if not code or not state or state != request.cookies.get(STATE_COOKIE):
        return page("Login failed", "Your login session expired. Please try again.", ("Try again", "/login"), 400)
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as s:
            async with s.post(f"{DISCORD_API}/oauth2/token", data={
                    "client_id": client_id(), "client_secret": config.CLIENT_SECRET, "grant_type": "authorization_code",
                    "code": code, "redirect_uri": base_url(request) + "/callback"}) as r:
                tok = await r.json()
                if r.status != 200 or "access_token" not in tok:
                    raise ValueError(tok.get("error_description") or tok.get("error") or f"HTTP {r.status}")
            h = {"Authorization": f"Bearer {tok['access_token']}"}
            async with s.get(f"{DISCORD_API}/users/@me", headers=h) as r:
                if r.status != 200:
                    raise ValueError("user fetch failed")
                user = await r.json()
            async with s.get(f"{DISCORD_API}/users/@me/guilds", headers=h) as r:
                guilds = await r.json() if r.status == 200 else []
    except Exception as e:
        print("[web] login error:", repr(e))
        return page("Login failed", f"Discord login failed: {e}", ("Try again", "/login"), 400)
    token = new_session(
        {"id": str(user["id"]), "username": user.get("username", "user"), "global_name": user.get("global_name"), "avatar": user.get("avatar")},
        [{k: g.get(k) for k in ("id", "name", "icon", "owner", "permissions")} for g in guilds if isinstance(g, dict)])
    resp = web.Response(status=302, headers={"Location": "/dashboard"})
    resp.set_cookie(SESSION_COOKIE, token, max_age=SESSION_TTL, httponly=True, samesite="Lax", secure=is_https(request))
    resp.del_cookie(STATE_COOKIE)
    return resp


async def w_logout(request):
    SESSIONS.pop(request.cookies.get(SESSION_COOKIE, ""), None)
    save_sessions()
    resp = web.Response(status=302, headers={"Location": "/"})
    resp.del_cookie(SESSION_COOKIE)
    return resp


# --------------------------------------------------------------------------- #
#  Dashboard pages
# --------------------------------------------------------------------------- #
def _login_redirect():
    return web.Response(status=302, headers={"Location": "/login"})


async def w_dashboard(request):
    s = get_session(request)
    if not s:
        return _login_redirect()
    inner = ui.servers_body(site(), await manageable(s), hub.online)
    return html_resp(ui.dash_shell(site(), s, "My Servers", inner, "servers"))


async def w_guild(request):
    s = get_session(request)
    if not s:
        return _login_redirect()
    gid = request.match_info["gid"]
    err = guild_allowed(s, gid)
    if err:
        return page("No access", err, ("My Servers", "/dashboard"), 403)
    uid = s["user"]["id"]
    tab = request.query.get("tab", "general")
    op = {"music": "music", "library": "library"}.get(tab, "overview")
    data, err = await bot_call(op, gid=gid, uid=uid)
    if err:
        inner = ui.offline_notice(site()) if not hub.online else f'<div class="cfg"><h3>Cannot open this server</h3><p>{ui.esc(err)}</p></div>'
        return html_resp(ui.dash_shell(site(), s, "Server", inner, tab if tab in ("music", "library") else "general", gid=gid), 200 if not hub.online else 403)
    js = ""
    if tab == "music":
        inner, js = ui.tab_music(data, hub.meta)
    elif tab == "library":
        inner = ui.tab_library(data)
    else:
        tab, inner = "general", ui.tab_general(data)
    return html_resp(ui.dash_shell(site(), s, data["guild"]["name"], inner, tab, gid=gid, js=js))


async def w_admin(request):
    s = get_session(request)
    if not s:
        return _login_redirect()
    if not s.get("is_owner"):
        return page("No access", "This page is only for the bot owner.", ("My Servers", "/dashboard"), 403)
    cfgs = [("PUBLIC_URL", ui.esc(config.PUBLIC_URL or "(not set)")), ("Redirect URL to add in Discord", ui.esc(base_url(request) + "/callback")),
            ("Bot link URL (for the bot's .env)", ui.esc((config.PUBLIC_URL or f"http://127.0.0.1:{config.PORT}"))),
            ("Client ID", "set" if client_id() else "<b>missing</b>"), ("Client secret", "set" if config.CLIENT_SECRET else "<b>missing</b>"),
            ("Link key", "set" if config.LINK_KEY else "<b>missing</b>"), ("Cloudflare tunnel", "on" if config.CF_TOKEN else "off"),
            ("Trust proxy headers", "yes" if config.TRUST_PROXY else "no")]
    hints = [t for _, t in config.problems()]
    if not hub.online:
        hints.append("The bot is not connected. In the bot's .env set DASHBOARD_LINK_URL to the link URL above and "
                     "DASHBOARD_LINK_KEY to the same value as LINK_KEY here, then restart the bot.")
    elif hub.meta.get("proto") != PROTO:
        hints.append(f"Bot and dashboard are different versions (bot protocol {hub.meta.get('proto', 1)}, dashboard {PROTO}). "
                     "Update both folders from the same download, then restart both.")
    node = None
    if hub.online:
        node, nerr = await bot_call("node_status", uid=s["user"]["id"])
        if nerr:
            hints.append(f"Could not read bot status: {nerr}")
    return html_resp(ui.dash_shell(site(), s, "Link status", ui.admin_body(hub.info(), cfgs, hints, node, audit_tail()), "admin"))


# --------------------------------------------------------------------------- #
#  JSON API (login + CSRF + permission check on every call)
# --------------------------------------------------------------------------- #
async def api_guard(request, need_body=True):
    """(session, gid, body, error_response)"""
    s = get_session(request)
    if not s:
        return None, None, None, jerr("Please log in.", 401)
    if request.method != "GET" and request.headers.get("X-CSRF") != s["csrf"]:
        return None, None, None, jerr("Bad CSRF token. Please refresh the page.", 403)
    if not rate_ok("api", request, 240):
        return None, None, None, jerr("Too many requests.", 429)
    gid = request.match_info["gid"]
    err = guild_allowed(s, gid)
    if err:
        return None, None, None, jerr(err, 403)
    body = {}
    if need_body:
        try:
            body = await request.json()
        except Exception:
            return None, None, None, jerr("Invalid JSON.")
        if not isinstance(body, dict):
            return None, None, None, jerr("Invalid body.")
    return s, gid, body, None


async def _forward(request, op, limit_bucket=None, limit=40, pick=()):
    s, gid, body, bad = await api_guard(request)
    if bad:
        return bad
    if limit_bucket and not rate_ok(limit_bucket, request, limit):
        return jerr("Too many requests. Please slow down.", 429)
    args = {k: body[k] for k in pick if k in body}   # only what the browser really sent
    data, err = await bot_call(op, gid=gid, uid=s["user"]["id"], **args)
    if err:
        return jerr(err, 503 if not hub.online else 400)
    if op != "state":
        detail = ", ".join(f"{k}={str(v)[:40]}" for k, v in args.items() if v not in (None, ""))
        audit(s["user"]["id"], s["user"].get("username", "?"), gid, f"{op}: {detail}", data.get("ok"))
    return web.json_response({"ok": bool(data.get("ok")), "message": data.get("message", "")})


async def api_config(request):
    return await _forward(request, "config", pick=("prefix", "dj_role", "music_channel", "request_channel", "default_volume", "announce", "vc_home", "stay247"))


async def api_player(request):
    return await _forward(request, "player", pick=("action", "value"))


async def api_play(request):
    return await _forward(request, "play", "play", 40, pick=("query", "vc", "next"))


async def api_library(request):
    return await _forward(request, "library_play", "play", 40, pick=("kind", "name", "shuffle", "vc"))


async def api_admin_action(request):
    """Owner-only: Lavalink reconnect / bot restart"""
    s = get_session(request)
    if not s:
        return jerr("Please log in.", 401)
    if request.headers.get("X-CSRF") != s["csrf"]:
        return jerr("Bad CSRF token. Please refresh the page.", 403)
    if not s.get("is_owner"):
        return jerr("Only the bot owner can do this.", 403)
    if not rate_ok("admin", request, 10):
        return jerr("Too many requests.", 429)
    try:
        body = await request.json()
    except Exception:
        return jerr("Invalid JSON.")
    act = str((body or {}).get("action") or "")
    if act not in ("lavalink_reconnect", "restart_bot"):
        return jerr("Unknown action.")
    data, err = await bot_call("admin_action", uid=s["user"]["id"], action=act, force=bool(body.get("force")))
    if err:
        return jerr(err, 503 if not hub.online else 400)
    audit(s["user"]["id"], s["user"].get("username", "?"), "-", f"admin: {act}", data.get("ok"))
    return web.json_response({"ok": bool(data.get("ok")), "message": data.get("message", ""), "confirm": "Confirm" in data.get("message", "")})


async def api_state(request):
    s, gid, _, bad = await api_guard(request, need_body=False)
    if bad:
        return bad
    data, err = await bot_call("state", gid=gid, uid=s["user"]["id"])
    if err:
        return jerr(err, 503 if not hub.online else 400)
    return web.json_response({"ok": True, "state": data})


# --------------------------------------------------------------------------- #
#  Bot link (websocket)
# --------------------------------------------------------------------------- #
async def w_bridge(request):
    if not rate_ok("bridge", request, 30):
        raise web.HTTPTooManyRequests()
    if not hub.auth_ok(request.headers.get("Authorization", "")):
        print(f"[link] rejected a connection from {client_ip(request)}: wrong or missing key")
        raise web.HTTPUnauthorized(text="bad key")
    ws = web.WebSocketResponse(heartbeat=20, max_msg_size=16 * 1024 * 1024)
    await ws.prepare(request)
    old = hub.attach(ws)
    if old is not None and not old.closed:
        await old.close(code=4000, message=b"replaced by a new connection")
    print(f"[link] bot connected from {client_ip(request)}")
    try:
        async for msg in ws:
            if msg.type == aiohttp.WSMsgType.TEXT:
                await hub.on_message(ws, msg.data)
            elif msg.type in (aiohttp.WSMsgType.ERROR, aiohttp.WSMsgType.CLOSE):
                break
    finally:
        hub.detach(ws)
        print("[link] bot disconnected")
    return ws


def make_app():
    app = web.Application(middlewares=[mw])
    r = app.router
    for path, h in (("/", w_home), ("/commands", w_commands), ("/tos", make_legal("tos")), ("/privacy", make_legal("privacy")),
                    ("/login", w_login), ("/callback", w_callback), ("/logout", w_logout),
                    ("/dashboard", w_dashboard), ("/dashboard/{gid}", w_guild), ("/admin", w_admin),
                    ("/api/stats", api_stats), ("/api/guild/{gid}/state", api_state),
                    ("/icons/{name}", w_icons), ("/health", w_health), ("/health.json", w_health_json), ("/bridge", w_bridge)):
        r.add_get(path, h)
    r.add_post("/api/guild/{gid}/config", api_config)
    r.add_post("/api/guild/{gid}/player", api_player)
    r.add_post("/api/guild/{gid}/play", api_play)
    r.add_post("/api/guild/{gid}/library", api_library)
    r.add_post("/api/admin/action", api_admin_action)
    return app
