import { expect, test, type Page } from '@playwright/test'
import { open } from './open'

/*
 * Only single answers are blocked or held here, because the service never fails on its own.
 * Everything else is the real service on made-up data.
 */
const api = (path: string) => `**/api/v1/${path}`
const fail = (page: Page, path: string) => page.route(api(path), (route) => route.fulfill({ status: 500, json: { detail: `The made-up reason. ${path}` } }))

test.setTimeout(120_000)
test.afterEach(({ page }) => page.unrouteAll({ behavior: 'ignoreErrors' }))

const PAGES: [route: string, blocked: string, title: string][] = [
  ['library', 'tracks', 'Your songs couldn’t be loaded'],
  ['coverflow', 'tracks', 'Your songs couldn’t be loaded'],
  ['analytics', 'tracks', 'Your songs couldn’t be loaded'],
  ['analytics', 'reports/listening', 'New plays couldn’t be loaded'],
  ['ipod', 'reports/ipod', 'Your library and iPod couldn’t be compared'],
  ['ipod', 'tracks', 'Your library and iPod couldn’t be compared'],
  ['playlists', 'playlists', 'Your playlists couldn’t be loaded'],
  ['playlists', 'tracks', 'Your playlists couldn’t be loaded'],
  ['tags', 'reports/tag-problems', 'Tags couldn’t be checked'],
  ['tags', 'tracks', 'Tags couldn’t be checked'],
  ['duplicates', 'reports/duplicates', 'Duplicates couldn’t be checked'],
  ['duplicates', 'tracks', 'Duplicates couldn’t be checked'],
  ['changes', 'batches', 'Your changes couldn’t be loaded'],
  ['add', 'intake', 'The folder couldn’t be read'],
  ['videos', 'videos', 'Your videos couldn’t be listed'],
  ['claude', 'claude', 'The connection details couldn’t be loaded'],
  ['settings/tags', 'cleanup/style', 'Your tag rules couldn’t be loaded'],
  ['settings/online', 'cleanup/online', 'Your online services couldn’t be loaded'],
  ['settings/storage', 'storage', 'Storage couldn’t be measured'],
]
for (const [route, blocked, title] of PAGES) {
  test(`${route} says so when ${blocked} can’t be loaded, and can try again`, async ({ page }) => {
    await fail(page, blocked)
    await open(page, route)
    const failed = page.getByRole('heading', { name: title })
    await expect(failed).toBeVisible({ timeout: 20_000 })
    await expect(page.getByText('The made-up reason.').first()).toBeVisible()
    await page.unroute(api(blocked))
    await page.getByRole('button', { name: 'Try again' }).click()
    await expect(failed).toBeHidden({ timeout: 20_000 })
  })
}

test('an action that fails with no place of its own says so', async ({ page }) => {
  await fail(page, 'scans/library')
  await fail(page, 'scans/ipod')
  await fail(page, 'duplicates/dismissed')
  await open(page, 'duplicates')
  for (const [name, path] of [[/^Scan again/, 'scans/library'], [/^Read again/, 'scans/ipod'], ['Not duplicates', 'duplicates/dismissed']] as const) {
    await page.getByRole('button', { name }).first().click()
    await expect(page.getByText(`The made-up reason. ${path}`)).toBeVisible()
  }
})

test('songs stay on the screen when loading them again fails', async ({ page }) => {
  await open(page)
  await expect(page.getByRole('listbox', { name: 'Songs' })).toBeVisible()
  await fail(page, 'tracks')
  // A scan that has just finished is what makes the list load again.
  await page.route(api('status'), async (route) => {
    const response = await route.fetch()
    const body = await response.json()
    await route.fulfill({ response, json: { ...body, library: { ...body.library, last_scan: body.library.last_scan + 1 } } })
  })
  await expect(page.getByText(/^This page may be out of date/)).toBeVisible({ timeout: 20_000 })
  await expect(page.getByRole('listbox', { name: 'Songs' }).getByRole('option').first()).toBeVisible()
})

test('a short wait shows nothing, and a long one says what it’s for', async ({ page }) => {
  // The songs are fetched once and kept, so a service busy with other tests can't make the wait longer.
  const held = { ms: 0 }
  let songs: Buffer | undefined
  await page.route(api('tracks'), async (route) => {
    songs ??= await (await route.fetch()).body()
    await new Promise((resolve) => setTimeout(resolve, held.ms))
    await route.fulfill({ body: songs, contentType: 'application/json', headers: { 'Access-Control-Allow-Origin': '*' } })
  })
  /** How visible the waiting words ever got, looked at once a frame. */
  await page.addInitScript(() => {
    const seen = window as unknown as { most: number }
    seen.most = 0
    const look = () => {
      for (const one of document.querySelectorAll('[role=status]')) if (one.textContent === 'Loading your songs') seen.most = Math.max(seen.most, Number(getComputedStyle(one).opacity))
      requestAnimationFrame(look)
    }
    requestAnimationFrame(look)
  })
  const most = () => page.evaluate(() => (window as unknown as { most: number }).most)
  await open(page)
  held.ms = 100
  await page.reload()
  await expect(page.getByRole('listbox', { name: 'Songs' })).toBeVisible()
  expect(await most()).toBeLessThan(0.2)
  held.ms = 1500
  await page.reload()
  await expect(page.getByText('Loading your songs')).toBeVisible()
  await expect(page.getByRole('listbox', { name: 'Songs' })).toBeVisible()
  expect(await most()).toBe(1)
})

