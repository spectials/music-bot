# Z7 Nexus screenshot verification

The bot checks Instagram screenshots posted in a configured Discord channel or submitted with `/ss-verify`. Members earn a role after four verified screenshots by default.

## Installation

Use Python 3.10 or newer and run these commands from the project folder.

```sh
python -m pip install -r requirements.txt
```

Install Tesseract with English language data on the machine running the bot. On Android with Termux, run `pkg install tesseract`. On a Debian or Ubuntu host, install `tesseract-ocr` and `tesseract-ocr-eng`. Check that `tesseract --list-langs` lists `eng`. If the host lacks Tesseract, submissions that need text recognition go to staff for review.

1. For a fresh install, copy `.env.example` to `.env` and set `TOKEN`. For an upgrade, keep the existing `.env` and SQLite database at `DATABASE_PATH`, which defaults to `data/nexus.db`. Run the bot from the same working directory as before.
2. Enable Server Members Intent and Message Content Intent in the Discord Developer Portal. Give the bot View Channel, Read Message History, Send Messages and Embed Links in the upload and review channels. Give it Manage Roles and position its role above the reward role.
3. Start with `python auralis.py`. Startup loads the verification extension, updates the existing database schema and syncs the screenshot commands globally.
4. Use `/ss-setup` to select an upload channel, reward role, target username, screenshot count and optional private staff log. Use `/ss-panel` to post instructions. Existing servers can keep their configuration.

## Using the bot

- `/ss-verify` accepts a single image. The upload channel accepts up to four per message. Each image must be at most 15 MB and 16 megapixels. PNG and JPEG work best.
- `/ss-status` shows verified, pending and rejected counts. Checking your own status retries a missing reward after a permission fix.
- `/ss-check` lets moderators inspect a screenshot without recording it. Run the slash command for a private report.
- `/ss-review` privately opens the oldest pending screenshot or a specific submission ID. Staff can also approve or reject from the log channel. Reviewers need Manage Messages, Manage Server, Administrator or a configured owner ID.
- `/ss-reset` lets administrators clear a member’s progress and reward, or remove a specific submission by ID.

All commands except `/ss-review` also support the configured text prefix, which defaults to `!`.

## How the decision works

The local text reader looks for the target username in the profile header and the English **Following** button below the profile details. It checks visible text only. It cannot confirm who owns the Instagram account or whether the follow is still active.

- **Verified** means the visible proof passed, with no exact duplicate or editor flag.
- **Pending** means the text is unclear, the reader is unavailable, or a file’s software field names an editor. The bot checks named PNG software fields, EXIF Software and XMP creation tools. A moderator makes the decision.
- **Rejected** includes identical copies of verified or pending images and solid-color images. File errors include a reason and instructions to retry. The bot compares both file bytes and full-resolution RGB pixels, including dimensions. Older records keep their original fingerprints.

Similar layouts, matching thumbnails, unusual image proportions, compression differences and missing metadata cannot independently reject a screenshot. The verification database stores fingerprints, findings, Discord attachment links and progress. Keep this database on persistent storage when updating the host.

## Tests

Run `python -m pip install pytest` and `python -m pytest -q`. Tests use temporary databases and simulate Discord calls locally.
