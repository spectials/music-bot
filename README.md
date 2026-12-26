# Auralis (Python) — Music + Owner bot

`auralis.py` (the bot) + `dashboard/` (website + dashboard, separate app). 80 commands, both prefix and slash.

## Setup (5 steps)

1. Install **Python 3.9+**.
2. Open a terminal in this folder:
   ```
   pip install -U -r requirements.txt
   ```
3. Start a **Lavalink v4.2+ server** (it does all the searching and streaming; no FFmpeg / yt-dlp / Deno needed any more).
   The `lavalink/` folder has a ready `application.yml` (with the YouTube plugin) and a `docker-compose.yml`:
   ```
   cd lavalink && docker compose up -d
   ```
   Without Docker: install Java 17+, download `Lavalink.jar` from the Lavalink releases page, put it next to `lavalink/application.yml` and run `java -jar Lavalink.jar`.
4. Open `.env`, fill in `TOKEN=` and `OWNER_IDS=`. If you changed the Lavalink password or address, update `LAVALINK_PASSWORD=` / `LAVALINK_URI=` too (they must match `application.yml`).
5. Run:
   ```
   python auralis.py
   ```

In the Discord Developer Portal > Bot page, turn ON **Message Content Intent** and **Server Members Intent**.
When inviting the bot, it needs the `bot` + `applications.commands` scopes (`!invite` gives you that link).

## `.env` options

| Key | Purpose |
|---|---|
| `TOKEN` | Bot token (required) |
| `OWNER_IDS` | Your user ID (for owner commands) |
| `PREFIX` | Default prefix, currently `!` |
| `LAVALINK_URI` | Address of the Lavalink server, default `http://127.0.0.1:2333` |
| `LAVALINK_PASSWORD` | Lavalink password (same as in `lavalink/application.yml`) |
| `LAVALINK_SEARCH` | Search prefix for song names: `ytsearch` (default), `ytmsearch` or `scsearch` |
| `LAVALINK_SEARCH_FALLBACK` | Used if the first search finds nothing, default `scsearch` (empty = off) |
| `AUTO_LAVALINK` | `1` (default) = if your main Lavalink goes down or its sound gets bad, the bot automatically switches to the best backup server and returns to your main when it is healthy again. `0` = off |
| `BACKUP_LAVALINK` | Optional. YOUR OWN backup Lavalink servers, tried first: `http://host:2333\|password,https://host2\|password2` |
| `AUTO_LAVALINK_LISTS` | Optional. Comma separated URLs of JSON lists of public Lavalink nodes (default `https://lavalink-list-api.pages.dev/nodes.json`) |
| `SUPPORT_URL` | Link for the `support` command |
| `LOG_CHANNEL_ID` | Log channel for server join/leave and errors |
| `DASHBOARD_LINK_URL` | Where your dashboard runs (`http://127.0.0.1:8080` or `https://music.your-domain.com`). Empty = no dashboard |
| `RESTART_MODE` | `exec` (default: the bot restarts itself) or `exit` (just quit; use when your panel/systemd/docker restarts it) |
| `DASHBOARD_LINK_KEY` | Secret shared with `dashboard/.env` (`LINK_KEY`) |

## Dashboard (separate folder)

The website + dashboard is **not inside the bot any more**. It lives in `dashboard/` and can run on the same machine or on another host.
The bot connects out to it with `bridge.py`, so the bot host needs no open port.

```
cd dashboard
python configure.py     # easy wizard (domain, Discord keys, links the bot's .env)
python run.py
```
Full guide (Cloudflare / Caddy / nginx / Docker / split hosting / troubleshooting): `dashboard/README.md`.

## On first run

- The bot uses only your own emojis (Discord application emojis). It never generates icons and never shows normal emojis. Names are listed in `ICON_NAMES.md`. You'll see `[icons]` in the terminal, including any names still missing.
- Slash commands sync automatically (`[slash]`).
- If music doesn't play, make sure Lavalink is running, then run the owner command `!doctor` (it shows whether the Lavalink node is connected).

