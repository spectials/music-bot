"""Start the Auralis dashboard:   python run.py        (setup first with: python configure.py)"""
import asyncio
import sys

if sys.version_info < (3, 9):
    sys.exit("Python 3.9+ is needed.")
try:
    import aiohttp  # noqa: F401
except ImportError:
    sys.exit("aiohttp is missing. Run:  pip install -r requirements.txt")

from app import config, server, tunnel
from aiohttp import web


def banner():
    print("=" * 60)
    print(" Auralis Dashboard")
    print("=" * 60)
    errs = False
    for level, text in config.problems():
        print(f" [{'!!' if level == 'error' else '! '}] {text}")
        errs = errs or level == "error"
    return errs


async def main():
    errs = banner()
    server.load_sessions()
    runner = web.AppRunner(server.make_app())
    await runner.setup()
    tun = bool(config.CF_TOKEN)
    host = "127.0.0.1" if tun else config.HOST
    try:
        await web.TCPSite(runner, host, config.PORT).start()
    except OSError as e:
        sys.exit(f"[web] cannot use {host}:{config.PORT}: {e}\n      Change PORT in .env (the hosting panel's allocated port, if you have one).")
    url = config.PUBLIC_URL or f"http://127.0.0.1:{config.PORT}"
    print(f"[web] running on {host}:{config.PORT}  ->  {url}")
    print(f"[web] Discord Developer Portal > OAuth2 > Redirects: {config.redirect_uri(url)}")
    print(f"[web] In the BOT's .env:  DASHBOARD_LINK_URL={url}   DASHBOARD_LINK_KEY=<same as LINK_KEY>")
    if errs:
        print("[web] Fix the [!!] items above, then restart. (The site still opens, but login/bot link will not work.)")
    if tun:
        print(f"[cloudflare] Zero Trust > Networks > Tunnels > Public hostname > Service: HTTP, URL: localhost:{config.PORT}")
        tunnel.start(config.PORT)
    try:
        await asyncio.Event().wait()
    finally:
        await tunnel.stop()
        await runner.cleanup()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[web] stopped")
