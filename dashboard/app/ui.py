"""Pure HTML builders for the website + dashboard (no aiohttp, no Discord objects: only plain dicts from the bot)."""
import html
import json
import time

from .assets import BASE, CSS, JS_DASH, JS_SITE, SVG

esc = html.escape
TAGLINE = "The free Discord music bot with filters, playlists, Lavalink-powered audio and a web dashboard."
# permissions asked in the invite link: connect, speak, send, embed, attach, history, external emojis, reactions
INVITE_PERMS = (1 << 20) | (1 << 21) | (1 << 11) | (1 << 14) | (1 << 15) | (1 << 16) | (1 << 18) | (1 << 6)


def invite_url(client_id):
    if not client_id:
        return "#"
    return (f"https://discord.com/oauth2/authorize?client_id={client_id}&permissions={INVITE_PERMS}"
            "&scope=bot%20applications.commands")


def render(title, body, site, desc="", head="", js="", csrf=None):
    head_meta = f'<meta name="csrf" content="{esc(csrf)}">' if csrf else ""
    out = (BASE.replace("%%TITLE%%", esc(title)).replace("%%DESC%%", esc(desc or f"{site['name']} — music bot for Discord"))
           .replace("%%CSS%%", CSS).replace("%%HEAD%%", head_meta + head).replace("%%BODY%%", body))
    if js:
        out = out.replace("</body>", f"<script>{js}</script></body>")
    return out


def simple_page(title, msg, site, btn=None):
    link = f'<p><a class="btn btn-primary" href="{esc(btn[1])}">{esc(btn[0])}</a></p>' if btn else ""
    return render(title, f'<div class="box"><h1>{esc(title)}</h1><p>{esc(msg)}</p>{link}</div>', site)


def offline_notice(site):
    return ('<div class="cfg" style="border-color:#ed4245"><h3>Bot is offline</h3><p>The bot is not connected to the dashboard '
            'right now. Start the bot and wait a few seconds, then refresh. (Owner: check <code>DASHBOARD_LINK_URL</code> and '
            '<code>DASHBOARD_LINK_KEY</code> in the bot\'s .env.)</p></div>')


def footer(site):
    name = esc(site["name"])
    sup = f'<a href="{esc(site["support"])}">Support Server</a>' if site["support"] else ""
    return (f'<footer><div class="container"><div class="fgrid"><div><a class="logo" href="/"><img src="/icons/cat_music.png" alt="">{name}</a>'
            f'<p style="color:var(--dim);max-width:340px">{TAGLINE}</p></div>'
            f'<div><h4>{name}</h4><a href="/commands">Commands</a><a href="{esc(site["invite"])}">Invite</a>{sup}</div>'
            f'<div><h4>Legal</h4><a href="/tos">Terms of Use</a><a href="/privacy">Privacy Policy</a></div></div>'
            f'<div class="copy">© {time.strftime("%Y")} {name}. Not affiliated with Discord.</div></div></footer>')


def avatar_url(u):
    return f"https://cdn.discordapp.com/avatars/{u['id']}/{u['avatar']}.png?size=64" if u.get("avatar") else "/icons/avatar.png"


def nav(site, session, active=""):
    name = esc(site["name"])

    def a(href, label, key):
        return f'<a href="{href}" class="{"on" if active == key else ""}">{label}</a>'

    links = a("/", "Home", "home") + f'<a href="{esc(site["invite"])}">Invite</a>' + a("/commands", "Commands", "commands")
    if site["support"]:
        links += f'<a href="{esc(site["support"])}">Support</a>'
    if session:
        u = session["user"]
        right = (f'<a class="btn btn-ghost btn-sm" href="/dashboard">Dashboard</a>'
                 f'<a class="user" href="/logout" title="Logout"><img src="{esc(avatar_url(u))}" alt="">{esc(u.get("global_name") or u["username"])}</a>')
    else:
        right = '<a class="btn btn-primary btn-sm" href="/login">Login</a>'
    return (f'<nav class="nav"><div class="container"><a class="logo" href="/"><img src="/icons/cat_music.png" alt="">{name}</a>'
            f'<div class="links">{links}</div>{right}</div></nav>')


def site_page(site, session, title, body, active="", desc=""):
    return render(title, nav(site, session, active) + body + footer(site), site, desc, js=JS_SITE)


