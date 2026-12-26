"""Optional Cloudflare Tunnel (puts the dashboard on your Cloudflare domain without opening a port).
Only used when CLOUDFLARE_TUNNEL_TOKEN is set in dashboard/.env."""
import asyncio
import os
import platform
import re
import shutil
import stat
import sys
import time
import urllib.request

from . import config

BIN_DIR = config.ROOT / "bin"
_cf = {"proc": None, "task": None, "stop": False, "connected": False}


def _download(url, dest, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Auralis dashboard setup)"})
    with urllib.request.urlopen(req, timeout=timeout) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)


def _chmod_x(path):
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def cloudflared_target():
    """(download url, file name) for this OS/CPU. (None, None) if unsupported"""
    base = "https://github.com/cloudflare/cloudflared/releases/latest/download/"
    arch = "arm64" if platform.machine().lower() in ("aarch64", "arm64") else "amd64"
    if sys.platform.startswith("linux"):
        return base + f"cloudflared-linux-{arch}", "cloudflared"
    if sys.platform == "win32":
        return base + "cloudflared-windows-amd64.exe", "cloudflared.exe"
    return None, None


def ensure_cloudflared():
    """cloudflared binary: system one if present, otherwise download into bin/ (no root needed)"""
    found = shutil.which("cloudflared")
    if found:
        return found
    url, fname = cloudflared_target()
    if not url:
        print("[cloudflare] No auto-download for this OS. Install cloudflared yourself.")
        return None
    exe = BIN_DIR / fname
    if exe.exists():
        return str(exe)
    try:
        BIN_DIR.mkdir(exist_ok=True)
        print("[cloudflare] Downloading cloudflared (one time)...")
        tmp = exe.with_name(fname + ".part")
        _download(url, tmp, timeout=180)
        os.replace(tmp, exe)
        _chmod_x(exe)
        return str(exe)
    except Exception as e:
        print(f"[cloudflare] cloudflared download failed: {e!r}. Put the binary 'cloudflared' in the bin/ folder.")
        return None


def _redact(text):
    return re.sub(r"eyJ[A-Za-z0-9_=+/\-]{20,}", "<token>", text)


async def _reader(proc):
    shown = 0
    while True:
        line = await proc.stdout.readline()
        if not line:
            break
        text = _redact(line.decode(errors="replace").strip())
        low = text.lower()
        if "registered tunnel connection" in low and not _cf["connected"]:
            _cf["connected"] = True
            print("[cloudflare] Tunnel connected ->", config.PUBLIC_URL or "(set PUBLIC_URL in .env)")
        if text and (shown < 40 or " err " in low or "error" in low):
            shown += 1
            print("[cloudflare]", text[:300])


async def supervisor(port):
    """Runs cloudflared and restarts it with backoff if it stops"""
    delay = 5
    loop = asyncio.get_running_loop()
    while not _cf["stop"]:
        exe = await loop.run_in_executor(None, ensure_cloudflared)
        if not exe:
            return
        env = dict(os.environ)
        env["TUNNEL_TOKEN"] = config.CF_TOKEN   # not on the command line, so it is not visible in the process list
        proc = None
        try:
            proc = await asyncio.create_subprocess_exec(
                exe, "tunnel", "--no-autoupdate", "--protocol", "http2", "--edge-ip-version", "4", "run",
                env=env, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        except Exception as e:
            print("[cloudflare] failed to start:", repr(e))
        if proc is not None:
            _cf["proc"] = proc
            started = time.monotonic()
            await _reader(proc)
            code = await proc.wait()
            _cf["connected"], _cf["proc"] = False, None
            if _cf["stop"]:
                return
            print(f"[cloudflare] cloudflared exited (code {code}). Restarting in {delay}s...")
            if time.monotonic() - started > 120:
                delay = 5
        await asyncio.sleep(delay)
        delay = min(delay * 2, 60)


def start(port):
    _cf["stop"] = False
    _cf["task"] = asyncio.create_task(supervisor(port))


async def stop():
    _cf["stop"] = True
    proc = _cf.get("proc")
    if proc is not None and proc.returncode is None:
        try:
            proc.terminate()
            await asyncio.wait_for(proc.wait(), 5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    task = _cf.get("task")
    if task is not None and not task.done():
        task.cancel()
