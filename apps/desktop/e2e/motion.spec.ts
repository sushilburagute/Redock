import { expect, test, type Locator, type Page } from '@playwright/test'
import { open } from './open'

test.setTimeout(120_000)

/** Where something is and how visible it is, once a frame, from the press that changes it. */
async function watch(page: Page, selector: string, act: () => Promise<unknown>) {
  await page.evaluate((what) => {
    const seen: { x: number; y: number; width: number; opacity: number }[] = []
    Object.assign(window, { seen })
    const look = () => {
      const one = document.querySelector(what)
      if (one) {
        const { x, y, width } = one.getBoundingClientRect()
        seen.push({ x, y, width, opacity: Number(getComputedStyle(one).opacity) })
      }
      if (seen.length < 400) requestAnimationFrame(look)
    }
    requestAnimationFrame(look)
  }, selector)
  await act()
  await page.waitForTimeout(450)
  return page.evaluate(() => (window as unknown as { seen: { x: number; y: number; width: number; opacity: number }[] }).seen.splice(0))
}
const spread = (values: number[]) => Math.max(...values) - Math.min(...values)
const names = (one: Locator) => one.evaluate((element) => getComputedStyle(element).animationName)

/** Makes a small change to review, and takes it away again at the end. */
async function withReview(page: Page, then: () => Promise<void>) {
  await open(page, 'library')
  await page.getByRole('searchbox').fill('barometer')
  await page.getByRole('option', { name: /Barometer/ }).first().locator('[data-tick]').click()
  await page.getByRole('button', { name: 'Edit tags' }).click()
  await page.getByRole('dialog').getByLabel('Genre', { exact: true }).fill('Motion test')
  await then()
}
const SHEET = '[role=dialog][class*=sheet]'
async function openSheet(page: Page) {
  return watch(page, SHEET, async () => {
    await page.getByRole('button', { name: 'Review changes' }).click()
    await expect(page.locator(SHEET)).toBeVisible({ timeout: 20_000 })
  })
}
async function forget(page: Page) {
  await page.getByRole('button', { name: 'Delete from Changes' }).click()
  await expect(page.locator(SHEET)).toHaveCount(0)
}

test('the review sheet slides in from the right, and leaves the same way', async ({ page }) => {
  await withReview(page, async () => {
    const coming = await openSheet(page)
    expect(spread(coming.map(({ x }) => x))).toBeGreaterThan(200)
    const going = await watch(page, SHEET, () => forget(page))
    expect(spread(going.map(({ x }) => x))).toBeGreaterThan(200)
    // It still said what it was about while it left.
    await expect(page.getByText('Deleted from Changes')).toBeVisible()
  })
})

test('with less movement, things fade and stay where they are', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await withReview(page, async () => {
    const coming = await openSheet(page)
    expect(spread(coming.map(({ x }) => x))).toBe(0)
    expect(Math.min(...coming.map(({ opacity }) => opacity))).toBeLessThan(0.9)
    await forget(page)
  })
  await page.route('**/api/v1/tracks', () => undefined)
  await page.reload()
  await expect(page.getByText('Loading your songs')).toBeVisible()
  await expect(page.locator('.animate-sweep').first()).toHaveCSS('visibility', 'hidden')
  await page.unrouteAll({ behavior: 'ignoreErrors' })
})

test('a dialog fades away after it closes, without getting in the way', async ({ page }) => {
  await open(page, 'playlists')
  await page.getByRole('button', { name: 'New playlist' }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.getByRole('button', { name: 'Cancel' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.locator('body > [inert]')).toHaveCount(0)
})

test('menus grow from what opened them, and the keyboard opens them at once', async ({ page }) => {
  await open(page)
  const box = page.getByRole('combobox', { name: 'Which songs to show' })
  const menu = page.getByRole('listbox').filter({ has: page.getByRole('option', { name: 'All songs' }) })
  await box.click()
  expect(await names(menu)).toBe('pop')
  expect(await menu.evaluate((one) => getComputedStyle(one).transformOrigin)).toMatch(/ 0px( |$)/)
  await page.keyboard.press('Escape')
  await expect(menu).toHaveCount(0)
  await box.press('Enter')
  await expect(menu).toBeVisible()
  expect(await names(menu)).toBe('none')
})

test('only the first tooltip in a row is animated', async ({ page }) => {
  await open(page)
  await page.keyboard.press('Control+b')
  await expect(page.getByRole('button', { name: 'Expand sidebar' })).toBeVisible()
  const nav = page.getByRole('navigation', { name: 'Main' })
  // The one that is seen, not the copy for screen readers inside it.
  const tip = page.locator('[data-radix-popper-content-wrapper] > [data-state]')
  await nav.getByRole('button', { name: 'Playlists' }).hover()
  await expect(tip).toHaveAttribute('data-state', 'delayed-open')
  expect(await names(tip)).toBe('pop')
  const next = await nav.getByRole('button', { name: 'Videos' }).boundingBox()
  if (next) await page.mouse.move(next.x + 10, next.y + 15, { steps: 6 })
  await expect(tip).toHaveAttribute('data-state', 'instant-open')
  expect(await names(tip)).toBe('none')
})

test('a button gives a little when it’s pressed', async ({ page }) => {
  await open(page, 'coverflow')
  const button = page.getByRole('button', { name: 'See as a list' })
  const before = (await button.boundingBox())?.width ?? 0
  await button.hover()
  await page.mouse.down()
  await expect.poll(async () => ((await button.boundingBox())?.width ?? 0) / before).toBeCloseTo(0.97, 2)
  await page.mouse.move(0, 0)
  await page.mouse.up()
})

test('a slide comes from the side it’s on, and the arrow keys change it at once', async ({ page }) => {
  await open(page, 'settings/about')
  await page.getByRole('button', { name: 'Show the introduction' }).click()
  const slide = page.getByRole('group', { name: /of 4$/ })
  await page.getByRole('button', { name: 'Next' }).click()
  expect(await names(slide)).toBe('step')
  expect(await slide.evaluate((one) => one.style.getPropertyValue('--step'))).toBe('24px')
  await page.getByRole('button', { name: 'Back' }).click()
  expect(await slide.evaluate((one) => one.style.getPropertyValue('--step'))).toBe('-24px')
  await page.keyboard.press('ArrowRight')
  expect(await names(slide)).toBe('none')
  await page.getByRole('button', { name: 'Skip' }).click()
})