def _ic(n):
    return f'<img src="/icons/{n}.png" alt="" onerror="this.style.visibility=\'hidden\'">'


def home_body(site, st):
    """HTML body of the home page. site = name/invite/support, st = servers/users/plays/commands"""
    inv = esc(site["invite"])
    name = esc(site["name"])
    ic = _ic
    stats = "".join(f'<div class="stat"><b data-count="{v}" data-suffix="{suf}">0</b><span>{lab}</span></div>'
                    for v, suf, lab in ((st["servers"], "", "Servers"), (st["users"], "", "Users"),
                                        (st["plays"], "", "Songs played"), (st["commands"], "+", "Commands")))
    pill = "<b>FREE</b> Login with Discord &middot; add the bot &middot; open your dashboard"
    h1 = "Music that makes your server <em>come alive.</em>"
    sub = "Lavalink-powered audio, filters, playlists, DJ roles and a full web dashboard. Everything your community needs in one easy music bot."
    cta = f'<a class="btn btn-primary" href="{inv}">Add to Server</a><a class="btn btn-ghost" href="/dashboard">Open Dashboard</a>'
    last = ""
    extra = ""
    body = f"""
<header class="hero"><div class="container">
  <div class="pill">{pill}</div>
  <h1>{h1}</h1>
  <p class="sub">{sub}</p>
  <div class="cta">{cta}</div>
  <div class="stats">{stats}</div>
</div></header>

<section><div class="container">
  <h2 class="h2">Everything you need. Nothing you don't.</h2>
  <p class="lead">Simple commands, powerful controls. Play with a prefix or with slash commands, or straight from the dashboard.</p>

  <div class="feature"><div><span class="tag">Music</span><h3>Crystal-clear playback</h3>
    <p>Type a song name or paste a track or playlist link. {name} finds it, queues it and keeps the music going.</p>
    <ul><li>Live progress bar and control buttons</li><li>Loop, shuffle, seek, speed and volume</li><li>Autoplay, vote-skip and 24/7 mode</li></ul></div>
    <div class="mock"><div class="dc"><small>🎶 Now Playing</small>
      <h4 style="color:#00a8fc;max-width:80%">The Weeknd - Blinding Lights</h4><div>by <b>The Weeknd</b></div>
      <div class="bar"><i></i></div><small>▶ 1:12 &nbsp;/&nbsp; 4:22</small>
      <div class="cbtns"><span>{ic("previous")}</span><span>{ic("pause")}</span><span>{ic("skip")}</span><span>{ic("stop")}</span><span>{ic("loop")}</span></div>
      <div class="cbtns"><span>{ic("shuffle")}</span><span>{ic("volume")}</span><span>{ic("like")}</span><span>{ic("queue")}</span></div></div></div></div>

  <div class="feature rev"><div><span class="tag">Filters</span><h3>Make it sound your way</h3>
    <p>Switch effects on the fly without losing your place in the song.</p>
    <ul><li>Bassboost, nightcore, vaporwave, 8D</li><li>Karaoke, treble, vibrato, tremolo</li><li>Adjust speed from 0.5x to 2x</li></ul></div>
    <div class="mock"><div class="chips"><span class="chip on">bassboost</span><span class="chip">nightcore</span><span class="chip">vaporwave</span>
      <span class="chip">8d</span><span class="chip">karaoke</span><span class="chip">treble</span><span class="chip">vibrato</span><span class="chip">tremolo</span></div>
      <div style="margin-top:18px" class="dc"><small>🎚️ Filter</small><h4>bassboost</h4><small>Applied from 1:12, no restart needed</small></div></div></div>

  <div class="feature"><div><span class="tag">Playlists</span><h3>Your music, saved</h3>
    <p>Like songs while they play, build playlists from the queue and load them anywhere in one click.</p>
    <ul><li>Liked songs and personal playlists</li><li>Playlist links and saved playlists</li><li>Profile card with your stats</li></ul></div>
    <div class="mock"><div class="row">{ic("like")} Blinding Lights <small>4:22</small></div><div class="row">{ic("like")} Levitating <small>3:23</small></div>
      <div class="row">{ic("playlist")} <b>Road Trip</b> &nbsp;•&nbsp; 24 songs <small>load</small></div><div class="row">{ic("playlist")} <b>Gym Mix</b> &nbsp;•&nbsp; 31 songs <small>load</small></div></div></div>

  <div class="feature rev"><div><span class="tag">Control</span><h3>Total control, from your browser</h3>
    <p>Set the prefix, DJ role, music channel, request channel and default volume in the web dashboard, and watch the live queue.</p>
    <ul><li>DJ role &amp; music-channel lock</li><li>Song request channel</li><li>Live player with play, pause, skip and queue editing</li></ul></div>
    <div class="mock"><div class="row"><b>Prefix</b><small>!</small></div><div class="row"><b>DJ role</b><small>@DJ</small></div>
      <div class="row"><b>Music channel</b><small>#music</small></div><div class="row"><b>Request channel</b><small>#song-requests</small></div>
      <div class="row"><b>Default volume</b><small>80%</small></div></div></div>
  {extra}
</div></section>
{last}"""
    return body


