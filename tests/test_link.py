"""Offline tests: run with  python -m unittest discover tests   (no Discord / aiohttp needed - they are stubbed)"""
import asyncio, json, sys, types, unittest, tempfile, os
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "dashboard")]
os.environ["DASHBOARD_ENV"] = str(Path(tempfile.mkdtemp()) / "none.env")

# ---- stubs for packages that are not installed in the test sandbox ----
if "aiohttp" not in sys.modules:
    try:
        import aiohttp  # noqa
    except ImportError:
        sys.modules["aiohttp"] = types.SimpleNamespace(ClientSession=object, ClientTimeout=lambda **k: None, WSMsgType=NS(TEXT=1, CLOSE=2, ERROR=3),
                                                       WSServerHandshakeError=type("WSServerHandshakeError", (Exception,), {}))
try:
    import discord  # noqa
except ImportError:
    d = types.ModuleType("discord")
    d.NotFound = type("NotFound", (Exception,), {}); d.HTTPException = type("HTTPException", (Exception,), {})
    d.VoiceChannel = type("VoiceChannel", (), {}); d.StageChannel = type("StageChannel", (), {})
    sys.modules["discord"] = d
import discord
import bridge
from app import hub as hubmod, ui, config


class FakeWS:
    def __init__(self): self.sent = []; self.peer = None
    async def send_str(self, s): self.sent.append(s)


def make_guild():
    vc = discord.VoiceChannel()
    vc.id, vc.name = 777, "Music"
    tc = NS(id=555, name="general")
    role = NS(id=900, name="DJ", position=3, managed=False)
    g = NS(id=111, name="Test Guild", icon=None, owner_id=42, roles=[NS(id=111, name="@everyone", position=0, managed=False), role],
           text_channels=[tc], voice_channels=[vc], stage_channels=[], voice_client=None, member_count=10)
    async def fetch_member(i): raise discord.NotFound()
    g.fetch_member = fetch_member
    g.get_role = lambda i: role if i == 900 else None
    g.get_channel = lambda i: {555: tc, 777: vc}.get(i)
    g.get_member = lambda i: NS(guild_permissions=NS(manage_guild=True, administrator=False)) if i == 7 else (
        NS(guild_permissions=NS(manage_guild=False, administrator=False)) if i == 8 else None)
    return g, vc


def make_link():
    g, vc = make_guild()
    DATA = {"dj": {}, "musicch": {}, "reqch": {}, "defvol": {}, "noannounce": [], "stay": [], "stay_vc": {}, "prefixes": {}, "vc_home": {},
            "gstats": {"111": {"plays": 5, "days": {"2000-01-01": 5}}}, "plays": {"111": {"https://x/y": {"title": "Song", "count": 3}}},
            "liked": {"7": [1, 2]}, "playlists": {"7": {"mix": [1]}}}
    calls = []
    music = NS(web_state=lambda g: {"connected": False, "playing": False, "paused": False, "queue": [], "queue_len": 0, "loop": "off",
                                    "volume": 100, "filter": "off", "autoplay": False, "speed": 1.0, "current": None},
               )
    async def web_control(g, a, v, u): calls.append(("control", a, v, u)); return True, "Paused"
    async def web_play(g, u, q, vc, nx): calls.append(("play", q, nx)); return True, "Added"
    async def web_library(g, u, k, n, sh, vc): calls.append(("lib", k, n, sh)); return True, "ok"
    music.web_control, music.web_play, music.web_library = web_control, web_play, web_library
    cmd = NS(name="play", help="Play a song: play <name>", signature="<q>", aliases=["p"], app_command=object(), hybrid=False)
    cog = NS(qualified_name="Music", get_commands=lambda: [cmd])
    bot = NS(guilds=[g], get_guild=lambda i: g if i == 111 else None, get_cog=lambda n: music if n == "Music" else None,
             cogs={"Music": cog}, commands=[cmd], user=NS(name="Auralis", id=123))
    saved = []
    async def vc_home_set(g, ch): return None
    G = {"DATA": DATA, "OWNER_IDS": {99}, "PREFIX": "!", "guild_prefix": lambda g: DATA["prefixes"].get(str(g.id), "!"),
         "vc_home_id": lambda g: DATA["vc_home"].get(str(g.id)), "vc_home_clear": lambda g: None, "vc_home_set": vc_home_set,
         "save_data": lambda: saved.append(1), "MOODS": {"chill": "lofi"}, "FILTERS": {"bassboost": 1}, "CAT_ORDER": ["Music"], "SUPPORT_URL": ""}
    os.environ["DASHBOARD_LINK_URL"] = "http://127.0.0.1:8080"
    return bridge.Link(bot, G), g, DATA, calls, saved


