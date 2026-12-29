# Z7 NEXUS / Auralis (Python) — Spotify-Only Music + Server Management Bot

`auralis.py` (the bot) + `utils/spotify.py` & `utils/spotify_connect.py` (official Spotify Web API + Spotify Connect OAuth control server). Runs cleanly on **Bot-Hosting.net** or any Python 3.10+ host without mandatory Lavalink, YouTube, SoundCloud, or Google OAuth.

## Spotify-Only Architecture (Free vs Premium)

- **Works for everyone (no Premium, no API credentials needed):**
  - **Open in Spotify** & **Search on Spotify** link buttons on track, album, playlist, and search cards.
  - **`/jam [spotify-jam-link]`** to share official Spotify Jam invite links created in Spotify with a **Join Spotify Jam** button.
  - Public `oEmbed` title/thumbnail lookups for Spotify URLs.
- **Requires `SPOTIFY_CLIENT_ID` (+ optional `SPOTIFY_CLIENT_SECRET`):**
  - Rich song-name search, `/play` autocomplete, full album/playlist tracklists with pagination, artwork, attribution, and unavailable-track filtering.
- **Requires Spotify Premium + `/connect`:**
  - Remote playback control via the official **Spotify Connect Web API** (`/play`, `/pause`, `/resume`, `/skip`, `/previous`, `/seek`, `/volume`, `/loop`, `/shuffle`, `/nowplaying`, `/devices`) and the private browser control page (`SPOTIFY_CONNECT_PORT`).
  - Non-Premium (Free) accounts receive Spotify's `403 PREMIUM_REQUIRED` notice cleanly alongside functional **Open in Spotify** / **Search on Spotify** buttons (never faking a "Playing" state).

## Setup (Bot-Hosting.net / Local)

1. Install **Python 3.10+**.
2. Install dependencies:
   ```
   pip install -U -r requirements.txt
   ```
3. Configure `.env` (copy `.env.example` -> `.env`):
   - Set `TOKEN=` and `OWNER_IDS=`.
   - Leave `LAVALINK_ENABLED=false` for pure Spotify-only operation (no Lavalink server required).
   - Set `SPOTIFY_CLIENT_ID=` (and optional `SPOTIFY_CLIENT_SECRET=`) from https://developer.spotify.com/dashboard.
   - For `/connect` OAuth + private control page, set `SPOTIFY_CONNECT_PORT=8765`, `SPOTIFY_CONNECT_PUBLIC_URL=https://your-host-or-tunnel`, `SPOTIFY_REDIRECT_URI=https://your-host-or-tunnel/spotify/callback`, and `SPOTIFY_TOKEN_SECRET=<random-secret>`, and add that exact Redirect URI in your Spotify Developer App settings.
4. Start command on Bot-Hosting.net:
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
| `SPOTIFY_CLIENT_ID` | Spotify Developer app Client ID for Spotify API lookups & `/connect` OAuth |
| `SPOTIFY_CLIENT_SECRET` | Optional Spotify Developer app Client Secret for app-level Client Credentials search |
| `SPOTIFY_COUNTRY_CODE` | ISO country code for Spotify track availability (default `IN`) |
| `SPOTIFY_REDIRECT_URI` | Exact OAuth callback URL registered in Spotify Dashboard (`.../spotify/callback`) |
| `SPOTIFY_CONNECT_PUBLIC_URL` | Base URL for your private Spotify Connect control page (`http(s)://...`) |
| `SPOTIFY_CONNECT_HOST` | Bind host for private Spotify Connect control web server (default `0.0.0.0`) |
| `SPOTIFY_CONNECT_PORT` | Bind port for private Spotify Connect control web server (default `8765`) |
| `SPOTIFY_TOKEN_SECRET` | Signing secret for private control links & OAuth PKCE state (recommended in production) |
| `LAVALINK_ENABLED` | `false` (default) — Spotify-only mode; no Lavalink connection attempts or Google OAuth |
| `LAVALINK_URI` | Optional Lavalink server address (only used if `LAVALINK_ENABLED=true`) |
| `LAVALINK_PASSWORD` | Optional Lavalink password |
| `LAVALINK_SEARCH` | `spsearch` (Spotify-only search prefix) |
| `LAVALINK_SEARCH_FALLBACK` | Empty by default (YouTube, SoundCloud, Deezer, Apple Music, Tidal removed) |
| `AUTO_LAVALINK` | `0` when Lavalink is disabled |
| `SUPPORT_URL` | Link for the `support` command |
| `LOG_CHANNEL_ID` | Log channel for server join/leave and errors |
| `DASHBOARD_LINK_URL` | Optional dashboard URL; empty = disabled |
| `RESTART_MODE` | `exec` (default) or `exit` (recommended on panel hosts like Bot-Hosting.net) |
| `DASHBOARD_LINK_KEY` | Optional secret shared with `dashboard/.env` (`LINK_KEY`) |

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

- **Music & Spotify:** `/play <name/link>`, `/search`, `/connect`, `/devices`, `/jam [link]`, `/nowplaying`, `/pause`, `/resume`, `/skip`, `/previous`, `/volume`, `/loop`, `/shuffle`, `/seek`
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

## Music Architecture

Music runs in **Spotify-only** mode via official Spotify Web API lookups (`utils/spotify.py`), official Spotify Connect device controls & private PKCE control web server (`utils/spotify_connect.py`), and `/jam` official invite sharing. Optional Lavalink remains off unless `LAVALINK_ENABLED=true`.

- **Spotify support (`utils/spotify.py` + LavaSrc):** Supports song name searches, track/album/playlist URLs, pagination, unavailable-track skipping, artist & album artwork attribution, and `Open in Spotify` buttons independently of YouTube/Google OAuth (requires `SPOTIFY_CLIENT_ID` + `SPOTIFY_CLIENT_SECRET`).
- **Optional YouTube & Provider Safety (`utils/music_providers.py`):** YouTube is optional (`YOUTUBE_ENABLED=false` by default). Circuit breakers prevent repeated requests to failing providers (such as SoundCloud format errors) and duplicate queue entries.
- Filters (`bassboost`, `nightcore`, `vaporwave`, `8d`, `karaoke`, `treble`, `vibrato`, `tremolo`) and `speed` are now Lavalink filters, so they apply instantly without restarting the song.
- Volume goes up to 200% as before. Needs Lavalink **4.2.0+** (Discord's DAVE voice encryption) and `wavelink>=3.5.2`.
- If Lavalink is down when the bot starts, the bot keeps retrying every 30 seconds.