def legal_body(kind, site):
    n = esc(site["name"])
    contact = (f'Contact us on our <a href="{esc(site["support"])}" style="color:var(--teal)">support server</a>.' if site["support"]
               else "Contact the bot owner through the bot's Discord profile.")
    if kind == "tos":
        t, secs = "Terms of Use", [
            ("Using the bot", f"By adding or using {n} you agree to these terms and to Discord's Terms of Service and Community Guidelines. Do not use the bot to break the law, harass others or abuse the service."),
            ("Music", "The bot plays audio streamed from third-party sources. You are responsible for the content you request. Do not use the bot in ways that violate the rights of others."),
            ("Availability", "The bot is provided as-is. Features may change, and downtime or data loss can happen. We may remove the bot from servers that abuse it."),
            ("Contact", contact)]
    else:
        t, secs = "Privacy Policy", [
            ("What we store", "Server IDs and the settings you choose (prefix, DJ role, channels, volume, theme), user IDs with their liked songs, playlists, request counts and badges, and basic play statistics. Message contents are not stored; the bot only reads commands and messages in a configured request channel."),
            ("Dashboard login", "Logging in with Discord shares your username, avatar and the list of servers you are in. This is kept only in memory for your session and is not sold or shared."),
            ("Third parties", "Song requests are sent to our Lavalink music server, which looks the song up with its configured music providers, to find audio."),
            ("Your data", "You can ask for your data to be deleted at any time. Removing the bot from a server stops further collection for that server."),
            ("Contact", contact)]
    note = '<p style="color:var(--dim);font-size:14px">This is a general template. The bot owner should review and adapt it before relying on it.</p>'
    inner = "".join(f"<h2>{esc(h)}</h2><p>{p}</p>" for h, p in secs)
    return t, f'<div class="legal"><h1>{esc(t)}</h1><p style="color:var(--dim)">Last updated: {time.strftime("%d %B %Y")}</p>{inner}{note}</div>'


def commands_body(site, cmds, prefix):
    cats, items = [], []
    for c in cmds:
        if c["cat"] == "Owner":
            continue
        if c["cat"] not in cats:
            cats.append(c["cat"])
        slash = ' <span class="badge b-ok">/slash</span>' if c.get("slash") else ""
        hay = f'{c["name"]} {c["desc"]} {" ".join(c.get("aliases") or [])}'.lower()
        items.append(f'<div class="cmd" data-cat="{esc(c["cat"])}" data-s="{esc(hay)}">'
                     f'<img src="/icons/{esc(c["name"])}.png" alt="" onerror="this.style.visibility=\'hidden\'">'
                     f'<div><b>{esc(c["name"])}{slash}</b><code>{esc(prefix)} {esc(c["name"])}{esc(c.get("sig") or "")}</code>'
                     f'<p>{esc(c["desc"])}</p></div></div>')
    chips = '<button class="on" data-cat="all">All</button>' + "".join(f'<button data-cat="{esc(c)}">{esc(c)}</button>' for c in cats)
    note = "" if items else '<p class="lead">The command list appears after the bot connects to the dashboard once.</p>'
    return f"""<section><div class="container"><h2 class="h2">Commands</h2>
<p class="lead">{len(items)} commands. Use them with the prefix <code>{esc(prefix)}</code> or as slash commands.</p>{note}
<input id="cmdq" class="search" placeholder="Search commands..." autocomplete="off"><div class="cats">{chips}</div>
<div class="cmdgrid">{"".join(items)}</div></div></section>"""