def run(c): return asyncio.run(c)


class LinkUrl(unittest.TestCase):
    def test_urls(self):
        f = bridge.link_url
        self.assertEqual(f("https://music.example.com/"), "wss://music.example.com/bridge")
        self.assertEqual(f("music.example.com"), "wss://music.example.com/bridge")
        self.assertEqual(f("http://127.0.0.1:8080"), "ws://127.0.0.1:8080/bridge")
        self.assertEqual(f("127.0.0.1:8080"), "ws://127.0.0.1:8080/bridge")
        self.assertEqual(f("wss://a.b/bridge"), "wss://a.b/bridge")
        self.assertEqual(f(""), "")


class Ops(unittest.TestCase):
    def test_permissions(self):
        L, *_ = make_link()
        async def t():
            await L.access(111, 7)            # has Manage Server
            await L.access(111, 42)           # guild owner
            await L.access(111, 99)           # bot owner
            for uid in (8, 5):                # no permission / not a member
                with self.assertRaises(bridge.Refuse): await L.access(111, uid)
            with self.assertRaises(bridge.Refuse): await L.access(222, 7)   # bot not in guild
            with self.assertRaises(bridge.Refuse): await L.access("x", 7)
        run(t())

    def test_overview_and_config(self):
        L, g, DATA, calls, saved = make_link()
        async def t():
            ov = await L.op_overview({"gid": "111", "uid": "7"})
            self.assertEqual(ov["settings"]["prefix"], "!"); self.assertEqual(ov["top_songs"][0]["count"], 3)
            self.assertEqual([r["name"] for r in ov["roles"]], ["DJ"]); self.assertEqual(ov["voice_channels"][0]["id"], "777")
            json.dumps(ov)
            # only the sent keys are changed
            r = await L.op_config({"gid": "111", "uid": "7", "prefix": "?"})
            self.assertTrue(r["ok"]); self.assertEqual(DATA["prefixes"]["111"], "?"); self.assertEqual(DATA["defvol"], {})
            self.assertFalse((await L.op_config({"gid": "111", "uid": "7", "prefix": "toolong"}))["ok"])
            self.assertFalse((await L.op_config({"gid": "111", "uid": "7", "default_volume": "999"}))["ok"])
            self.assertTrue((await L.op_config({"gid": "111", "uid": "7", "dj_role": "900", "music_channel": "555", "default_volume": "80", "announce": False}))["ok"])
            self.assertEqual((DATA["dj"]["111"], DATA["musicch"]["111"], DATA["defvol"]["111"], DATA["noannounce"]), (900, 555, 80, [111]))
            self.assertTrue((await L.op_config({"gid": "111", "uid": "7", "dj_role": ""}))["ok"]); self.assertNotIn("111", DATA["dj"])
            with self.assertRaises(bridge.Refuse): await L.op_config({"gid": "111", "uid": "8", "prefix": "x"})
            self.assertTrue(saved)
        run(t())

    def test_player_play_library(self):
        L, g, DATA, calls, saved = make_link()
        async def t():
            self.assertTrue((await L.op_player({"gid": "111", "uid": "7", "action": "pause"}))["ok"])
            self.assertFalse((await L.op_player({"gid": "111", "uid": "7", "action": "hack"}))["ok"])
            await L.op_play({"gid": "111", "uid": "7", "query": "song", "next": True})
            await L.op_library_play({"gid": "111", "uid": "7", "kind": "liked", "shuffle": True})
            lib = await L.op_library({"gid": "111", "uid": "7"})
            self.assertEqual((lib["liked"], lib["playlists"]), (2, [{"name": "mix", "count": 1}]))
            with self.assertRaises(bridge.Refuse): await L.op_all_guilds({"uid": "7"})
            self.assertEqual(len((await L.op_all_guilds({"uid": "99"}))["guilds"]), 1)
        run(t())
        self.assertEqual([c[0] for c in calls], ["control", "play", "lib"])

    def test_hello(self):
        L, *_ = make_link()
        h = L.hello()["meta"]; json.dumps(h)
        self.assertEqual(h["commands"][0]["slash"], True); self.assertEqual(h["commands"][0]["desc"], "Play a song"); self.assertEqual(h["owner_ids"], ["99"])


