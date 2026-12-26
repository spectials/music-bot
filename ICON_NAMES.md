# Emoji names the bot looks for

Create your emojis in Discord Developer Portal > your app > **Emojis** with these names (a `au_` or `gv_` prefix is also fine, e.g. `au_play`).
Or put PNG files named `<name>.png` in the `icons/` folder and run `!icons sync`.
A name you don't create simply shows nothing (the bot never uses normal emojis).

## Music buttons & commands
`play`, `search`, `join`, `leave`, `pause`, `resume`, `skip`, `forceskip`, `skipto`, `previous`, `stop`, `queue`, `nowplaying`, `volume`, `loop`, `shuffle`, `clearqueue`, `remove`, `move`, `seek`, `forward`, `rewind`, `replay`, `history`, `autoplay`, `speed`, `sleep`, `grab`, `similar`, `mood`, `artistradio`, `lyrics`, `forcefix`, `leavecleanup`, `playnext`, `voteskip`, `247`, `top`, `filter`, `like`, `unlike`, `showliked`, `playliked`, `playlist`, `ping`, `stats`, `uptime`, `invite`, `support`, `avatar`, `userinfo`, `serverinfo`, `help`, `help_title`, `prefix`, `active`, `backup`, `badge`, `blacklist`, `branding`, `getinv`, `leaveserver`, `mutual`, `node`, `nopaccess`, `reload`, `restart`, `serverlist`, `team`, `icons`, `dj`, `sync`, `announce`, `musicchannel`, `requestchannel`, `defaultvolume`, `8ball`, `coinflip`, `roll`, `choose`, `poll`, `profile`, `news`

## Help categories
`cat_fun`, `cat_music`, `cat_filters`, `cat_favourites`, `cat_info`, `cat_utility`, `cat_config`, `cat_owner`

## Message icons (replace ❌ ✅ ⚠️ ℹ️ etc.)
`err`, `ok`, `warn`, `info`, `voldown`, `empty`, `home`, `save`, `clock`, `note`

## Extra names that are also understood
The bot tries these in order for message icons, e.g. for ❌ it tries `err`, `error`, `cross`, `x`, `remove`; for ✅ it tries `ok`, `success`, `check`, `voteskip`. See `UNI_ICON` in `auralis.py` for the full list.
