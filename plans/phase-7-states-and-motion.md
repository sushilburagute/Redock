# Phase 7: Starting, loading, empty and error states

**Goal:** Redock looks finished when there is nothing to show, when it has to wait and when something fails. Everything that moves has a reason to.

The motion rules come from [Emil Kowalski's skills](https://github.com/emilkowalski/skills), read at commit `f5ea3bc`: `emil-design-eng`, `improve-animations`, `choreograph` and `fix-layout-shift`.

**Status (January 2, 2027):** built. The owner still has to look through the pictures, and at each animation slowly.

## What we found

**Loading is too fast for skeletons.** On a made-up library of 5,000 songs, the slowest request took 145 ms and most took under 25 ms. Emil's rule is no spinner or shimmer under 300 ms, because the flash looks like a fault. Redock flashes a line of text there today, and changes the toolbar with it.

The waits people notice are starting (2.3 seconds from source, with data already there), the first scan, reading the iPod, and long jobs. The packaged service took 5.1 seconds the first time and 3 after that, which includes making 200 test songs.

**Some failures are never shown:**

| Where | What happens |
| --- | --- |
| iPod | If the comparison or the songs fail to load, it says "Comparing your library and iPod" forever |
| Playlists, Tag problems, Duplicates | The same, if the songs fail to load |
| Analytics | If the listening history fails to load, it looks as if there is none |
| Nine actions | Nothing is said if they fail: Scan again, Look for iPod, Stop, Check for new music, Check again (videos), Send all waiting, keeping duplicates apart, dismissing lost songs, replacing the assistant's key |
| Every page that fails to load | It says what went wrong, but has no "Try again" |

**Every state looks the same.** "All done", "nothing yet", "no match" and "plug something in" are all a small heading and grey italics in the top corner of a large empty pane.

**Motion is mostly restrained already.** There are no page transitions and no `transition: all`. The gaps are in part 4.

## The design

### One layout for every state

`Empty`, `Loading`, `Notice` and the setup page become one component, built like the setup page: an icon, a title, one or two lines and at most one primary button, left-aligned in a block in the middle of the pane.

| Size | Used for | Icon | Title | Text |
| --- | --- | --- | --- | --- |
| Page | A whole page | 40 px, light | New `type-display`: 22/28, weight 590, -0.022em | `type-body`, up to 48 characters a line |
| Panel | Inside a tab or the review sheet | 28 px, light | `type-section` | `type-body` |
| Line | A sidebar or a small card | 16 px, regular | None | `type-meta` |

- Titles use `text-balance` and text uses `text-pretty`. No italics, except for a missing tag such as "No title".
- Words never use the faintest text color, which has about 3:1 contrast. This covers part of C23 in the [backlog](phase-6-backlog.md).
- Icons stay Phosphor: light at 28 px and up, regular at 16, bold at 12 and below. Fill only means "chosen" or a status.
- Color only carries meaning. An error gets a red icon, but its text stays the normal color so it's easy to read.
- Redock's own mark for waiting is the 30-contact dock meter from the status bar, not a spinner.

### Five kinds of empty

| Kind | Example | Icon | Button |
| --- | --- | --- | --- |
| First use | No playlists yet | The page's own sidebar icon | The one thing to do first |
| All done | Your tags are in order | `CheckCircle`, green | None |
| No match | No albums match | `MagnifyingGlass` | Clear the search |
| Not connected | Connect your iPod | `DeviceMobile` or `HardDrives` | Look again, or choose another folder |
| Stopped | The check stopped | `WarningCircle` | Try again |

Buttons go where the words are. Two pages now say "choose Scan again below", which points at the status bar. They get the button itself.

### Errors

Each one says what happened, what is safe and what to do next, and has a button. "See the log" is the second choice, for failures the owner can't fix.

| Failure | Where it shows |
| --- | --- |
| Redock can't start | The whole window, with an icon and steps for each known reason |
| The service stops while in use | A notice floating above the status bar, so the page doesn't jump |
| A page can't load | In the page, under its usual toolbar, with "Try again" |
| An action fails | Beside its button, or in a toast if it has no place of its own |
| A write to the iPod was interrupted | The banner stays at the top of every page. It matters more than the jump it causes |

## The work

Four pull requests, in this order. Each can be released by itself.

### 1. Nothing fails silently

- [x] Show an error on the iPod, Playlists, Tag problems, Duplicates and Analytics pages when *any* of their data fails.
- [x] Add "Try again" to every page that can fail to load. It fetches the data again.
- [x] Show a toast for the nine silent actions, from one place in `main.tsx`. Each action opts in, so an error is never shown twice.
- [x] Keep showing the songs already loaded if loading them *again* fails.

### 2. The shared state component

- [x] Build it in `components/Page.tsx`, add `type-display`, and move every page, tab, sheet and sidebar to it.
- [x] Keep each page's real toolbar while it loads, so nothing changes place.
- [x] Show waiting text only after 300 ms, as a 150 ms fade done in CSS. No skeletons.
- [x] Rewrite the words for each state, following the style in `CLAUDE.md`.
- [x] Keep the width of a button whose label changes, and of counts that arrive late.

### 3. Starting and first use

- [x] **Starting:** show the window's real frame at once, with Redock's icon and the dock meter. After 8 seconds, add "Still starting. The first time can take longer."
- [x] **Can't start:** an icon, a title and steps for each reason, with "Try again". A small Rust command stops the service and starts a new one, which also helps when it stops answering later.
- [x] **First scan:** a page of its own in Library and Cover Flow, with the song count in large figures, the current song, the meter and the time left.
- [x] **First songs:** when a music folder has been scanned for the first time, the covers in Cover Flow spread out from the middle, once. This is the one place for delight. It can be turned off in Settings > Appearance, and seen again from there.
- [x] **First iPod:** the same layout while it's read. Then it says how many songs match.
- [x] **Introduction:** slides move the way the owner goes, 24 px over 250 ms. The arrow keys change them at once.

### 4. Motion

The values are in `styles.css` once, and everything uses them. All of this is done.

| Now | Change to | Why |
| --- | --- | --- |
| `--ease-out: cubic-bezier(0.2, 0, 0, 1)`, typed out three more times | `cubic-bezier(0.23, 1, 0.32, 1)`, in one place | Emil's curve, and one source |
| Buttons don't react to a press | `scale(0.97)`, 160 ms. Not on rows or tabs | The button should feel pressed |
| Menus, selects and tooltips grow from their center | Grow from what opened them, from `scale(0.95)`. Tooltips 125 ms, menus 150 ms | Shows where they came from |
| Each tooltip in a row animates | Only the first does | A row of buttons feels faster |
| Menus opened from the keyboard animate | They appear at once | Keyboard actions are never animated |
| The review sheet slides in, then vanishes | It slides in over 250 ms and leaves the same way over 200 ms | It should leave the way it came |
| Dialogs and toasts vanish | Dialogs fade out in 150 ms. Toasts use a transition of 250 ms, so a new one doesn't restart it | The same |
| Progress bars jump every 0.7 seconds | The fill moves steadily with `scaleX`, linear | Progress shouldn't ease or jump |
| Reduced motion turns everything off | Movement stops, short fades stay | Fades still say what changed |
| The introduction's meter counts up in JavaScript | CSS, and still with reduced motion | It ignores that setting today |

**Stays as it is:** the sidebar's slide, by the owner's choice, Cover Flow's movement and the turning cover, which show where things are, and the color taken from a cover. **Never added:** page transitions, rows that fade in, charts that redraw, numbers that count up on load, or looping decoration.

## Checks

- [x] Browser tests for each failure in part 1. They block single requests, which is the only thing mocked. The rest still uses the real service on made-up data.
- [x] A test that holds a request for 200 ms and sees no waiting text, then for 1 second and sees it.
- [x] A test that no toolbar or button moves while a page loads, on a slowed-down connection.
- [x] A test with reduced motion on: nothing moves, and the meter stays still.
- [x] Pictures of every state in dark and light, at 900×560 and 1360×860, for the owner to look through. Set `REDOCK_PICTURES` to a folder and run `pnpm --filter @redock/desktop e2e pictures` to take them.
- [x] Time the packaged app's first and second start.
- [ ] Look at each animation at a fifth of its speed, and again the next day.
- [x] Cover Flow and the 5,000-song list still pass their speed tests.

**Done when:** every row in "Some failures are never shown" has a test, no page shows a bare line of text, and the owner has approved the pictures.

## Decided by the owner

- **No skeletons.** Loading is too fast for them.
- **The sidebar keeps its slide.** Emil's rules would open it at once, because it has a keyboard shortcut.
- **The covers spread out after the first scan,** and this can be turned off.