# --------------------------------------------------------------------------- #
#  Dashboard
# --------------------------------------------------------------------------- #
def guild_icon(g, size=64):
    if g.get("icon"):
        return f"https://cdn.discordapp.com/icons/{g['id']}/{g['icon']}.png?size={size}"
    return None


def dash_shell(site, session, title, inner, active="", gid=None, js=""):
    name = esc(site["name"])
    u = session["user"]

    def a(href, label, key, svg, crown=False):
        c = f'<span class="crown">{SVG["crown"]}</span>' if crown else ""
        return f'<a href="{href}" class="{"on" if active == key else ""}">{SVG[svg]}{label}{c}</a>'

    side = (f'<a class="logo" href="/"><img src="/icons/cat_music.png" alt="">{name}</a><h6>HOME</h6>'
            + a("/dashboard", "My Servers", "servers", "home"))
    if gid:
        side += ("<h6>SERVER</h6>" + a(f"/dashboard/{gid}?tab=general", "General", "general", "cog")
                 + a(f"/dashboard/{gid}?tab=music", "Player", "music", "music")
                 + a(f"/dashboard/{gid}?tab=library", "My Library", "library", "lib"))
    if session.get("is_owner"):
        side += "<h6>OWNER</h6>" + a("/admin", "Link status", "admin", "shield")
    top = (f'<div class="dtop"><h2>{esc(title)}</h2><a class="btn btn-ghost btn-sm" href="/">Website</a>'
           f'<a class="user" href="/logout" title="Logout"><img src="{esc(avatar_url(u))}" alt="">{esc(u.get("global_name") or u["username"])}</a></div>')
    body = f'<div class="dash"><aside class="side">{side}</aside><main class="dmain">{top}{inner}</main></div>'
    return render(f"{title} — {site['name']}", body, site, csrf=session["csrf"], js=JS_DASH + js)


def servers_body(site, guilds, bot_online):
    cards = []
    for g in guilds:
        ic = guild_icon(g)
        img = f'<img src="{esc(ic)}" alt="">' if ic else f'<div class="ph">{esc((g["name"] or "?")[:1].upper())}</div>'
        if g["in_bot"]:
            act = f'<a class="btn btn-primary btn-sm" href="/dashboard/{esc(g["id"])}">Manage</a>'
        else:
            act = f'<a class="btn btn-ghost btn-sm" href="{esc(site["invite"])}&amp;guild_id={esc(g["id"])}&amp;disable_guild_select=true">Invite bot</a>'
        cards.append(f'<div class="sv{"" if g["in_bot"] else " off"}">{img}<b>{esc(g["name"])}</b>{act}</div>')
    warn = "" if bot_online else offline_notice(site)
    return (warn + '<h2 class="dh">My Servers</h2><p style="color:var(--dim)">Servers where you have the <b>Manage Server</b> permission.</p>'
            + (f'<div class="sg">{"".join(cards)}</div>' if cards else
               '<div class="cfg"><h3>No servers found</h3><p>You need the Manage Server permission on a server.</p></div>'))


def gauge(frac, color="#ffffff"):
    frac = max(0.0, min(1.0, float(frac)))
    L = 204.2
    return (f'<svg class="gauge" viewBox="0 0 150 90"><path d="M10 80A65 65 0 0 1 140 80" fill="none" stroke="#1e2433" stroke-width="22"/>'
            f'<path d="M10 80A65 65 0 0 1 140 80" fill="none" stroke="{color}" stroke-width="22" stroke-dasharray="{frac * L:.1f} {L}"/></svg>')


def _sel(a, b):
    return " selected" if a not in (None, "") and str(a) == str(b) else ""


def role_options(roles, current):
    return '<option value="">— None —</option>' + "".join(
        f'<option value="{esc(str(r["id"]))}"{_sel(current, r["id"])}>@{esc(r["name"])}</option>' for r in roles)


def channel_options(chs, current, empty="— Any channel —"):
    return f'<option value="">{esc(empty)}</option>' + "".join(
        f'<option value="{esc(str(c["id"]))}"{_sel(current, c["id"])}>#{esc(c["name"])}</option>' for c in chs)


def vc_options(chs, current=None):
    return '<option value="">— Auto (my voice channel) —</option>' + "".join(
        f'<option value="{esc(str(c["id"]))}"{_sel(current, c["id"])}>🔊 {esc(c["name"])}</option>' for c in chs)