## Files the bot creates itself (don't delete)

- `data.json` — prefix, DJ role, liked songs, playlists, blacklist, settings
- `queues.json` — lets the queue resume after a restart
- `icons/` — custom icons

If `data.json` gets corrupted, the bot saves it as `data.corrupt-<time>.json` and starts with a fresh file.

## Main commands

- **Music:** `!play <name/link>`, `skip`, `pause`, `queue`, `loop`, `shuffle`, `volume`, `seek`, `filter`, `lyrics`, `playnext`, `voteskip`, `247`
- **Personal:** `like`, `showliked`, `playliked`, `playlist save/load`, `profile`
- **Server settings:** `prefix`, `dj`, `musicchannel`, `requestchannel`, `defaultvolume`, `announce`
- **All commands:** `!help` (dropdown menu)

## New features

**1. Permissions for config commands**
- `prefix`, `dj`, `musicchannel`, `requestchannel`, `defaultvolume`, `announce`, `247`, `vcset` can only be used by people with **Manage Server** permission or the bot owner. Others get an error.
- On the dashboard, only servers where the user has Manage Server are shown and accessible (the bot re-checks this on every action).

**2. Auto pause / resume when the VC is empty**
- If no human member is left in the VC while a song is playing (only the bot), the song **pauses automatically**.
- When a member joins the VC, the song **resumes automatically** from the same spot.
- If someone paused manually with `pause`, it will not auto-resume when a member arrives.
- If the VC is empty and someone starts a song from the dashboard/a command, it also pauses and waits for a member.

**3. `vcset` - the bot's own voice channel**
- `!vcset <voice channel mention / ID / channel link / name>` -> the bot joins that VC immediately and always stays there (it comes back after a restart, and also if someone disconnects/moves it).
- `!vcset` -> view the current home VC. `!vcset off` -> remove it.
- Only a voice channel from **this server** can be set. Links/IDs from other servers are rejected, and each server has its own setting.
- With a home VC set, `play` only works for members of that VC (the bot won't move to another VC).
- The dashboard also has a "Home voice channel" card.
- The bot needs View Channel, Connect and Speak permissions in that VC.

## Help panel (new style)

`!help` now opens a modern container panel: **Choose a module...** dropdown -> the module's commands (pages) -> **Select a command...** dropdown for details. Buttons: Previous / Next / Home / Close, plus Invite / Support. This needs `discord.py>=2.7.1`.

## Your custom icons (added)

The `icons/` folder holds your emoji set, named for the bot (play.png, pause.png, err.png, ok.png, cat_music.png ...).
On start (or with `!icons sync`) the bot uploads any name it doesn't already have as an application emoji.
`icons_extra/` has the leftover icons (numbers, chevrons etc.) - not uploaded automatically.
Copy your own `.env` next to `auralis.py` (it is not included here).

## Lavalink music system

All audio now goes through **Lavalink** (via `wavelink`). The old yt-dlp / FFmpeg / Spotify-API code has been removed.

- Song names are searched with `LAVALINK_SEARCH`; links and playlist links are loaded directly by Lavalink. Which sites work depends on the sources/plugins enabled in `lavalink/application.yml` (YouTube via the `youtube-source` plugin, SoundCloud, Bandcamp, Twitch, Vimeo and direct HTTP streams are on by default).
- **Spotify links are no longer supported by the bot.** If you want them back, add the LavaSrc plugin to Lavalink - the bot needs no change.
- Filters (`bassboost`, `nightcore`, `vaporwave`, `8d`, `karaoke`, `treble`, `vibrato`, `tremolo`) and `speed` are now Lavalink filters, so they apply instantly without restarting the song.
- Volume goes up to 200% as before. Needs Lavalink **4.2.0+** (Discord's DAVE voice encryption) and `wavelink>=3.5.2`.
- If Lavalink is down when the bot starts, the bot keeps retrying every 30 seconds.
