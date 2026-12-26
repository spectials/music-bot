"""Auralis <-> Dashboard link (bot side).

The bot connects OUT to the dashboard and keeps the connection open. The dashboard sends requests (guild settings, player
controls ...) through it. So the dashboard can live on any host/domain and the bot host needs no open port.

.env of the bot:
    DASHBOARD_LINK_URL=https://music.your-domain.com     (same machine: http://127.0.0.1:8080)
    DASHBOARD_LINK_KEY=<same value as LINK_KEY in dashboard/.env>
Leave DASHBOARD_LINK_URL empty to run the bot without a dashboard.

The bot re-checks the Manage Server permission of the user on EVERY request, so a leaked dashboard cannot do more than
the real Discord permissions allow.
"""
import asyncio
import json
import os
import re
import sys
import time

import aiohttp
import discord

PROTO = 3   # bump when the dashboard<->bot messages change; the dashboard warns on a mismatch

PLAYER_ACTIONS = {"pause", "resume", "skip", "previous", "stop", "shuffle", "loop", "autoplay", "volume", "seek", "forward",
                  "rewind", "replay", "speed", "filter", "remove", "skipto", "clear", "join", "leave"}


class Refuse(Exception):
    """A message that is safe to show to the dashboard user"""


def link_url(raw):
    """'music.example.com' / 'http://127.0.0.1:8080' / 'https://x.com/bridge' -> ws(s)://.../bridge"""
    raw = (raw or "").strip().rstrip("/")
    if not raw:
        return ""
    if not re.match(r"^[a-z]+://", raw, re.I):
        local = re.match(r"^(localhost|127\.|10\.|192\.168\.|\[?::1)", raw)
        raw = ("http://" if local else "https://") + raw
    raw = re.sub(r"^http", "ws", raw, flags=re.I)
    if not raw.endswith("/bridge"):
        raw += "/bridge"
    return raw


def to_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


