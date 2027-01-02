import { expect, test, type Page } from '@playwright/test'
import { open } from './open'

/*
 * The app's own side is made up here: it has no update to give, and can't be installed by a test.
 * Everything else is the real service on made-up data.
 */
interface App { asked: string[]; refuse: Record<string, string>; finish?: () => void }

async function inApp(page: Page, refuse: Record<string, string> = {}) {
  await page.addInitScript((refused) => {
    const app: App = { asked: [], refuse: refused }
    const callbacks = new Map<number, (sent: unknown) => void>()
    const answers: Record<string, unknown> = { can_update: true, check_for_update: '9.9.9' }
    const address = { port: 47611, token: 'playwright-only-interface-token' }
    Object.assign(window, {
      app,
      __TAURI_EVENT_PLUGIN_INTERNALS__: { unregisterListener: () => undefined },
      __TAURI_INTERNALS__: {
        metadata: { currentWindow: { label: 'main' }, currentWebview: { label: 'main', windowLabel: 'main' } },
        transformCallback: (callback: (sent: unknown) => void) => { callbacks.set(callbacks.size + 1, callback); return callbacks.size },
        unregisterCallback: () => undefined,
        invoke: async (command: string, sent?: { progress?: { id: number } }) => {
          app.asked.push(command)
          if (command === 'service_address' || command === 'restart_service') return address
          if (command === 'download_update') {
            callbacks.get(sent?.progress?.id ?? 0)?.({ index: 0, message: { done: 20_000_000, total: 48_000_000 } })
            await new Promise<void>((resolve) => { app.finish = resolve })
          }
          if (app.refuse[command]) throw app.refuse[command]
          if (command === 'install_update') return new Promise(() => undefined)
          return answers[command] ?? null
        },
      },
    })
  }, refuse)
}
const asked = (page: Page) => page.evaluate(() => (window as unknown as { app: App }).app.asked)
const finish = (page: Page) => page.evaluate(() => (window as unknown as { app: App }).app.finish?.())
const card = (page: Page) => page.getByRole('region', { name: 'Update' })

test.setTimeout(120_000)
test.afterEach(({ page }) => page.unrouteAll({ behavior: 'ignoreErrors' }))

test('a new version is offered by itself, and Later leaves it in Settings', async ({ page }) => {
  await inApp(page)
  await open(page)
  await expect(card(page)).toContainText('Redock 9.9.9 is ready', { timeout: 30_000 })
  await card(page).getByRole('button', { name: 'Later' }).click()
  await expect(card(page)).toBeHidden()
  await page.goto('/#settings/about')
  await expect(page.getByText('Redock 9.9.9 is ready')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Update and restart' })).toBeEnabled()
})

test('an update downloads, then closes Redock to install', async ({ page }) => {
  await inApp(page)
  await open(page, 'settings/about')
  await page.getByRole('button', { name: 'Check for updates' }).click()
  await page.getByRole('button', { name: 'Update and restart' }).click()
  await expect(page.getByText('Downloading, 20 of 48 MB')).toBeVisible()
  // The card follows it on every other page.
  await page.goto('/#library')
  await expect(card(page)).toContainText('Downloading, 20 of 48 MB')
  expect(await asked(page)).not.toContain('install_update')
  await finish(page)
  await expect(card(page)).toContainText('Closing safely')
  expect(await asked(page)).toContain('install_update')
  // The service is closed by now, and that is no fault to report.
  await page.route('**/api/v1/status', (route) => route.abort())
  await page.waitForTimeout(6000)
  await expect(page.getByText('Redock stopped answering')).toBeHidden()
})

test('an update waits for a change that began while it was downloading', async ({ page }) => {
  await inApp(page)
  let changing = false
  await page.route('**/api/v1/status', async (route) => {
    const response = await route.fetch()
    const body = await response.json()
    await route.fulfill({ response, json: changing ? { ...body, jobs: [{ id: 1, kind: 'backup', status: 'running', done: 1, total: 9, message: 'Copying', detail: '', since: 0 }] } : body })
  })
  await open(page, 'settings/about')
  await page.getByRole('button', { name: 'Check for updates' }).click()
  const update = page.getByRole('button', { name: 'Update and restart' })
  await update.click()
  await expect(page.getByText('Downloading, 20 of 48 MB')).toBeVisible()
  changing = true
  // The status is asked for every 2.5 s.
  await page.waitForTimeout(3500)
  await finish(page)
  await expect(update).toBeDisabled()
  await expect(page.getByText('You can update when what Redock is doing now has finished.')).toBeVisible()
  expect(await asked(page)).not.toContain('install_update')
  changing = false
  await update.click({ timeout: 10_000 })
  expect(await asked(page)).toContain('install_update')
})

test('an update that isn’t genuine or can’t be installed says so', async ({ page }) => {
  await inApp(page, { download_update: 'not_genuine' })
  await open(page, 'settings/about')
  await page.getByRole('button', { name: 'Check for updates' }).click()
  await page.getByRole('button', { name: 'Update and restart' }).click()
  await expect(page.getByText('Downloading, 20 of 48 MB')).toBeVisible()
  await finish(page)
  await expect(page.getByText(/isn’t a genuine Redock update/)).toBeVisible()
  expect(await asked(page)).not.toContain('install_update')

  await page.evaluate(() => { (window as unknown as { app: App }).app.refuse = { install_update: 'install_failed' } })
  await page.getByRole('button', { name: 'Update and restart' }).click()
  await expect(page.getByText('Downloading, 20 of 48 MB')).toBeVisible()
  await finish(page)
  await expect(page.getByText(/couldn’t be installed/)).toBeVisible()
  // The service was closed for it, so it's started again.
  await expect.poll(() => asked(page)).toContain('restart_service')
})

test('a check that fails only says so when the owner asked for it', async ({ page }) => {
  await inApp(page, { check_for_update: 'check_failed' })
  await open(page, 'settings/about')
  await expect.poll(() => asked(page), { timeout: 20_000 }).toContain('check_for_update')
  await expect(page.getByText(/couldn’t look for updates/)).toBeHidden()
  await page.getByRole('button', { name: 'Check for updates' }).click()
  await expect(page.getByText(/couldn’t look for updates/)).toBeVisible()
})