def guild_head(g):
    gi = guild_icon(g)
    badge = f'<img src="{esc(gi)}" alt="">' if gi else f'<div class="ph">{esc(g["name"][:1].upper())}</div>'
    return f'<div class="gh">{badge}{esc(g["name"])}</div>'


def tab_general(ov):
    g, s, st, gs = ov["guild"], ov["settings"], ov["state"], ov["stats"]
    gid = g["id"]
    rows = "".join(f'<tr><td>{i}</td><td><a href="{esc(d["url"])}" target="_blank" rel="noopener">{esc(d["title"])}</a></td><td>{d["count"]}</td></tr>'
                   for i, d in enumerate(ov["top_songs"], 1)) or '<tr><td colspan="3" style="color:var(--dim)">No song has been played yet.</td></tr>'
    best = max(gs.get("best", 1), 1)
    cards = (f'<div class="sc"><div><h3>Plays</h3><b>{gs["plays"]:,} total</b><span>{gs["today"]} today</span></div>{gauge(gs["today"] / best)}</div>'
             f'<div class="sc"><div><h3>Queue</h3><b>{st["queue_len"]} songs</b><span>{"Playing now" if st["playing"] else ("Paused" if st["paused"] else "Idle")}</span></div>'
             f'{gauge(min(st["queue_len"], 25) / 25, "#2dd4bf")}</div>')

    def card(title, desc, field, keys):
        return (f'<div class="cfg"><h3>{title}</h3><p>{desc}</p><div class="fl">{field}'
                f'<button class="btn btn-primary btn-sm" onclick="save({gid},{json.dumps(keys)},this)">Save</button></div></div>')

    vol = int(s["default_volume"])
    cfg = (card("Prefix", "Change the bot's prefix for your server (max 5 characters).",
                f'<input type="text" id="f_prefix" maxlength="5" value="{esc(s["prefix"])}">', ["prefix"])
           + card("DJ role", "Only members with this role (or Manage Server) can skip, stop, change volume and filters.",
                  f'<select id="f_dj_role">{role_options(ov["roles"], s["dj_role"])}</select>', ["dj_role"])
           + card("Music channel", "Lock music commands to a single text channel.",
                  f'<select id="f_music_channel">{channel_options(ov["text_channels"], s["music_channel"])}</select>', ["music_channel"])
           + card("Request channel", "Anything typed in this channel is played as a song request.",
                  f'<select id="f_request_channel">{channel_options(ov["text_channels"], s["request_channel"], "— Disabled —")}</select>', ["request_channel"])
           + card("Default volume", "Volume used when a new player starts (1-150).",
                  f'<input type="range" min="1" max="150" id="f_default_volume" value="{vol}" oninput="this.nextElementSibling.textContent=this.value+\'%\'"><b>{vol}%</b>', ["default_volume"])
           + card("Now Playing message", "Send the Now Playing card with control buttons for every song.",
                  f'<label class="switch"><input type="checkbox" id="f_announce"{" checked" if s["announce"] else ""}><i></i></label>', ["announce"])
           + card("Home voice channel", "The bot always stays in this voice channel of your server (same as the vcset command). It pauses when nobody is listening and resumes when someone joins.",
                  f'<select id="f_vc_home">{vc_options(ov["voice_channels"], s["vc_home"])}</select>', ["vc_home"])
           + card("24/7 mode", "Stay in the voice channel even when nobody is listening. The bot must be in a voice channel first.",
                  f'<label class="switch"><input type="checkbox" id="f_stay247"{" checked" if s["stay247"] else ""}><i></i></label>', ["stay247"]))
    return (guild_head(g) + '<h2 class="dh">Statistics</h2><div class="cards">' + cards + '</div>'
            + '<div class="cfg"><h3>Top songs</h3><p>Most played in this server.</p><table><tr><th>#</th><th>Song</th><th>Plays</th></tr>' + rows + '</table></div>'
            + '<h2 class="dh">Configurations</h2>' + cfg)


