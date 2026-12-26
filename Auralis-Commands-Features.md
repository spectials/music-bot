# Auralis Bot: Commands & Features

Default prefix: `!` (`PREFIX` in `.env`). 80 commands in total (159 names including aliases). Both prefix and slash.

## ✨ Features
- **Music:** Lavalink-powered search/links/playlists, queue pages, Now Playing progress bar
- **Smart queue:** shuffle, loop (track/queue), move, skipto, playnext, voteskip, history
- **Filters:** bassboost, nightcore, vaporwave, 8d, karaoke, treble, vibrato, tremolo + speed 0.5-2.0
- **Favourites & playlists:** like songs, playlist save/load, liked songs shuffle
- **Discovery:** autoplay, similar, mood mixes, artist radio, lyrics
- **Autofix:** the bot repairs voice glitches by itself (reconnects and resumes the song, clears ghost voice sessions, restarts as a last resort, max once per hour)
- **Auto Lavalink:** your main Lavalink (.env) is used first; if it goes down or the sound quality drops, the bot tests public + your own backup servers, joins the best one, moves the songs over and comes back to your main when it is healthy
- **24/7 mode, sleep timer, leave cleanup, queue restored after a restart**
- **Server controls:** DJ role, music-only channel, request channel, default volume, custom prefix
- **Owner tools:** blacklist, no-prefix access, badges, branding, server list, backup, health check
- **Fun:** 8ball, coinflip, dice, choose, poll
- **Everything is free: no premium system, no locked features**

---

## 🎵 Music (38)
| Command | Aliases | Kaam |
|---|---|---|
| play | p | Play a song/playlist |
| search | | Top 5 results, pick from a dropdown |
| join | j, connect | Summon to your VC |
| leave | dc, disconnect | Leave the VC |
| pause | | Pause |
| resume | unpause | Resume |
| skip | s, next | Skip |
| forceskip | fs | Skip for users with Manage Server |
| skipto | st, jump | Jump to a queue number |
| previous | prev, back | Pichla song |
| stop | | Queue clear + stop |
| queue | q | Queue (pages) |
| nowplaying | now, current | What's playing now |
| volume | vol, v | Volume 0-200 |
| loop | repeat | off / track / queue |
| shuffle | mix | Queue shuffle |
| clearqueue | cq, clear | Queue clear |
| remove | rm | Remove a song from the queue |
| move | mv | Change a song's position |
| seek | | Seek to a time (1:30 / 90 / 1m30s) |
| forward | fwd | Aage jao |
| rewind | rw | Peeche jao |
| replay | rp | Replay the song from the start |
| history | h | Recently played songs |
| autoplay | ap | Similar songs when the queue ends |
| speed | | Speed 0.5 to 2.0 |
| sleep | sleeptimer | Sleep timer |
| grab | save | Song link by DM |
| similar | | 5 milte-julte songs |
| mood | | chill/happy/sad/party/workout/focus/romantic/sleep |
| artistradio | ar | A mix of an artist's top songs |
| lyrics | ly | Lyrics |
| forcefix | fix | Voice glitch fix |
| leavecleanup | lc | Remove songs of people who left the VC |
| playnext | pn | Song sabse aage daalo |
| voteskip | vs | Skip by vote |
| 247 | stay | 24/7 mode |
| top | mostplayed, leaderboard | Most played songs on the server |

## 🎚️ Filters (1)
| Command | Aliases | Kaam |
|---|---|---|
| filter | filters, fx | bassboost, nightcore, vaporwave, 8d, karaoke, treble, vibrato, tremolo, reset |

## ❤️ Favourites (5)
| Command | Aliases | Kaam |
|---|---|---|
| like | fav, heart | Add the current song to your liked list |
| unlike | unfav | Remove from your liked list |
| showliked | liked, favs | View your liked songs |
| playliked | pliked | Play your liked songs (shuffle option) |
| playlist | pl | save / load / list / show / delete |

