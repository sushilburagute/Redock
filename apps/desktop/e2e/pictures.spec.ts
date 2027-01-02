import { join } from 'node:path'
import { expect, test, type Page } from '@playwright/test'

/*
 * Pictures of every state, for looking through by hand. They're only taken when
 * REDOCK_PICTURES names a folder to put them in.
 */
const folder = process.env.REDOCK_PICTURES ?? ''
test.skip(!folder, 'Set REDOCK_PICTURES to take them')
test.afterEach(({ page }) => page.unrouteAll({ behavior: 'ignoreErrors' }))

// The service's answers, changed on their way here.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Body = any
const change = (page: Page, path: string, edit: (body: Body) => Body) => page.route(`**/api/v1/${path}`, async (route) => {
  const response = await route.fetch()
  await route.fulfill({ response, json: edit(await response.json()) })
})
const fail = (page: Page, path: string) => page.route(`**/api/v1/${path}`, (route) => route.fulfill({ status: 500, json: { detail: 'The drive stopped answering. Connect it again, then try again.' } }))
const noSongs = (page: Page) => change(page, 'tracks', () => ({ songs: [] }))
const job = (kind: string, more: object) => ({ id: 1, kind, status: 'running', done: 0, total: 0, message: '', detail: '', since: Date.now() / 1000 - 40, ...more })
const scanning = (page: Page, total: number) => change(page, 'status', (body) => ({ ...body, library: { ...body.library, last_scan: null }, jobs: [job('scan', { done: 1204, total, message: 'Reading songs', detail: '03 Slow Tide.mp3' })] }))

const STATES: { name: string; route: string; set?: (page: Page) => Promise<unknown>; then?: (page: Page) => Promise<unknown> }[] = [
  { name: 'library-failed', route: 'library', set: (page) => fail(page, 'tracks') },
  { name: 'library-loading', route: 'library', set: (page) => page.route('**/api/v1/tracks', () => undefined) },
  { name: 'library-empty', route: 'library', set: noSongs },
  { name: 'library-away', route: 'library', set: async (page) => { await noSongs(page); await change(page, 'status', (body) => ({ ...body, library: { ...body.library, online: false } })) } },
  { name: 'library-no-match', route: 'library', then: (page) => page.getByRole('searchbox').fill('zzzz') },
  { name: 'first-scan', route: 'library', set: async (page) => { await noSongs(page); await scanning(page, 5000) } },
  { name: 'first-scan-coverflow', route: 'coverflow', set: async (page) => { await noSongs(page); await scanning(page, 5000) } },
  { name: 'coverflow-empty', route: 'coverflow', set: noSongs },
  { name: 'coverflow', route: 'coverflow' },
  { name: 'analytics-empty', route: 'analytics', set: noSongs },
  { name: 'playlists-empty', route: 'playlists', set: (page) => change(page, 'playlists', () => ({ playlists: [] })) },
  { name: 'changes-empty', route: 'changes', set: (page) => change(page, 'batches', () => ({ batches: [] })) },
  { name: 'tags-good', route: 'tags', set: (page) => change(page, 'reports/tag-problems', () => ({ problems: [] })) },
  { name: 'duplicates-good', route: 'duplicates', set: (page) => change(page, 'reports/duplicates', () => ({ groups: [] })) },
  { name: 'add-unchecked', route: 'add', set: (page) => change(page, 'intake', (body) => ({ ...body, online: true, checked: null, songs: [], last_result: null })) },
  { name: 'add-stopped', route: 'add', set: (page) => change(page, 'intake', (body) => ({ ...body, online: true, checked: null, songs: [], last_result: { status: 'failed', message: 'The drive was unplugged while Redock was reading it.' } })) },
  { name: 'videos-none', route: 'videos', set: (page) => change(page, 'videos', (body) => ({ ...body, folders: [], videos: [] })) },
  { name: 'ipod-none', route: 'ipod', set: (page) => change(page, 'status', (body) => ({ ...body, ipod: null })) },
  { name: 'ipod-reading', route: 'ipod', set: (page) => change(page, 'status', (body) => ({ ...body, ipod: { ...body.ipod, last_read: null, reading: true } })) },
  { name: 'ipod-problem', route: 'ipod', set: (page) => change(page, 'status', (body) => ({ ...body, ipod: { ...body.ipod, last_read: null, problem: 'The iPod’s library file is damaged. Restore a backup, or sync it again.' } })) },
  { name: 'ipod-failed', route: 'ipod', set: (page) => fail(page, 'reports/ipod') },
  { name: 'ipod-backups', route: 'ipod', set: (page) => change(page, 'backups', (body) => ({ ...body, folder: null })), then: (page) => page.getByRole('tab', { name: 'Backups' }).click() },
  { name: 'starting', route: 'library', set: (page) => page.route('**/api/v1/status', () => undefined) },
  { name: 'cannot-start', route: 'library', set: (page) => page.route('**/api/v1/status', (route) => route.abort()) },
  { name: 'lost', route: 'library', then: async (page) => { await page.waitForTimeout(1500); await page.route('**/api/v1/**', (route) => route.abort()); await page.getByRole('button', { name: 'Restart' }).waitFor({ timeout: 20_000 }) } },
  { name: 'settings', route: 'settings/appearance' },
  { name: 'setup', route: 'library', set: async (page) => { await page.addInitScript(() => localStorage.setItem('introduced', 'yes')); await change(page, 'status', (body) => ({ ...body, library: null })) } },
]
for (const colorScheme of ['dark', 'light'] as const) {
  for (const { name, route, set, then } of STATES) {
    test(`${name}, ${colorScheme}`, async ({ page }) => {
      await page.emulateMedia({ colorScheme })
      await set?.(page)
      await page.goto(`/#${route}`)
      await expect(page.getByRole('main')).toBeVisible({ timeout: 60_000 })
      await then?.(page)
      await page.waitForTimeout(1800)
      for (const [width, height] of [[1360, 860], [900, 560]] as const) {
        await page.setViewportSize({ width, height })
        await page.waitForTimeout(150)
        await page.screenshot({ path: join(folder, `${name}-${colorScheme}-${width}.png`) })
      }
    })
  }
}