test('nothing in a toolbar moves while a page loads', async ({ page }) => {
  await page.route(/\/api\/v1\/(tracks|reports|batches|playlists)/, async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 700))
    await route.continue()
  })
  for (const [route, waiting] of [['library', 'Loading your songs'], ['coverflow', 'Loading your albums'], ['tags', 'Checking your tags']] as const) {
    await page.goto(`/#${route}`)
    await page.reload()
    await expect(page.getByText(waiting)).toBeVisible({ timeout: 90_000 })
    const places = () => page.getByRole('main').locator('h1, input[type=search], [role=combobox], [role=tab], button:has-text("Tidy by rules"), button:has-text("See as a list")').evaluateAll((all) => all.map((one) => { const { x, y, width } = one.getBoundingClientRect(); return [x, y, width].map(Math.round).join() }))
    const before = await places()
    expect(before.length).toBeGreaterThan(1)
    await expect(page.getByText(waiting)).toBeHidden({ timeout: 20_000 })
    expect((await places()).slice(0, before.length)).toEqual(before)
  }
})

const scanOf = (done: number) => ({ id: 1, kind: 'scan', status: 'running', done, total: 5000, message: 'Reading songs', detail: '03 Slow Tide.mp3', since: Date.now() / 1000 - 40 })
// The service's answers, changed on their way here.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const changeStatus = (page: Page, edit: (body: any) => object) => page.route(api('status'), async (route) => {
  const response = await route.fetch()
  await route.fulfill({ response, json: edit(await response.json()) })
})

test('the first scan shows how far it is, and the covers spread out once when it’s done', async ({ page }) => {
  let scanning = true
  await changeStatus(page, (body) => (scanning ? { ...body, library: { ...body.library, last_scan: null }, jobs: [scanOf(1204)] } : body))
  await page.goto('/#coverflow')
  const scan = page.getByRole('region', { name: 'Reading your music folder' })
  await expect(scan).toContainText('1,204', { timeout: 90_000 })
  await expect(scan).toContainText('03 Slow Tide.mp3')
  await expect(scan.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '1204')
  scanning = false
  await expect(page.getByRole('listbox', { name: 'Albums' })).toBeVisible({ timeout: 20_000 })
  await expect.poll(() => gap(page), { timeout: 5000 }).toBeGreaterThan(50)
  await expect.poll(() => page.evaluate(() => localStorage.getItem('spread-next'))).toBeNull()
})

/** How far the second cover is from the middle of the page. */
const gap = (page: Page) => page.locator('[data-index="1"]').evaluate((one) => Math.abs(new DOMMatrix((one as HTMLElement).style.transform).m41))

test('the covers’ spread can be seen again from Settings, and turned off', async ({ page }) => {
  await page.addInitScript(() => {
    const seen = window as unknown as { least: number }
    seen.least = Infinity
    const look = () => {
      const one = document.querySelector<HTMLElement>('[data-index="1"]')
      if (one?.style.transform) seen.least = Math.min(seen.least, Math.abs(new DOMMatrix(one.style.transform).m41))
      requestAnimationFrame(look)
    }
    requestAnimationFrame(look)
  })
  const least = () => page.evaluate(() => (window as unknown as { least: number }).least)
  await open(page, 'coverflow')
  await expect.poll(() => gap(page)).toBeGreaterThan(50)
  await page.goto('/#settings/appearance')
  await page.reload()
  await page.getByRole('button', { name: 'Show me' }).click()
  await expect.poll(() => gap(page)).toBeGreaterThan(50)
  expect(await least()).toBe(0)
  await page.goto('/#settings/appearance')
  await page.getByLabel(/Spread the covers out/).uncheck()
  await expect(page.getByRole('button', { name: 'Show me' })).toBeDisabled()
  await page.evaluate(() => localStorage.setItem('spread-next', 'yes'))
  await page.goto('/#coverflow')
  await page.reload()
  await expect(page.getByRole('listbox', { name: 'Albums' })).toBeVisible()
  expect(await least()).toBeGreaterThan(50)
})

test('an iPod that is read for the first time is announced', async ({ page }) => {
  let reading = true
  await changeStatus(page, (body) => (reading ? { ...body, ipod: { ...body.ipod, last_read: null, reading: true } } : body))
  await page.goto('/#ipod')
  await expect(page.getByRole('heading', { name: 'Reading your iPod' })).toBeVisible({ timeout: 90_000 })
  reading = false
  await expect(page.getByText(/is ready\. [\d,]+ songs on it match your library\./)).toBeVisible({ timeout: 20_000 })
})

test('Redock says when it can’t start, and can try again', async ({ page }) => {
  await page.route(api('status'), (route) => route.abort())
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Starting Redock' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Redock couldn’t start' })).toBeVisible({ timeout: 20_000 })
  await page.unroute(api('status'))
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByRole('navigation', { name: 'Main' })).toBeVisible({ timeout: 90_000 })
})

test('losing the service moves nothing, and a restart brings it back', async ({ page }) => {
  await open(page)
  const list = page.getByRole('listbox', { name: 'Songs' })
  const before = await list.boundingBox()
  await page.route(api('**'), (route) => route.abort())
  const lost = page.getByRole('alert').filter({ hasText: 'Redock stopped answering' })
  await expect(lost).toBeVisible({ timeout: 20_000 })
  expect(await list.boundingBox()).toEqual(before)
  await page.unroute(api('**'))
  await lost.getByRole('button', { name: 'Restart' }).click()
  await expect(lost).toBeHidden({ timeout: 20_000 })
  await expect(list).toBeVisible()
})