## ℹ️ Info (5)
| Command | Aliases | Kaam |
|---|---|---|
| ping | | Latency |
| stats | botinfo | Bot stats |
| uptime | | Uptime |
| invite | inv | Bot invite link |
| support | | Support server link |

## 🧰 Utility (4)
| Command | Aliases | Kaam |
|---|---|---|
| avatar | av, pfp | Avatar bada |
| userinfo | ui, whois | User info |
| profile | me, stats_me | Music profile |
| serverinfo | si, guildinfo | Server info |

## 🎲 Fun (5)
| Command | Aliases | Kaam |
|---|---|---|
| 8ball | eightball | Magic 8-ball |
| coinflip | flip, coin | Heads/Tails |
| roll | dice | Dice (max 20) |
| choose | pick | Pick one of the options |
| poll | | Poll (max 9 options) |

## ⚙️ Config (7)
| Command | Aliases | Kaam |
|---|---|---|
| prefix | setprefix | Server prefix |
| announce | | Now Playing message on/off |
| dj | | DJ role set/remove |
| musicchannel | mc | Music in one channel only |
| requestchannel | rc | Song request channel |
| defaultvolume | defvol | Default volume (1-150) |
| vcset | homevc, sethomevc | Bot ka home voice channel (24/7): vcset <vc/link> / off |

## 👑 Owner only (16)
| Command | Aliases | Kaam |
|---|---|---|
| active | | Servers where music is currently playing |
| backup | | Send data.json |
| badge | | badge add/remove/list |
| blacklist | bl | blacklist add/remove/list |
| branding | | name / avatar / status / activity |
| getinv | gi | Server invite |
| leaveserver | ls, leaveguild | Server chhodo |
| mutual | | Common servers |
| node | doctor, diag | Lavalink health check |
| np | nopaccess, noprefix, nop | No-prefix access: `np add @user 7d/1m/3m/6m/1y/3y/lifetime`, `np remove`, `np check`, `np list` |
| lavalink | ll, lavanode | Main Lavalink + automatic backup: `lavalink`, `lavalink auto on/off`, `lavalink check`, `lavalink find`, `lavalink main` |
| autofix | af | Auto-repair of voice glitches: `autofix`, `autofix on/off`, `autofix restart on/off`, `autofix quiet on/off` |
| gencode | gc, generatecode | Make premium codes (sent to your DM): `gencode <duration> [count]` |
| codes | listcodes | Unused premium codes (DM) |
| delcode | revokecode | Delete an unused code |
| premiumlist | premiumservers | List premium servers |
| premiumremove | unpremium | Remove premium from a server |
| reload | rd | data.json reload |
| restart | | Bot restart |
| serverlist | sl, servers | Server list |
| sync | | Slash commands sync |
| icons | | Custom icons sync/reset/regen |
| team | | List of owners |

## 💎 Premium (per server)
Premium belongs to the **server**. The owner makes a code with `gencode`, a member redeems it inside the server with `redeem <code>`, and that server becomes premium for the code's duration (7d, 1m, 3m, 6m, 1y, 3y, lifetime). Codes stack. `premium` shows status, who activated it and for how long; `perks` lists the features.

Premium commands change the bot's own profile **inside that server only** and need Administrator:
| Command | Aliases | Kaam |
|---|---|---|
| redeem | claim | Activate premium for this server |
| premium | prem, pstatus | Premium status of this server |
| perks | premiumfeatures, pfeatures, features | Premium features |
| bpfp | botpfp | Bot profile picture (attach image) / `bpfp reset` |
| bbanner | botbanner | Bot banner (attach image) / `bbanner reset` |
| bbio | botbio | Bot bio / `bbio reset` |
| bnameplate | botnameplate, bname | Styled display name: `bnameplate neon Auralis`, `bnameplate list`, `bnameplate reset` |
| bdeco | botdeco | Avatar decoration: 8 styles, or `bdeco custom` with your own transparent PNG frame, `bdeco off` |

When premium ends, the bot's profile in that server goes back to normal automatically.