class Link:
    def __init__(self, bot, G):
        self.bot, self.G = bot, G
        self.url = link_url(os.getenv("DASHBOARD_LINK_URL") or os.getenv("DASHBOARD_URL"))
        self.key = (os.getenv("DASHBOARD_LINK_KEY") or os.getenv("LINK_KEY") or "").strip()
        self.state = "disabled" if not self.url else "connecting"
        self.detail = ""
        self.task = None
        self._stop = False
        self._last_log = 0.0
        self.ops = {"guild_ids": self.op_guild_ids, "all_guilds": self.op_all_guilds, "overview": self.op_overview,
                    "music": self.op_music, "library": self.op_library, "state": self.op_state, "config": self.op_config,
                    "player": self.op_player, "play": self.op_play, "library_play": self.op_library_play,
                    "node_status": self.op_node_status, "admin_action": self.op_admin_action}

    # ---- helpers --------------------------------------------------------- #
    @property
    def DATA(self):
        return self.G["DATA"]

    def owners(self):
        return set(self.G.get("OWNER_IDS") or ())

    def log(self, text, every=0):
        """Print, but not more than once per `every` seconds (so reconnect loops do not spam the console)"""
        now = time.time()
        if every and now - self._last_log < every:
            return
        self._last_log = now
        print(f"[link] {text}")

    async def access(self, gid, uid):
        """(guild). Raises Refuse unless the user may manage this guild. The bot has the final say."""
        gid, uid = to_int(gid), to_int(uid)
        if not gid or not uid:
            raise Refuse("Bad request.")
        g = self.bot.get_guild(gid)
        if g is None:
            raise Refuse("The bot is not in this server.")
        if uid in self.owners() or g.owner_id == uid:
            return g
        m = g.get_member(uid)
        if m is None:
            try:
                m = await g.fetch_member(uid)
            except (discord.NotFound, discord.HTTPException):
                m = None
        if m is None or not (m.guild_permissions.manage_guild or m.guild_permissions.administrator):
            raise Refuse("You don't have the Manage Server permission on this server.")
        return g

    def music(self):
        cog = self.bot.get_cog("Music")
        if cog is None:
            raise Refuse("The music module is not ready yet.")
        return cog

    @staticmethod
    def gdict(g):
        return {"id": str(g.id), "name": g.name, "icon": g.icon.key if getattr(g, "icon", None) else None}

    @staticmethod
    def vcs(g):
        return [{"id": str(c.id), "name": c.name} for c in list(g.voice_channels) + list(getattr(g, "stage_channels", []))]

    # ---- info the dashboard shows without asking ----------------------- #
    def commands_list(self):
        G = self.G
        order = G.get("CAT_ORDER") or []
        cogs = sorted(self.bot.cogs.values(), key=lambda c: order.index(c.qualified_name) if c.qualified_name in order else 99)
        out = []
        for cog in cogs:
            for c in sorted(cog.get_commands(), key=lambda c: c.name):
                first = (c.help or "—").splitlines()[0].strip()
                head = first.split(":", 1)[0].strip()
                out.append({"cat": cog.qualified_name, "name": c.name, "desc": head if len(head) >= 4 else first,
                            "sig": f" {c.signature}".rstrip(), "aliases": list(c.aliases),
                            "slash": getattr(c, "app_command", None) is not None or bool(getattr(c, "hybrid", False))})
        return out

    def stats(self):
        gs = self.bot.guilds
        plays = sum(v.get("plays", 0) for v in self.DATA.get("gstats", {}).values())
        return {"servers": len(gs), "users": sum(g.member_count or 0 for g in gs), "plays": plays, "commands": len(self.bot.commands) + 1}

    def hello(self):
        G = self.G
        return {"t": "hello", "meta": {
            "proto": PROTO,
            "name": self.bot.user.name if self.bot.user else "Auralis", "id": str(self.bot.user.id) if self.bot.user else "",
            "prefix": G.get("PREFIX", "!"), "support_url": G.get("SUPPORT_URL") or "",
            "owner_ids": [str(x) for x in self.owners()], "commands": self.commands_list(),
            "moods": dict(G.get("MOODS") or {}), "radios": dict(G.get("RADIOS") or {}), "filters": list(G.get("FILTERS") or []),
            "stats": self.stats()}}

    # ---- operations ------------------------------------------------------ #
    async def op_guild_ids(self, a):
        return {"ids": [str(g.id) for g in self.bot.guilds]}

    async def op_all_guilds(self, a):
        if to_int(a.get("uid")) not in self.owners():
            raise Refuse("Only the bot owner can list every server.")
        return {"guilds": [self.gdict(g) for g in self.bot.guilds]}

    async def op_state(self, a):
        g = await self.access(a.get("gid"), a.get("uid"))
        return self.music().web_state(g)

    async def op_overview(self, a):
        g = await self.access(a.get("gid"), a.get("uid"))
        D, sid, G = self.DATA, str(g.id), self.G
        gs = D["gstats"].get(sid, {"plays": 0, "days": {}})
        days = gs.get("days", {})
        plays = D["plays"].get(sid, {})
        top = [{"url": u, "title": d["title"], "count": d["count"]}
               for u, d in sorted(plays.items(), key=lambda kv: kv[1]["count"], reverse=True)[:5] if str(u).startswith("http")]
        home = G["vc_home_id"](g)
        return {
            "guild": self.gdict(g),
            "settings": {"prefix": G["guild_prefix"](g), "dj_role": D["dj"].get(sid), "music_channel": D["musicch"].get(sid),
                         "request_channel": D["reqch"].get(sid), "default_volume": D["defvol"].get(sid, 100),
                         "announce": g.id not in D["noannounce"], "vc_home": home, "stay247": g.id in D["stay"]},
            "roles": [{"id": str(r.id), "name": r.name} for r in sorted(g.roles, key=lambda r: getattr(r, "position", 0), reverse=True)
                      if r.id != g.id and not getattr(r, "managed", False)],
            "text_channels": [{"id": str(c.id), "name": c.name} for c in g.text_channels],
            "voice_channels": self.vcs(g),
            "stats": {"plays": gs.get("plays", 0), "today": days.get(time.strftime("%Y-%m-%d"), 0), "best": max(list(days.values()) + [1])},
            "top_songs": top, "state": self.music().web_state(g)}

    async def op_music(self, a):
        g = await self.access(a.get("gid"), a.get("uid"))
        vc = g.voice_client
        return {"guild": self.gdict(g), "voice_channels": self.vcs(g), "current_vc": str(vc.channel.id) if vc else None}

    async def op_library(self, a):
        g = await self.access(a.get("gid"), a.get("uid"))
        uid, vc = str(to_int(a.get("uid"))), g.voice_client
        pls = self.DATA["playlists"].get(uid, {})
        return {"guild": self.gdict(g), "voice_channels": self.vcs(g), "current_vc": str(vc.channel.id) if vc else None,
                "liked": len(self.DATA["liked"].get(uid, [])), "playlists": [{"name": n, "count": len(v)} for n, v in pls.items()]}

    async def op_config(self, a):
        g = await self.access(a.get("gid"), a.get("uid"))
        G, D, gid = self.G, self.DATA, str(g.id)
        body = {k: v for k, v in a.items() if k not in ("gid", "uid")}
        fail = lambda m: {"ok": False, "message": m}
        if "prefix" in body:
            v = str(body["prefix"] or "").strip()
            if not 1 <= len(v) <= 5 or re.search(r"\s", v):
                return fail("The prefix must be 1-5 characters (no spaces).")
            if v == G["PREFIX"]:
                D["prefixes"].pop(gid, None)
            else:
                D["prefixes"][gid] = v
        if "dj_role" in body:
            v = body["dj_role"]
            if v in ("", None):
                D["dj"].pop(gid, None)
            else:
                role = g.get_role(to_int(v) or 0)
                if role is None or role.id == g.id:
                    return fail("Role not found.")
                D["dj"][gid] = role.id
        for key, store in (("music_channel", "musicch"), ("request_channel", "reqch")):
            if key in body:
                v = body[key]
                if v in ("", None):
                    D[store].pop(gid, None)
                else:
                    ch = g.get_channel(to_int(v) or 0)
                    if ch is None or ch not in g.text_channels:
                        return fail("Text channel not found.")
                    D[store][gid] = ch.id
        if "default_volume" in body:
            v = to_int(body["default_volume"])
            if v is None or not 1 <= v <= 150:
                return fail("Keep the volume between 1 and 150.")
            D["defvol"][gid] = v
        if "announce" in body:
            on = bool(body["announce"])
            if on and g.id in D["noannounce"]:
                D["noannounce"].remove(g.id)
            elif not on and g.id not in D["noannounce"]:
                D["noannounce"].append(g.id)
        if "vc_home" in body:
            v = body["vc_home"]
            if v in ("", None):
                G["vc_home_clear"](g)
            else:
                ch = g.get_channel(to_int(v) or 0)
                if ch is None or not isinstance(ch, (discord.VoiceChannel, discord.StageChannel)):
                    return fail("No such voice channel found in this server.")
                err = await G["vc_home_set"](g, ch)
                if err:
                    return fail(err)
        if "stay247" in body and G["vc_home_id"](g):
            pass  # a home VC is set: 24/7 is always ON with it
        elif "stay247" in body:
            if bool(body["stay247"]):
                vc = g.voice_client
                if not vc:
                    return fail("First bring the bot into a voice channel (/join), then turn 24/7 ON.")
                if g.id not in D["stay"]:
                    D["stay"].append(g.id)
                D["stay_vc"][gid] = vc.channel.id
            else:
                if g.id in D["stay"]:
                    D["stay"].remove(g.id)
                D["stay_vc"].pop(gid, None)
        G["save_data"]()
        return {"ok": True, "message": "Saved!"}

    async def op_player(self, a):
        g = await self.access(a.get("gid"), a.get("uid"))
        action = a.get("action")
        if action not in PLAYER_ACTIONS:
            return {"ok": False, "message": "Unknown action."}
        ok, msg = await self.music().web_control(g, action, a.get("value"), to_int(a.get("uid")))
        return {"ok": ok, "message": msg}

    async def op_play(self, a):
        g = await self.access(a.get("gid"), a.get("uid"))
        ok, msg = await self.music().web_play(g, to_int(a.get("uid")), str(a.get("query") or ""), a.get("vc") or None, bool(a.get("next")))
        return {"ok": ok, "message": msg}

    async def op_library_play(self, a):
        g = await self.access(a.get("gid"), a.get("uid"))
        kind = a.get("kind")
        if kind not in ("liked", "playlist"):
            return {"ok": False, "message": "Unknown list."}
        ok, msg = await self.music().web_library(g, to_int(a.get("uid")), kind, str(a.get("name") or ""), bool(a.get("shuffle")), a.get("vc") or None)
        return {"ok": ok, "message": msg}

    async def op_node_status(self, a):
        """Lavalink + bot health for the owner's /admin page"""
        if to_int(a.get("uid")) not in self.owners():
            raise Refuse("Only the bot owner can see this.")
        G, nodes = self.G, []
        try:
            import wavelink
            for ident, n in getattr(wavelink.Pool, "nodes", {}).items():
                st = getattr(n, "status", None)
                nodes.append({"id": str(ident), "status": getattr(st, "name", str(st)), "players": len(getattr(n, "players", {}) or {})})
        except Exception:
            pass
        music = self.bot.get_cog("Music")
        up = int(time.time() - G.get("START_TIME", time.time()))
        return {"nodes": nodes, "latency_ms": round(self.bot.latency * 1000), "voice": len(self.bot.voice_clients),
                "players": len(getattr(music, "players", {}) or {}), "uptime_s": up, "guilds": len(self.bot.guilds)}

    async def op_admin_action(self, a):
        """Owner-only maintenance buttons of the dashboard: lavalink_reconnect | restart_bot"""
        if to_int(a.get("uid")) not in self.owners():
            raise Refuse("Only the bot owner can do this.")
        G, act = self.G, a.get("action")
        if act == "lavalink_reconnect":
            try:
                import wavelink
            except ImportError:
                return {"ok": False, "message": "wavelink is not installed."}
            music = self.bot.get_cog("Music")
            busy = len(getattr(music, "players", {}) or {})
            if busy and not a.get("force"):
                return {"ok": False, "message": f"{busy} player(s) are active; reconnecting Lavalink will stop their music. Confirm to continue."}
            try:
                node = wavelink.Pool.get_node("main")
                await node.close(eject=True)
            except Exception:
                pass   # no node registered yet: just register a new one
            await G["lavalink_connect"]()
            ok = await G["wait_for_lavalink"](10)
            return {"ok": ok, "message": "Lavalink reconnected ✅" if ok else "Lavalink is still unreachable. Is it running? Check LAVALINK_URI / password."}
        if act == "restart_bot":
            asyncio.create_task(self._restart())
            return {"ok": True, "message": "Restarting the bot... it reconnects here in a few seconds."}
        return {"ok": False, "message": "Unknown action."}

    async def _restart(self):
        """Save the queues, close cleanly, then start the same command again. RESTART_MODE=exit just quits
        (use it when a panel / systemd / docker restarts the bot by itself)."""
        await asyncio.sleep(1.5)
        try:
            self.G["save_queues"]()
        except Exception as e:
            print("[link] save_queues failed:", repr(e))
        self.log("restart requested from the dashboard")
        try:
            await self.bot.close()
        except Exception:
            pass
        if (os.getenv("RESTART_MODE") or "exec").lower() == "exit":
            os._exit(0)
        os.execv(sys.executable, [sys.executable] + sys.argv)

    # ---- connection ------------------------------------------------------ #
    async def handle(self, ws, raw):
        try:
            m = json.loads(raw)
        except ValueError:
            return
        if m.get("t") != "req":
            return
        rid, op = m.get("id"), self.ops.get(m.get("op"))
        try:
            if op is None:
                raise Refuse("Unknown operation (update the bot or the dashboard so both are the same version).")
            res = {"t": "res", "id": rid, "ok": True, "data": await op(m.get("args") or {})}
        except Refuse as e:
            res = {"t": "res", "id": rid, "ok": False, "error": str(e)}
        except Exception as e:
            print(f"[link] error in {m.get('op')}:", repr(e))
            res = {"t": "res", "id": rid, "ok": False, "error": "Something went wrong inside the bot."}
        try:
            await ws.send_str(json.dumps(res))
        except Exception:
            pass

    async def _stats_loop(self, ws):
        while True:
            await asyncio.sleep(30)
            await ws.send_str(json.dumps({"t": "stats", "stats": self.stats()}))

    async def run(self):
        await self.bot.wait_until_ready()
        delay = 3
        self.log(f"dashboard link -> {self.url}")
        while not self._stop:
            ticker = None
            try:
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, sock_connect=15)) as s:
                    async with s.ws_connect(self.url, headers={"Authorization": f"Bearer {self.key}"}, heartbeat=20,
                                            max_msg_size=16 * 1024 * 1024) as ws:
                        await ws.send_str(json.dumps(self.hello()))
                        self.state, self.detail, delay = "connected", "", 3
                        self.log("connected to the dashboard ✅")
                        ticker = asyncio.create_task(self._stats_loop(ws))
                        async for msg in ws:
                            if msg.type == aiohttp.WSMsgType.TEXT:
                                asyncio.create_task(self.handle(ws, msg.data))
                            elif msg.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.ERROR):
                                break
                        self.state, self.detail = "connecting", "dashboard closed the connection"
                        self.log("dashboard closed the connection, reconnecting...")
            except aiohttp.WSServerHandshakeError as e:
                self.state = "error"
                if e.status == 401:
                    self.detail = "wrong DASHBOARD_LINK_KEY (must equal LINK_KEY in dashboard/.env)"
                elif e.status == 404:
                    self.detail = "address is reachable but it is not the dashboard (check DASHBOARD_LINK_URL / reverse proxy path /bridge)"
                else:
                    self.detail = f"dashboard answered HTTP {e.status}"
                self.log(self.detail, every=600)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.state = "connecting"
                self.detail = f"cannot reach {self.url}: {type(e).__name__}"
                self.log(self.detail + " (is the dashboard running? is the address right?) - retrying", every=600)
            finally:
                if ticker:
                    ticker.cancel()
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)

    def stop(self):
        self._stop = True
        if self.task:
            self.task.cancel()

    def status_line(self):
        return {"disabled": "disabled (DASHBOARD_LINK_URL is empty)", "connected": "connected ✅"}.get(
            self.state, f"{self.state} — {self.detail}" if self.detail else self.state)


def start(bot, G):
    """Called once from auralis.py. Returns the Link (or None when no DASHBOARD_LINK_URL is set)."""
    link = Link(bot, G)
    if not link.url:
        return link
    if not link.key:
        link.state, link.detail = "error", "DASHBOARD_LINK_KEY is empty"
        print("[link] DASHBOARD_LINK_KEY is empty in .env, so the dashboard link is OFF.")
        return link
    link.task = asyncio.create_task(link.run())
    return link