def tab_music(d, meta):
    g = d["guild"]
    gid = g["id"]
    mixes = "".join(f'<button class="chip" data-q="{esc(q)}" onclick="playq({gid},this.dataset.q)">{esc(n.title())}</button>' for n, q in (meta.get("moods") or {}).items())
    radios = "".join(f'<button class="chip" data-q="{esc(q)}" onclick="playq({gid},this.dataset.q)">{esc(n.title())}</button>' for n, q in (meta.get("radios") or {}).items())
    filt = '<option value="off">Off</option>' + "".join(f'<option value="{esc(k)}">{esc(k)}</option>' for k in (meta.get("filters") or []))
    b = lambda label, act, extra="": f'<button class="btn btn-ghost btn-sm" {extra} onclick="ctl({gid},\'{act}\')">{label}</button>'
    ctl1 = (b("⏮ Previous", "previous") + f'<button class="btn btn-ghost btn-sm" onclick="ctl({gid},\'rewind\',10)">⏪ 10s</button>'
            + b("⏸ Pause", "pause") + b("▶ Resume", "resume")
            + f'<button class="btn btn-ghost btn-sm" onclick="ctl({gid},\'forward\',10)">10s ⏩</button>' + b("⏭ Skip", "skip") + b("⏹ Stop", "stop"))
    ctl2 = (b("🔀 Shuffle", "shuffle") + b("🔁 Loop", "loop", 'id="b_loop"') + b("♾ Autoplay", "autoplay", 'id="b_auto"')
            + b("↺ Replay", "replay") + b("🚪 Leave VC", "leave"))
    html_ = (f'<h2 class="dh">Play music</h2><div class="cfg"><div class="searchbar">'
             f'<input type="text" id="q_in" maxlength="300" placeholder="Song name, link or playlist…" onkeydown="if(event.key===\'Enter\')playBox({gid},false)">'
             f'<select id="q_vc">{vc_options(d["voice_channels"], d["current_vc"])}</select>'
             f'<button class="btn btn-primary" onclick="playBox({gid},false)">▶ Play</button>'
             f'<button class="btn btn-ghost" onclick="playBox({gid},true)">⏭ Play next</button></div>'
             f'<div class="mixes"><h6>MOOD MIXES</h6>{mixes}' + (f'<h6>RADIO</h6>{radios}' if radios else "") + '</div></div>'
             f'<h2 class="dh">Live player</h2><div class="np" id="np"><div><h3>Loading…</h3></div></div>'
             f'<div class="ctrls">{ctl1}</div><div class="ctrls">{ctl2}</div><br>'
             f'<div class="cfg"><div class="sl"><h3>Volume</h3><input type="range" id="vol" min="0" max="200" value="100" '
             f'oninput="document.getElementById(\'vlab\').textContent=this.value+\'%\'" onchange="ctl({gid},\'volume\',this.value)"><b id="vlab">100%</b></div>'
             f'<div class="sl"><h3>Speed</h3><input type="range" id="spd" min="0.5" max="2" step="0.05" value="1" '
             f'oninput="document.getElementById(\'slab\').textContent=this.value+\'x\'" onchange="ctl({gid},\'speed\',this.value)"><b id="slab">1x</b></div>'
             f'<div class="sl"><h3>Filter</h3><select id="f_filter" onchange="ctl({gid},\'filter\',this.value)">{filt}</select></div></div>'
             f'<h2 class="dh">Queue</h2><div class="ctrls" style="margin:0 0 12px"><button class="btn btn-red btn-sm" onclick="ctl({gid},\'clear\')">🗑 Clear queue</button></div>'
             f'<div class="q" id="queue"><div class="row">Loading…</div></div>')
    return html_, f"poll({gid});setInterval(function(){{poll({gid})}},3000);"


def tab_library(d):
    g = d["guild"]
    gid = g["id"]
    rows = "".join(
        f'<div class="pl"><b>{esc(p["name"])}</b><small>{p["count"]} songs</small>'
        f'<button class="btn btn-primary btn-sm" data-n="{esc(p["name"])}" onclick="lib({gid},\'playlist\',this.dataset.n,false)">▶ Play</button>'
        f'<button class="btn btn-ghost btn-sm" data-n="{esc(p["name"])}" onclick="lib({gid},\'playlist\',this.dataset.n,true)">🔀 Shuffle</button></div>'
        for p in d["playlists"]) or '<p style="color:var(--dim)">No playlists. Build a queue on Discord and type <code>playlist save &lt;name&gt;</code>.</p>'
    return (f'<h2 class="dh">My Library</h2><div class="cfg"><h3>Play in voice channel</h3><p>Which voice channel the bot should join (auto = your current VC).</p>'
            f'<select id="q_vc">{vc_options(d["voice_channels"], d["current_vc"])}</select></div>'
            f'<div class="cfg"><h3>Liked songs</h3><p>{d["liked"]} songs</p><div class="fl">'
            f'<button class="btn btn-primary btn-sm" onclick="lib({gid},\'liked\',\'\',false)">▶ Play</button>'
            f'<button class="btn btn-ghost btn-sm" onclick="lib({gid},\'liked\',\'\',true)">🔀 Shuffle</button></div></div>'
            f'<div class="cfg"><h3>Playlists</h3><p>Your saved playlists.</p>{rows}</div>')