class HubRoundTrip(unittest.TestCase):
    """dashboard Hub <-> bot Link talking through the real JSON protocol"""
    def test_roundtrip(self):
        L, *_ = make_link()
        hub = hubmod.Hub("secretsecretsecret1")
        self.assertTrue(hub.auth_ok("Bearer secretsecretsecret1")); self.assertFalse(hub.auth_ok("Bearer nope")); self.assertFalse(hub.auth_ok(""))
        async def t():
            with self.assertRaises(hubmod.BridgeDown): await hub.call("guild_ids")
            bot_ws, dash_ws = FakeWS(), FakeWS()
            hub.attach(dash_ws)
            await hub.on_message(dash_ws, json.dumps(L.hello()))
            self.assertEqual(hub.meta["name"], "Auralis"); self.assertEqual(hub.owner_ids(), {99})
            async def bot_side():     # the bot answers whatever the dashboard sent
                while not dash_ws.sent: await asyncio.sleep(0.01)
                await L.handle(bot_ws, dash_ws.sent.pop(0))
                await hub.on_message(dash_ws, bot_ws.sent.pop(0))
            for op, args, check in (("guild_ids", {}, lambda d: d == {"ids": ["111"]}),
                                    ("overview", {"gid": "111", "uid": "7"}, lambda d: d["guild"]["name"] == "Test Guild")):
                task = asyncio.create_task(bot_side())
                self.assertTrue(check(await hub.call(op, **args))); await task
            task = asyncio.create_task(bot_side())          # refused request -> BridgeError with the bot's message
            with self.assertRaises(hubmod.BridgeError) as cm: await hub.call("overview", gid="111", uid="8")
            self.assertIn("Manage Server", str(cm.exception)); await task
            task = asyncio.create_task(bot_side())
            with self.assertRaises(hubmod.BridgeError): await hub.call("nope")
            await task
            hub.detach(dash_ws); self.assertFalse(hub.online)
        run(t())


class Phase3(unittest.TestCase):
    def test_node_status_and_proto(self):
        L, g, DATA, *_ = make_link()
        L.bot.latency, L.bot.voice_clients = 0.05, []
        async def t():
            with self.assertRaises(bridge.Refuse): await L.op_node_status({"uid": "7"})   # not the bot owner
            return await L.op_node_status({"uid": "99"})
        d = run(t()); json.dumps(d)
        self.assertEqual((d["latency_ms"], d["guilds"]), (50, 1))
        self.assertEqual(L.hello()["meta"]["proto"], bridge.PROTO)

    def test_admin_page(self):
        site = {"name": "A", "support": "", "invite": "#", "prefix": "!"}
        node = {"nodes": [{"id": "main", "status": "CONNECTED", "players": 2}], "uptime_s": 90061, "latency_ms": 40, "voice": 1, "players": 1, "guilds": 3}
        audit = [{"t": 1, "uid": "7", "user": "<b>x</b>", "gid": "111", "what": "config: prefix=?", "ok": True}]
        h = ui.admin_body({"bot_online": True, "stats": {}}, [("k", "v")], [], node, audit)
        self.assertIn("CONNECTED", h); self.assertIn("1d 1h 1m", h); self.assertNotIn("<b>x</b>", h); self.assertIn("&lt;b&gt;x", h)
        self.assertIn("Restart bot", ui.admin_body({"bot_online": True, "stats": {}}, [], [], None, []))
        self.assertNotIn("Restart bot", ui.admin_body({"bot_online": False, "stats": {}}, [], [], None, []))
        self.assertIn("NO NODE", ui.admin_body({"bot_online": True, "stats": {}}, [], [], {**node, "nodes": []}, []))


