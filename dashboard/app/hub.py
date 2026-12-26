"""Link between the dashboard and the bot.

The BOT connects OUT to the dashboard (wss://your-domain/bridge) and stays connected. The dashboard then sends
requests through that same connection. Because the bot dials out, it works when:
  * bot + dashboard run on the same machine,
  * they run on different hosts / different providers,
  * the bot host has no open port (Pterodactyl, home PC, NAT).
Only the dashboard needs to be reachable on your domain.
"""
import asyncio
import hmac
import json
import time

from . import config


class BridgeDown(Exception):
    """The bot is not connected right now"""


class BridgeError(Exception):
    """The bot answered with an error message (safe to show to the user)"""


CACHE_FILE = config.DATA_DIR / "bot_cache.json"


class Hub:
    def __init__(self, key):
        self.key = key or ""
        self.ws = None
        self.meta = self._load_cache()      # bot info; the last known copy is kept while the bot is offline
        self.stats = dict(self.meta.get("stats") or {})
        self.connected_at = None
        self.last_seen = 0.0
        self.pending = {}
        self._next = 1
        self._cache = {}                    # small TTL cache for guild lists

    # ---- state ---------------------------------------------------------- #
    @property
    def online(self):
        return self.ws is not None

    def _load_cache(self):
        try:
            return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_cache(self):
        try:
            config.DATA_DIR.mkdir(parents=True, exist_ok=True)
            CACHE_FILE.write_text(json.dumps({**self.meta, "stats": self.stats}), encoding="utf-8")
        except OSError:
            pass

    def owner_ids(self):
        ids = {int(x) for x in self.meta.get("owner_ids", []) if str(x).isdigit()}
        return ids or set(config.OWNER_IDS_FALLBACK)

    def auth_ok(self, header):
        token = header[7:].strip() if (header or "").lower().startswith("bearer ") else ""
        return bool(self.key) and hmac.compare_digest(token.encode(), self.key.encode())

    # ---- messages from the bot ------------------------------------------ #
    async def on_message(self, ws, raw):
        try:
            m = json.loads(raw)
        except ValueError:
            return
        self.last_seen = time.time()
        t = m.get("t")
        if t == "hello":
            self.meta = m.get("meta") or {}
            self.stats = dict(self.meta.get("stats") or {})
            self._save_cache()
        elif t == "stats":
            self.stats = m.get("stats") or self.stats
        elif t == "res":
            fut = self.pending.pop(m.get("id"), None)
            if fut and not fut.done():
                fut.set_result(m)

    def attach(self, ws):
        old = self.ws
        self.ws = ws
        self.connected_at = time.time()
        self.last_seen = self.connected_at
        self._cache.clear()
        return old

    def detach(self, ws):
        if self.ws is ws:
            self.ws = None
            self._save_cache()
            for fut in self.pending.values():
                if not fut.done():
                    fut.set_exception(BridgeDown("The bot disconnected."))
            self.pending.clear()

    # ---- requests to the bot -------------------------------------------- #
    async def call(self, op, timeout=20, **args):
        """Run `op` on the bot and return its data. BridgeDown if offline, BridgeError if the bot refuses."""
        ws = self.ws
        if ws is None:
            raise BridgeDown("The bot is offline or not linked yet.")
        rid = self._next
        self._next += 1
        fut = asyncio.get_running_loop().create_future()
        self.pending[rid] = fut
        try:
            await ws.send_str(json.dumps({"t": "req", "id": rid, "op": op, "args": args}))
            res = await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            raise BridgeError("The bot took too long to answer. Try again.")
        except (ConnectionError, RuntimeError):
            raise BridgeDown("The bot is offline or not linked yet.")
        finally:
            self.pending.pop(rid, None)
        if not res.get("ok"):
            raise BridgeError(str(res.get("error") or "Unknown error"))
        return res.get("data")

    async def cached(self, key, ttl, op, **args):
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        data = await self.call(op, **args)
        self._cache[key] = (time.time(), data)
        return data

    def info(self):
        """Small status dict for /health.json and the admin page"""
        return {"bot_online": self.online, "since": self.connected_at, "last_seen": self.last_seen,
                "name": self.meta.get("name"), "stats": self.stats}
