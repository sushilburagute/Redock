// Takes the site's pictures of Redock from the owner's own library: `node pictures.mjs`, or `node pictures.mjs duplicates` for one.
// `node pictures.mjs covers` takes only the album covers.
// The app has to be open at http://127.0.0.1:1420, in developer mode, with the iPod connected.
// It only looks: every request that could change something is stopped. The names of the music
// folder and the iPod are replaced before the page sees them. Look at each picture before you commit it.
import { execFileSync } from 'node:child_process'
import { rm } from 'node:fs/promises'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'

const at = (path) => fileURLToPath(new URL(path, import.meta.url))
const { chromium } = createRequire(at('../desktop/package.json'))('@playwright/test')
const APP = 'http://127.0.0.1:1420'
const python = at('../../service/.venv/Scripts/python.exe')

const only = process.argv.slice(2)
const SHOTS = [
  {
    name: 'cover-flow',
    route: 'coverflow',
    async then(page) {
      await page.getByRole('slider', { name: 'Position among the albums' }).fill('135')
    },
  },
  {
    name: 'duplicates',
    route: 'duplicates',
    async then(page) {
      await page.getByText('Comparing your songs').waitFor({ state: 'hidden', timeout: 35_000 })
      await page.getByRole('tab', { name: /Same title only/ }).click()
      // Marks a second copy of two songs. That stays on the page until someone chooses to remove them.
      for (const song of [/^2000 Light Years Away from Kerplunk/, /^Longview from Greatest Hits/]) {
        await page.getByRole('group', { name: song }).first().getByRole('button', { name: 'Remove' }).click()
      }
    },
  },
  {
    name: 'analytics',
    route: 'analytics',
    async then(page) {
      const part = page.getByRole('heading', { name: 'What you have' })
      await part.waitFor()
      // Only the page inside the window scrolls, not the window.
      await part.evaluate((heading) => {
        let pane = heading.parentElement
        while (pane && !/auto|scroll/.test(getComputedStyle(pane).overflowY)) pane = pane.parentElement
        if (pane) pane.scrollTop += heading.getBoundingClientRect().top - pane.getBoundingClientRect().top - 16
      })
    },
  },
  {
    name: 'artist-light',
    route: 'library',
    colorScheme: 'light',
    async then(page) {
      await page.getByRole('tab', { name: 'Artists' }).click()
      await page.getByRole('searchbox').fill('green day')
      await page.getByText('Green Day', { exact: true }).first().click()
      await page.getByRole('button', { name: 'Play', exact: true }).last().click()
      await page.waitForTimeout(9000)
    },
  },
].filter(({ name }) => !only.length || only.includes(name))

/** Album covers that stand on their own: in the hero, and beside the songs in the demo. */
const COVERS = { 'american-idiot': /^American Idiot/, starboy: /^Starboy$/, true: /^True$/, x: /^x \(/, 'jab-we-met': /^Jab We Met/, rockstar: /^Rockstar$/ }

async function covers(page) {
  const songs = page.waitForResponse((response) => response.url().endsWith('/api/v1/tracks'))
  // The app signs the address of every cover. Any one of them has what the others need.
  const signed = page.waitForRequest((request) => /\/media\/\d+\/cover\//.test(request.url()))
  await page.goto(`${APP}/#coverflow`)
  const all = (await (await songs).json()).songs
  const { origin, search } = new URL((await signed).url())
  for (const [name, album] of Object.entries(COVERS)) {
    const song = all.find((one) => one.in_library && one.has_artwork && album.test(one.album))
    const answer = await page.request.get(`${origin}/api/v1/media/${String(song.id).replace(/\D/g, '')}/cover/large${search}`)
    if (!answer.ok()) throw new Error(`No cover for ${name}`)
    execFileSync(python, ['-c', 'import io, sys; from PIL import Image; Image.open(io.BytesIO(sys.stdin.buffer.read())).convert("RGB").resize((600, 600), Image.LANCZOS).save(sys.argv[1], quality=82, method=6)', at(`public/pictures/${name}.webp`)], { input: await answer.body() })
  }
}

async function guard(page) {
  await page.route('**/*', (route) => (['GET', 'HEAD', 'OPTIONS'].includes(route.request().method()) ? route.continue() : route.abort()))
  await page.route('**/api/v1/status', async (route) => {
    const response = await route.fetch()
    const status = await response.json()
    await route.fulfill({ response, json: { ...status, library: status.library && { ...status.library, path: 'Music' }, ipod: status.ipod && { ...status.ipod, name: 'My iPod' } } })
  })
}

async function settle(page) {
  for (let tries = 0; tries < 24; tries++) {
    await page.waitForTimeout(500)
    if (await page.evaluate(() => [...document.images].every((image) => image.complete && image.naturalWidth))) break
  }
  await page.evaluate(() => document.activeElement?.blur())
  await page.mouse.move(2, 500)
  await page.waitForTimeout(1500)
}

const browser = await chromium.launch({ channel: 'msedge', args: ['--autoplay-policy=no-user-gesture-required', '--mute-audio'] })
try {
  if (!only.length || only.includes('covers')) {
    const page = await browser.newPage()
    await guard(page)
    await covers(page)
    await page.unrouteAll({ behavior: 'ignoreErrors' })
    console.log('covers taken')
  }
  const taken = await Promise.allSettled(SHOTS.map(async ({ name, route, colorScheme = 'dark', then }) => {
    const page = await browser.newPage({ viewport: { width: 1360, height: 860 }, deviceScaleFactor: 2, colorScheme })
    page.setDefaultTimeout(20_000)
    await page.addInitScript(() => localStorage.setItem('introduced', 'yes'))
    await guard(page)
    await page.goto(`${APP}/#${route}`)
    await page.getByRole('button', { name: /songs match/ }).waitFor()
    await then(page)
    await settle(page)
    const file = at(`public/pictures/${name}.png`)
    await page.screenshot({ path: file })
    await page.unrouteAll({ behavior: 'ignoreErrors' })
    execFileSync(python, ['-c', 'import sys; from PIL import Image; Image.open(sys.argv[1]).save(sys.argv[2], quality=82, method=6)', file, file.replace('.png', '.webp')])
    await rm(file)
  }))
  taken.forEach((result, index) => console.log(SHOTS[index].name, result.reason ? String(result.reason).slice(0, 400) : 'taken'))
} finally {
  await browser.close()
}