class AdminActions(unittest.TestCase):
    def test_actions(self):
        L, g, DATA, *_ = make_link()
        called = []
        async def lc(): called.append("connect")
        async def wf(t): return True
        L.G["lavalink_connect"], L.G["wait_for_lavalink"] = lc, wf
        async def fake_restart(): called.append("restart")
        L._restart = fake_restart
        wl = types.ModuleType("wavelink")
        class Node:
            async def close(self, eject=False): called.append(("close", eject))
        wl.Pool = NS(get_node=lambda n: Node(), nodes={})
        sys.modules["wavelink"] = wl
        L.bot.get_cog = lambda n: NS(players={1: 1}) if n == "Music" else None
        async def t():
            with self.assertRaises(bridge.Refuse): await L.op_admin_action({"uid": "7", "action": "restart_bot"})   # not the owner
            r = await L.op_admin_action({"uid": "99", "action": "lavalink_reconnect"})                              # busy: needs confirm
            self.assertFalse(r["ok"]); self.assertIn("Confirm", r["message"]); self.assertEqual(called, [])
            r = await L.op_admin_action({"uid": "99", "action": "lavalink_reconnect", "force": True})
            self.assertTrue(r["ok"]); self.assertEqual(called, [("close", True), "connect"])
            r = await L.op_admin_action({"uid": "99", "action": "restart_bot"}); self.assertTrue(r["ok"])
            await asyncio.sleep(0.05); self.assertIn("restart", called)
            self.assertFalse((await L.op_admin_action({"uid": "99", "action": "rm -rf"}))["ok"])
        run(t())
        sys.modules.pop("wavelink", None)


class Pages(unittest.TestCase):
    def test_render(self):
        L, g, DATA, *_ = make_link()
        site = {"name": "Auralis", "support": "https://discord.gg/x", "invite": ui.invite_url("123"), "prefix": "!"}
        meta = L.hello()["meta"]
        sess = {"user": {"id": "7", "username": "u", "avatar": None}, "csrf": "tok", "is_owner": True}
        async def t():
            ov = await L.op_overview({"gid": "111", "uid": "7"})
            mu = await L.op_music({"gid": "111", "uid": "7"}); li = await L.op_library({"gid": "111", "uid": "7"})
            return ov, mu, li
        ov, mu, li = run(t())
        pages = [ui.site_page(site, None, "Home", ui.home_body(site, meta["stats"]), "home"),
                 ui.site_page(site, sess, "Cmds", ui.commands_body(site, meta["commands"], "!"), "commands"),
                 ui.site_page(site, None, "ToS", ui.legal_body("tos", site)[1]), ui.site_page(site, None, "P", ui.legal_body("privacy", {**site, "support": ""})[1]),
                 ui.dash_shell(site, sess, "My Servers", ui.servers_body(site, [{"id": "111", "name": "Test Guild", "icon": None, "in_bot": True},
                                                                                  {"id": "2", "name": "Other<script>", "icon": "ab", "in_bot": False}], False), "servers"),
                 ui.dash_shell(site, sess, "G", ui.tab_general(ov), "general", gid="111"),
                 ui.dash_shell(site, sess, "G", ui.tab_music(mu, meta)[0], "music", gid="111"),
                 ui.dash_shell(site, sess, "G", ui.tab_library(li), "library", gid="111"),
                 ui.dash_shell(site, sess, "L", ui.admin_body({"bot_online": False, "stats": {}}, [("k", "v")], ["fix"]), "admin")]
        for p in pages:
            self.assertTrue(p.startswith("<!doctype html>")); self.assertNotIn("%%", p)
        self.assertNotIn("<script>", pages[4].split("<body>")[1].split("<script>")[0] + "")   # escaped guild name
        self.assertNotIn("Other<script>", pages[4])
        self.assertIn('meta name="csrf" content="tok"', pages[5]); self.assertIn("Home voice channel", pages[5])


class Cfg(unittest.TestCase):
    def test_config(self):
        self.assertEqual(config.norm_url("music.example.com/"), "https://music.example.com")
        self.assertTrue(any(l == "error" for l, _ in config.problems()))     # empty env -> errors listed


if __name__ == "__main__":
    unittest.main()
