# Auralis Dashboard (separate from the bot)

Website + web dashboard in its own folder. The bot has **no web code** any more: it only has a small `bridge.py` that
connects **out** to this dashboard. So the two can run **on the same machine or on completely different hosts**.

```
 Browser ──https──> Dashboard (your domain)  <──ws (bot dials OUT)──  Bot (anywhere, no open port needed)
```

## Quick start (3 steps)

1. `pip install -r requirements.txt` (only `aiohttp`)
2. `python configure.py` – asks domain, Application ID, Client Secret, port; makes the secret key; links the bot's `.env`
3. `python run.py` (or `./start.sh`, `start.bat`, `docker compose up -d`)

Then in the **Discord Developer Portal > OAuth2 > Redirects** add `https://YOUR-DOMAIN/callback` (the wizard prints it).
Restart the bot. Owner command `!doctor` shows `Dashboard link: connected ✅`. The owner page `/admin` shows link status, Lavalink node, bot health and a log of recent dashboard actions (who changed what).

## Which setup are you?

| Situation | Dashboard `.env` | Bot `.env` |
|---|---|---|
| **Same machine** | `PUBLIC_URL=https://music.example.com` `PORT=8080` | `DASHBOARD_LINK_URL=http://127.0.0.1:8080` |
| **Bot and dashboard on different hosts** | same as above | `DASHBOARD_LINK_URL=https://music.example.com` |
| **No domain yet (test)** | leave `PUBLIC_URL` empty | `DASHBOARD_LINK_URL=http://SERVER-IP:8080` |
| **Always:** same secret | `LINK_KEY=abc...` | `DASHBOARD_LINK_KEY=abc...` |

The bot connects to the dashboard, never the other way round, so the bot host needs **no open port, no domain, no public IP**
(works on Pterodactyl, home PC, VPS behind NAT). Only the dashboard must be reachable.

## Putting it on your domain

Pick ONE:

**A) Cloudflare Tunnel (no open port).** Zero Trust > Networks > Tunnels > create tunnel > copy the token (`eyJ...`) into
`CLOUDFLARE_TUNNEL_TOKEN`. Public hostname: `music.example.com` → Service `HTTP` → `localhost:8080`. `run.py` starts cloudflared for you.

**B) Caddy (automatic https).** DNS `A` record → your server IP, then `Caddyfile`:
```
music.example.com {
    reverse_proxy 127.0.0.1:8080
}
```

**C) nginx.** The `/bridge` path needs websocket headers:
```
server {
    server_name music.example.com;           # add certbot https as usual
    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 3600s;
    }
}
```

**D) Hosting panel with one port (Pterodactyl etc.).** Set `PORT` to the allocated port, run `python run.py`; use `http://IP:PORT`
as the address, or point a domain/tunnel to that port.

## Owner buttons (`/admin`)
* **Reconnect Lavalink** – re-registers the music node (asks to confirm if music is playing).
* **Restart bot** – saves the queues, closes cleanly and starts the bot again by itself. If your host/panel/systemd/docker already
  restarts the bot when it exits, add `RESTART_MODE=exit` to the bot's `.env` (the bot then just quits and the host starts it).
  Only the bot owner (`OWNER_IDS`) sees these buttons, and the bot checks the owner again.

## Running 24/7
* Docker: `docker compose up -d`
* Linux service: `systemd` unit with `ExecStart=/usr/bin/python3 /path/dashboard/run.py`, `Restart=always`
* pm2: `pm2 start run.py --interpreter python3 --name auralis-dashboard`

## Troubleshooting (`python configure.py --check` tests most of this)

| Problem | Fix |
|---|---|
| Site says **Bot is offline** | Bot not running, or `DASHBOARD_LINK_URL` / `DASHBOARD_LINK_KEY` wrong. Bot console prints the exact reason (`[link] ...`). |
| Bot says *wrong DASHBOARD_LINK_KEY* | The two keys differ. Copy `LINK_KEY` exactly. |
| Bot says *not the dashboard / 404* | The URL points to something else, or the proxy does not forward `/bridge` (nginx needs the websocket headers above). |
| Login: **invalid redirect_uri** | The Redirect in the Discord portal must be exactly `PUBLIC_URL/callback` (https, no trailing slash). |
| Login works, **no servers listed** | You need *Manage Server* on the server; the bot must be in it (otherwise "Invite bot" is shown). |
| Cloudflare 502/1033 | Tunnel service must be `HTTP` → `localhost:PORT`, and `run.py` must be running. |
| Dashboard restarted | Nobody is logged out (sessions are saved in `data/`), and the bot reconnects by itself within seconds. |

## Security notes
* Every dashboard action is re-checked **by the bot** against the user's real Manage Server permission.
* `LINK_KEY` is the only secret between the two. Keep `.env` private. If it leaks, change it on both sides.
* Cookies are `HttpOnly`, `SameSite=Lax`, `Secure` on https; forms use a CSRF token; requests are rate limited.

## Files
`run.py` start · `configure.py` setup wizard · `app/` code · `static/icons` icons · `data/` logins + cached bot info · `.env` settings
