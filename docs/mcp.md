# Use Redock with Claude or Codex

Redock has a built-in MCP server. It lets an assistant search your library, answer questions about it and suggest changes. **Only you can approve a change, in Redock.**

It works in T3 Code, Claude Code and Codex, and in any other assistant on this computer that can use an MCP server over HTTP with a header.

## Before you start

- **Keep Redock open.** The server runs inside it, and only this computer can reach it.
- **Get your key.** In Redock, open **Connect an assistant**. It shows the address and your key, and has a tab for each app with everything ready to copy.
- **Keep the key private.** Don't commit it to a repo. Below, replace `YOUR_KEY` with it.

The address is `http://127.0.0.1:47600/mcp`.

## Install

### T3 Code

One setup covers both Claude and Codex threads.

1. Make a separate project for music, with file writing and shell commands turned off. [Why](#keep-it-safe).
2. Open **Settings → Tools**, select your environment, then choose **Add server**.
3. Name it `redock`, and enter the address.
4. Add a header named `Authorization` with the value `Bearer YOUR_KEY`. Mark it **Secret**.
5. Start a new thread in the music project.

Servers added this way work in every project. To limit Redock to the music project, open a thread there and ask the agent to "add an MCP server called redock to this project only". Have it ask for the key in a private card instead of pasting the key into the chat.

### Claude Code

```shell
claude mcp add --transport http --scope user redock http://127.0.0.1:47600/mcp --header "Authorization: Bearer YOUR_KEY"
claude mcp list
```

The list should show `redock` as connected. `--scope user` makes it available in every folder. Leave it out to use Redock only in the folder you're in.

### Codex

Add this to the end of `config.toml`, in the `.codex` folder inside your user folder. The Codex app, its editor extension and the command line share this file.

```toml
[mcp_servers.redock]
url = "http://127.0.0.1:47600/mcp"
http_headers = { Authorization = "Bearer YOUR_KEY" }
```

Restart Codex, then check with `codex mcp list`. This shows that the server is set up, not that it's reachable. To keep the key out of the file, put it in an environment variable and name that instead:

```shell
codex mcp add redock --url http://127.0.0.1:47600/mcp --bearer-token-env-var REDOCK_KEY
```

## Use it

Ask in your own words:

- "Which albums are missing artwork?"
- "Which songs have I never played on my iPod?"
- "Which soundtracks are split into several albums? Suggest one album artist for each."
- "Make a playlist of my 30 most played songs."
- "Copy my Gym playlist from Spotify, using songs I have." This also needs a Spotify connection in your assistant.

When it suggests a change:

1. The change appears in Redock under **Changes**. Nothing has happened yet.
2. Look through it, and untick anything you don't want.
3. Approve or reject it. You can undo it later.

## What it can do

| Tool | What it does |
| --- | --- |
| `get_status` | Shows whether the drive and iPod are connected |
| `search_tracks`, `get_tracks` | Finds songs by name, tags, length, folder or the day you got them, and reads their details |
| `find_albums` | Lists albums with their album artist, song count and compilation setting, and names similar ones |
| `library_summary` | Counts songs by artist, album, genre, year or format |
| `find_duplicates` | Lists songs that may be copies |
| `find_tag_problems` | Lists missing and inconsistent tags |
| `compare_ipod` | Shows how the library and iPod differ |
| `list_playlists`, `get_playlist` | Reads playlists |
| `match_songs` | Checks which songs of a list you have |
| `find_missing_songs` | Compares a long list, such as your Spotify playlists, and groups what you don't have by artist and album |
| `lookup_metadata` | Asks MusicBrainz about up to 10 songs, if you turned that on in Settings |
| `list_batches`, `get_batch` | Shows suggested changes and what happened to them |
| `propose_tag_edits`, `propose_artwork` | Suggests new tags or covers |
| `propose_tag_edits_by_filter` | Suggests the same tags for every song that fits, such as a genre for a few albums |
| `propose_trash` | Suggests which duplicates to remove |
| `propose_playlist`, `propose_spotify_playlist` | Suggests a playlist |
| `propose_sync` | Suggests a sync to the iPod |
| `withdraw_proposal` | Takes back an assistant's own suggestion that you haven't decided on. It stays in **Changes** as rejected |

No tool can approve, apply, undo, restore, eject or change a setting. The key doesn't open the part of Redock that can.

## Keep it safe

Downloaded songs can carry hidden instructions in their tags. Redock passes tags on as plain data and tells the assistant not to follow them, but it can't control what else your assistant is allowed to do. So use Redock where the assistant **can't write files or run commands**: a separate T3 Code project, or an empty folder with those requests refused. In Codex, start with `codex --sandbox read-only`.

Song names, tags, plays, ratings and paths inside your music folder are sent to the company behind your assistant: Anthropic for Claude, OpenAI for Codex. Your audio isn't.

## If it doesn't work

| What you see | What to do |
| --- | --- |
| It can't connect | Open Redock, then reconnect: `/mcp` in Claude Code, a restart in Codex, or **Restart agent session** in T3 Code's command palette |
| `401`, or the key is missing or has been replaced | Copy the key again from **Connect an assistant**. Check that the value starts with `Bearer ` |
| `403`, unexpected host | Use `127.0.0.1` or `localhost` in the address, with the port Redock shows |
| It works on this computer, but not from the web or another computer | That's by design. The server only answers this computer |
| No songs are found | Choose your music folder in Redock, and wait for the scan to finish |

**To replace the key,** open **Connect an assistant** and choose **Replace the key**. Every assistant loses access until you give it the new one.

**To disconnect,** remove `redock` in T3 Code's **Settings → Tools**, run `claude mcp remove --scope user redock`, or run `codex mcp remove redock`. Then replace the key.
