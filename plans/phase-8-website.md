# Phase 8: The website

**Goal:** `redock.sush.dev` shows what Redock does, gets people to the right download and teaches them to use it safely.

**Status (January 2, 2027):** every page is built, steps 1 to 6, except the Vercel preview. Connecting the domain and the links from elsewhere are left.

## 1. Decisions

| Area | Decision |
| --- | --- |
| Design | T3 Code's layout and scale, in Redock's own colors, type and pictures |
| Hero | The app's window, tilted, with album covers floating around it. Chosen by the owner |
| Features | What Redock does today, and nothing planned. Chosen by the owner |
| Downloads | Windows and Mac equally. The main button matches the visitor's computer. Chosen by the owner |
| Theme | Dark only, like T3 Code and Redock's default. One screenshot shows the light theme |
| Code | `apps/site` in this repo, with React, Vite, Tailwind and React Router. Every page is built to plain HTML, so search engines can read it and it needs no server |
| Hosting | Vercel, like the owner's other sites |

## 2. Look

From T3 Code: a very large, tight headline set to the left, later headings with a stepped second line, screenshots at an angle, plenty of black, and few boxes.

From Redock: everything else. The site imports `themes.css` from the app, so the colors can't drift apart.

| Color | Value | Used for |
| --- | --- | --- |
| Canvas | `#08090a` | The page |
| Surface | `#161719` | Secondary buttons, code, the demo |
| Text | `#f7f8f8` | Headings |
| Quiet text | `#8a8f98` | Everything under a heading |
| Indigo | `#5e6ad2` | The one main button in view, ticks and links in text |
| Coral | `#f25a38` | Only inside the logo's disc |

- **Type:** Inter for everything, as in the app. Headings are weight 590, from 42 px on a phone to 84 px in the hero, at about -0.045em. Text is 18 px on the home page and 16 px in the guide. JetBrains Mono is for commands and the `// sush.dev` signature only.
- **The bold part is the covers.** They're real albums from the owner's library, chosen by the owner. They take the place of T3's logos.
- **Motion:** once, as the page opens, the covers fly out of the app's Cover Flow to where they float. It uses the app's own curves. After that, things move only when someone uses them. People who ask for less motion see the final positions.
- **Left out:** awards, quotes, user counts and the number of stars. Redock has none worth showing yet, and we won't invent any.

## 3. Home page

```
 Redock // sush.dev              Features  Guide  Download  GitHub

 Your iPod                    [cover]            [cover]
 deserves better          .------------------------------.
 than iTunes.             |                              |
                     [cover]  Redock, on Cover Flow,     |
 Sync, tidy and back up   |   tilted, running off        |
 an iPod Classic...       |   the right edge             |
                          |                              |
 [ Download for Windows ] '------------------------------'
 [ Mac ] [ Source code ]        [cover]         [cover]
```

| # | Section | Heading | What it shows |
| --- | --- | --- | --- |
| 1 | Hero | Your iPod deserves better than iTunes. | Above, with the version and a reminder to back up |
| 2 | Approval | See every change. Then say yes. | A working copy of the review, beside an iPod that changes after **Approve** and back after **Undo** |
| 3 | Tidy | Tidy up years of music. | Duplicates, tags and covers, checks on new music |
| 4 | Listen | Listen before you sync. | The player, playlists, videos and themes. The one light picture |
| 5 | History | Get to know your own collection. | Genres, decades and how the library grew, and the plays the iPod counted |
| 6 | Assistants | Ask about your music. Keep the last word. | Three example questions, and the change each would suggest |
| 7 | Everything | The rest of it, and what's missing. | Every other feature, beside what Redock can't do yet |
| 8 | Last call | Go find your cable. | The download buttons again |

The source code and the credit to iOpenPod are in the buttons and the footer, not a section of their own. **The screenshots show the owner's own library,** chosen by the owner, with the names of the music folder and the iPod replaced. `node pictures.mjs` in `apps/site` takes them again, and only looks. The floating covers and the songs in the demo are real too, also chosen by the owner. What the demo does to them is made up. The iPod is a product photo the owner supplied, with its screen drawn by the page.

## 4. Other pages

| Page | What it holds |
| --- | --- |
| `/guide` | Setup, from [docs/setup.md](../docs/setup.md): install, turn off iTunes, back up, sync, fix problems |
| `/guide/mac` | From [docs/mac-test.md](../docs/mac-test.md) |
| `/guide/assistants` | From [docs/mcp.md](../docs/mcp.md), with copy buttons |
| `/download` | Both files with sizes, what each needs, how to get past the warning about unsigned apps, and the changelog |
| `/privacy` | What the site measures. Says that the app itself collects no statistics |

The guide is built from the files in `docs/`, so each instruction is written once. It has a side menu, links to each heading, and "Edit on GitHub".

**The download links** can't use GitHub's "latest release" address. It skips early versions, and 0.1.0 is one, so today it finds nothing. The build asks GitHub for the newest release, early or not, and links to its files. Publishing a release has to rebuild the site, which nothing does by itself yet. If GitHub can't be reached, the build fails and the old site stays up.

**Links between the sites:**

- Site to `sush.dev`, the owner's GitHub and the repo: the signature beside the logo, and the footer.
- Repo to site: the README, and the website field on GitHub.
- `sush.dev/projects` to site: an entry for Redock, which isn't there today. The owner adds it in the portfolio's own repo.
- The app keeps its link to `sush.dev`. **Settings → About** could link to the guide later.

**For search and sharing:** a title and description per page, a sitemap, a 1200×630 picture from the brand files, and software details that search engines understand.

## 5. Analytics

**Google Analytics loads for everyone, with no bar,** with the measurement ID `G-ZW529C0N9V`. Chosen by the owner, who knows that Europe asks for consent first.

- The site loads it directly. The owner's Tag Manager container, `GTM-58KMPCH9`, isn't used: it would need its own setup, and with both, each visit could count twice.
- It loads only on `redock.sush.dev`. Previews and local copies measure nothing.
- The privacy page says that Google Analytics is used and sets cookies, and how to block it.

Without cookies, Google's reports would have been close to empty: it only [estimates those visits](https://support.google.com/analytics/answer/9976101), and [needs 1,000 agreeing users a day](https://support.google.com/analytics/answer/11161109) to do it.

## 6. Steps

1. **Frame:** `apps/site`, shared colors, menu, footer and a Vercel preview. Lockfile and workspace changes are the lead's.
2. **Pictures:** take the screenshots again at twice the size, from the owner's library. Today's are 1360×860, which blurs when shown large.
3. **Hero,** on a wide screen and a phone. **The owner looks at it before the rest is built.**
4. **The rest of the home page.**
5. **Guide, download and privacy pages.**
6. **Analytics, sharing picture and sitemap.**
7. **Checks:** links, keyboard, contrast, less motion, 360 to 1920 px wide, and a Lighthouse score of at least 95 on a phone.
8. **Launch:** connect the domain, then add the links from the README, GitHub and `sush.dev`.

**Done when:** someone with an iPod Classic can go from the home page to a finished backup using only the site, and every download link works.

## 7. Needed from the owner

- **After each release,** redeploy the site in Vercel, or it keeps offering the old version. A deploy hook called from `release.yml` could do this.
- **When the next version is out,** remove "come with the next version" from `Features.tsx`, and the same note from the privacy page. Version 0.1.0 has no themes, fuller Analytics or update check.
- A record for `redock` at Porkbun, which runs the domain's DNS. The name already resolves to something, so check what before replacing it.
- The project entry on `sush.dev`, which the owner adds by hand.
- Approval of the hero in step 3.
