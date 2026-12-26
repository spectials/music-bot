"""Easy setup for the Auralis dashboard.

    python configure.py            ask a few questions, write dashboard/.env, link the bot's .env
    python configure.py --check    test the current settings (and whether the dashboard answers)

Uses only the Python standard library.
"""
import os
import re
import secrets
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENV = Path(os.environ.get("DASHBOARD_ENV") or HERE / ".env")
BOT_ENV_DEFAULT = HERE.parent / ".env"


def read_env(path):
    out = {}
    try:
        for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
            if line.strip() and not line.strip().startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                out[k.strip()] = v.strip().strip("\"'")
    except OSError:
        pass
    return out


def set_key(path, key, value):
    """Set KEY=value in an .env file (replace the line if it exists, otherwise add it). Other lines stay untouched."""
    path = Path(path)
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    new = f"{key}={value}"
    for i, l in enumerate(lines):
        if re.match(rf"^\s*{re.escape(key)}\s*=", l):
            lines[i] = new
            break
    else:
        lines.append(new)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def ask(label, default="", secret=False, required=False, hint=""):
    while True:
        shown = f" [{'*' * 6 if (secret and default) else default}]" if default else ""
        if hint:
            print(f"   {hint}")
        v = input(f"{label}{shown}: ").strip()
        v = v or default
        if v or not required:
            return v
        print("   This one is required.\n")


def yesno(label, default=True):
    v = input(f"{label} [{'Y/n' if default else 'y/N'}]: ").strip().lower()
    return default if not v else v.startswith("y")


def norm_domain(v):
    v = v.strip().rstrip("/")
    if v and not re.match(r"https?://", v, re.I):
        v = "https://" + v
    return v


def wizard():
    cur = read_env(ENV)
    print("\n== Auralis Dashboard setup ==")
    print("Answer a few questions. Press Enter to keep the value shown in [brackets].\n")
    print("1) Your domain (the address people will open). Leave empty if you have none yet - you can run on http://IP:PORT first.")
    domain = norm_domain(ask("   Domain, e.g. music.example.com", cur.get("PUBLIC_URL", "")))
    print("\n2) Discord Developer Portal > your application")
    cid = re.sub(r"\D", "", ask("   Application ID (General Information)", cur.get("DISCORD_CLIENT_ID", ""), required=True))
    secret = ask("   Client Secret (OAuth2 > Reset Secret)", cur.get("DISCORD_CLIENT_SECRET", ""), secret=True, required=True)
    print("\n3) Port the dashboard listens on (hosting panel with one allocated port? use that port).")
    port = re.sub(r"\D", "", ask("   Port", cur.get("PORT", "8080"))) or "8080"
    print("\n4) Cloudflare Tunnel (optional). Paste the tunnel token (starts with eyJ) or leave empty.")
    cf = ask("   Tunnel token", cur.get("CLOUDFLARE_TUNNEL_TOKEN", ""), secret=True)
    key = cur.get("LINK_KEY") or secrets.token_urlsafe(24)
    support = cur.get("SUPPORT_URL", "")

    ENV.write_text(
        "# Auralis dashboard settings (made by configure.py). Never share this file.\n"
        f"PUBLIC_URL={domain}\nDISCORD_CLIENT_ID={cid}\nDISCORD_CLIENT_SECRET={secret}\n"
        f"# Shared password between the bot and the dashboard\nLINK_KEY={key}\nPORT={port}\n"
        f"CLOUDFLARE_TUNNEL_TOKEN={cf}\nSUPPORT_URL={support}\n", encoding="utf-8")
    try:
        ENV.chmod(0o600)
    except OSError:
        pass
    print(f"\n[ok] saved {ENV}")

    local = f"http://127.0.0.1:{port}"
    print("\n5) Where does the BOT run?")
    print("   a) same machine as this dashboard   b) a different host / provider")
    same = (input("   Choose a or b [a]: ").strip().lower() or "a").startswith("a")
    link_url = local if same else (domain or "")
    if not same and not domain:
        print("   A bot on another host needs your domain (or this server's public http://IP:PORT).")
        link_url = ask("   Public address of this dashboard, e.g. https://music.example.com or http://1.2.3.4:8080", "", required=True)
    bot_env = BOT_ENV_DEFAULT
    if same and bot_env.exists() and yesno(f"\n   Found the bot's .env at {bot_env}. Link it automatically?"):
        set_key(bot_env, "DASHBOARD_LINK_URL", link_url)
        set_key(bot_env, "DASHBOARD_LINK_KEY", key)
        print("[ok] bot .env updated. Restart the bot.")
    else:
        print("\n   Put these 2 lines in the BOT's .env (next to auralis.py):")
        print(f"       DASHBOARD_LINK_URL={link_url}")
        print(f"       DASHBOARD_LINK_KEY={key}")

    redirect = (domain or local) + "/callback"
    print("\n== Last steps ==")
    print(f" 1. Discord Developer Portal > OAuth2 > Redirects > add:   {redirect}")
    print(" 2. Start the dashboard:   python run.py")
    print(" 3. Restart the bot. In Discord the owner command `!doctor` shows 'Dashboard link: connected'.")
    if cf:
        print(f" 4. Cloudflare Zero Trust > Tunnels > Public hostname > Service: HTTP, URL: localhost:{port}")
    print("\nCheck anytime with:  python configure.py --check")


def check():
    sys.path.insert(0, str(HERE))
    from app import config
    print("\n== Dashboard check ==")
    bad = False
    for level, text in config.problems():
        print(f" [{'FIX' if level == 'error' else 'tip'}] {text}")
        bad = bad or level == "error"
    if not config.problems():
        print(" [ok] settings look complete")
    for label, url in (("local", f"http://127.0.0.1:{config.PORT}"), ("public", config.PUBLIC_URL)):
        if not url:
            continue
        try:
            with urllib.request.urlopen(url + "/health.json", timeout=8) as r:
                body = r.read().decode()[:200]
            print(f" [ok] {label} {url} answers: {body}")
        except Exception as e:
            print(f" [--] {label} {url} did not answer ({type(e).__name__}). "
                  + ("Start it with `python run.py`." if label == "local" else "Check DNS / tunnel / reverse proxy / firewall."))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    try:
        check() if "--check" in sys.argv else wizard()
    except (KeyboardInterrupt, EOFError):
        print("\ncancelled")
