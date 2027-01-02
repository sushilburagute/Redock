import { expect, type Page } from '@playwright/test'

/** The first run reads 5,000 songs, so wait until every one is there. */
export async function open(page: Page, route = 'library') {
  await page.goto(`/#${route}`)
  await expect(page.getByRole('button', { name: /songs match/ })).toBeVisible({ timeout: 90_000 })
}