def _dur(sec):
    sec = int(sec)
    d, r = divmod(sec, 86400)
    h, r = divmod(r, 3600)
    return (f"{d}d " if d else "") + f"{h}h {r // 60}m"


def admin_body(info, cfgs, hints, node=None, audit=None):
    """Owner-only status page"""
    def row(k, v):
        return f'<tr><td>{esc(k)}</td><td>{v}</td></tr>'
    st = info.get("stats") or {}
    t = lambda x: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(x)) if x else "—"
    badge = '<span class="badge b-ok">ONLINE</span>' if info["bot_online"] else '<span class="badge b-no">OFFLINE</span>'
    rows = (row("Bot link", badge) + row("Bot name", esc(info.get("name") or "—"))
            + row("Connected since", t(info.get("since"))) + row("Last message from bot", t(info.get("last_seen")))
            + row("Servers / users / plays", f'{st.get("servers", "—")} / {st.get("users", "—")} / {st.get("plays", "—")}'))
    checks = "".join(row(k, v) for k, v in cfgs)
    tips = "".join(f"<li>{esc(h)}</li>" for h in hints) or "<li>Everything looks fine.</li>"
    out = '<h2 class="dh">Link status</h2><div class="cfg"><table>' + rows + '</table></div>'
    if node:
        nrows = "".join(row(f"Lavalink {n['id']}", f'<span class="badge {"b-ok" if n["status"] == "CONNECTED" else "b-no"}">{esc(n["status"])}</span> &nbsp;{n["players"]} players')
                        for n in node["nodes"]) or row("Lavalink", '<span class="badge b-no">NO NODE</span> start Lavalink, then run !doctor')
        out += ('<h2 class="dh">Bot health</h2><div class="cfg"><table>' + nrows
                + row("Uptime", _dur(node["uptime_s"])) + row("Discord latency", f'{node["latency_ms"]} ms')
                + row("Voice connections / active players", f'{node["voice"]} / {node["players"]}') + '</table></div>')
    if info["bot_online"]:
        out += ('<h2 class="dh">Maintenance</h2><div class="cfg"><p>Owner-only tools.</p><div class="fl">'
                '<button class="btn btn-ghost btn-sm" onclick="adminAct(\'lavalink_reconnect\')">🎛 Reconnect Lavalink</button>'
                '<button class="btn btn-red btn-sm" onclick="if(confirm(\'Restart the bot now? Music stops for a few seconds.\'))adminAct(\'restart_bot\')">⟳ Restart bot</button>'
                '</div></div><script>async function adminAct(a,force){var j=await api(\'/api/admin/action\',{action:a,force:!!force});'
                'if(j&&j.confirm&&confirm(j.message))adminAct(a,true);else if(j&&j.ok&&a===\'restart_bot\')setTimeout(function(){location.reload()},9000)}</script>')
    out += '<h2 class="dh">Dashboard settings</h2><div class="cfg"><table>' + checks + '</table></div>'
    out += '<h2 class="dh">What to fix</h2><div class="cfg"><ul class="perk">' + tips + '</ul></div>'
    if audit is not None:
        arows = "".join(f'<tr><td>{t(a["t"])}</td><td>{esc(a["user"])}</td><td>{esc(a["gid"])}</td><td>{esc(a["what"])}</td>'
                        f'<td>{"✓" if a["ok"] else "✗"}</td></tr>' for a in audit) or '<tr><td colspan="5" style="color:var(--dim)">Nothing yet.</td></tr>'
        out += ('<h2 class="dh">Recent dashboard actions</h2><div class="cfg" style="overflow:auto"><table><tr><th>Time</th><th>User</th>'
                '<th>Server</th><th>Action</th><th></th></tr>' + arows + '</table></div>')
    return out
