# Z7 Nexus Bot

Clean, modular multipurpose Discord bot built from scratch with `discord.py` 2.x (hybrid `/` slash + customizable prefix commands) and async SQLite (`aiosqlite`).

## Modules Included

- **Admin & Moderation (`cogs/admin.py`)**: `ban`, `tempban`, `softban`, `unban`, `kick`, `timeout`/`mute`, `untimeout`, `warn`, `warnings`, `delwarn`, `clearwarns`, `modlogs`, `purge`, `slowmode`, `lock`, `unlock`, `lockdown`, `nuke`, `nick`, `role`, `massrole`, `announce`, `say`, `setprefix`, `setmodlog`, `setwelcome`, `setautorole`.
- **Giveaways (`cogs/giveaways.py`)**: `gcreate` (interactive modal), `gstart` (role/account-age/server-age/bonus-entry requirements), `gdrop` (instant click drop), `gend`, `greroll`, `gcancel`, `gpause`, `gresume`, `gedit`, `glist`, `ginfo`, `gblacklist`.
- **Multi-Panel Tickets (`cogs/tickets.py`)**: Multiple panels per server (button or dropdown mode), multiple categories per panel, custom welcome/naming/max-open limits, HTML transcripts, plus full ticket management (`tclaim`, `tunclaim`, `ttransfer`, `tclose`, `tcloserequest`, `treopen`, `tdelete`, `tadd`, `tremove`, `trename`, `tmove`, `tpriority`, `ttranscript`, `talert`, `tlist`, `tstats`, `tblacklist`).
- **Music + Audio Filters (`cogs/music.py`)**: Glitch-free `yt-dlp` + `ffmpeg` playback with live seek tracking (applying filters never resets the song to `0:00`), reconnect resilience, interactive player buttons, `queue`, `search`, `seek`, `loop`, `shuffle`, `volume`, `247`, `autoplay`, `lyrics`, and DSP filters (`bassboost`, `superbass`, `nightcore`, `vaporwave`, `8d`, `karaoke`, `treble`, `tremolo`, `vibrato`, `soft`, `lofi`, `earrape`, `clear`).
- **SS Verification (`cogs/ss_verification.py` & `utils/image_forensics.py`)**:
  - Watches your verification channel (or `/ss-verify`) for Instagram follow proof screenshots (e.g. `z7esports.in`).
  - Scans EXIF/XMP/PNG metadata for editing software (Photoshop, PicsArt, Canva, Snapseed, GIMP, etc.).
  - Blocks exact duplicates & stolen screenshots via SHA-256 + normalized pixel SHA-256.
  - Blocks cropped/resized/recompressed stolen screenshots via 64-bit perceptual `dHash` + `aHash` Hamming distance.
  - Runs Error Level Analysis (ELA) to flag localized tampering for staff review (`Approve`/`Reject` buttons).
  - Automatically grants the configured reward role when a user reaches `4/4` verified screenshots (`ss-setup`, `ss-panel`, `ss-status`, `ss-check`, `ss-reset`).
- **Utility (`cogs/utility.py`)**: Interactive `help` menu, `ping`, `botinfo`, `serverinfo`, `userinfo`, `avatar`, `banner`, `roleinfo`, `membercount`, `poll`, `afk`, `snipe`, `remind`, `embed`.

## Setup

1. Copy `.env.example` to `.env` and fill in `DISCORD_TOKEN`.
2. Ensure Termux / Python voice dependencies are installed for Music:
   - Termux package: `pkg install ffmpeg`
   - Python packages: `pip install PyNaCl davey yt-dlp`
3. Run tests:
   ```bash
   pytest -q
   ```
4. Start the bot:
   ```bash
   python3 main.py
   ```
