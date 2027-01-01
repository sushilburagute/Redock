import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { expect, test, type Page } from '@playwright/test'

/** The first run reads 5,000 songs, so wait until every one is there. */
async function open(page: Page, route = 'library') {
  await page.goto(`/#${route}`)
  await expect(page.getByRole('button', { name: /songs match/ })).toBeVisible({ timeout: 90_000 })
}

test.setTimeout(120_000)

test('finding and choosing songs works from the keyboard alone', async ({ page }) => {
  await open(page)
  await expect(page.getByRole('searchbox')).toBeVisible()
  await page.keyboard.press('Control+f')
  await page.keyboard.type('glass weather')
  await expect(page.getByRole('status').first()).toHaveText('6 songs')
  const artists = page.getByRole('listbox', { name: 'Artists' })
  await artists.focus()
  await page.keyboard.press('ArrowDown')
  await expect(artists.getByRole('option', { selected: true })).toContainText('Nadia Okafor')
  await page.keyboard.press('ArrowRight')
  await page.keyboard.press('ArrowDown')
  await expect(page.getByRole('heading', { name: 'Glass Weather' })).toBeVisible()
  await page.keyboard.press('ArrowRight')
  await page.keyboard.press('ArrowDown')
  await expect(page.getByRole('listbox', { name: /Songs on/ }).getByRole('option', { selected: true })).toContainText('Barometer')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('region', { name: 'Now playing' })).toContainText('Barometer')
})

test('5,000 songs scroll without dropping below 30 frames a second', async ({ page }) => {
  await open(page)
  const list = page.getByRole('listbox', { name: 'Songs' })
  await expect(list.getByRole('option').first()).toBeVisible()
  const slowest = await list.evaluate(async (element) => {
    const gaps: number[] = []
    let last = performance.now()
    for (let frame = 0; frame < 120; frame++) {
      element.scrollTop += 900
      await new Promise(requestAnimationFrame)
      const now = performance.now()
      gaps.push(now - last)
      last = now
    }
    return gaps.sort((a, b) => b - a)[Math.floor(gaps.length * 0.05)] ?? 0
  })
  expect(slowest).toBeLessThan(33)
  expect(await list.getByRole('option').count()).toBeLessThan(80)
})

test('a search with no results offers a way back', async ({ page }) => {
  await open(page)
  await page.getByRole('searchbox').fill('zzzz')
  await page.getByRole('button', { name: 'Show all songs' }).click()
  await expect(page.getByRole('listbox', { name: 'Songs' })).toBeVisible()
})

test('the iPod page shows each kind of difference', async ({ page }) => {
  await open(page, 'ipod')
  for (const name of [/Only on the iPod/, /Only in your library/, /Everything/]) {
    await page.getByRole('tab', { name }).click()
    await expect(page.getByRole('option').first()).toBeVisible()
  }
  await page.getByRole('tab', { name: /Different tags/ }).click()
  await expect(page.getByRole('cell', { name: 'Empty' }).first()).toBeVisible()
})

test('duplicates, tag problems and Claude’s details load', async ({ page }) => {
  await open(page, 'duplicates')
  await expect(page.getByRole('button', { name: /^Play / }).first()).toBeVisible()
  await page.getByRole('button', { name: 'Tag problems' }).click()
  await page.getByRole('button', { name: /No artwork/ }).click()
  await expect(page.getByRole('option').first()).toBeVisible()
  await page.getByRole('button', { name: 'Connect Claude' }).click()
  await expect(page.getByLabel('Address', { exact: true })).toHaveText(/127\.0\.0\.1:\d+\/mcp/)
  await expect(page.getByLabel('Authorization header', { exact: true })).toContainText('••••')
})

test('a folder that isn’t there is explained', async ({ page }) => {
  await open(page, 'settings')
  await page.getByLabel('Music folder').fill('C:\\does\\not\\exist')
  await page.getByRole('button', { name: 'Choose another folder' }).click()
  await expect(page.getByRole('alert')).toContainText('doesn’t exist'.replace('’', "'"))
})

test('a tag edit is reviewed, approved and undone', async ({ page }) => {
  await open(page)
  await page.getByRole('searchbox').fill('petrichor')
  const row = page.getByRole('option', { name: /Petrichor/ })
  await row.click()
  await page.getByRole('button', { name: 'Edit tags' }).click()
  const editor = page.getByRole('dialog')
  await expect(editor.getByRole('button', { name: 'Review changes' })).toBeDisabled()
  await editor.getByLabel('Artist', { exact: true }).fill('Someone Else')
  await editor.getByRole('button', { name: 'Review changes' }).click()

  await expect(page.getByRole('heading', { name: 'Change artist of “Petrichor”' })).toBeVisible()
  await expect(page.getByRole('cell', { name: 'Someone Else' })).toBeVisible()
  await expect(page.getByText('Nothing has changed yet.')).toBeVisible()
  const tick = page.getByRole('checkbox', { name: 'Petrichor' })
  await tick.uncheck()
  await expect(page.getByRole('button', { name: 'Approve 0 songs' })).toBeDisabled()
  await tick.check()
  await page.getByRole('button', { name: 'Approve 1 song' }).click()
  await expect(page.getByText('Everything here was changed and checked.')).toBeVisible({ timeout: 30_000 })

  await page.getByRole('button', { name: 'Undo', exact: true }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Undo 1 song' }).click()
  await expect(page.getByText('Everything was put back as it was.')).toBeVisible({ timeout: 30_000 })
  await page.getByRole('button', { name: 'Library', exact: true }).click()
  await page.getByRole('searchbox').fill('petrichor nadia')
  await expect(page.getByRole('option', { name: /Petrichor/ })).toBeVisible()
})

test('the iPod is backed up from its own page', async ({ page }) => {
  await open(page, 'ipod')
  await page.getByRole('tab', { name: 'Backups' }).click()
  await page.getByLabel('Backup folder').fill(mkdtempSync(join(tmpdir(), 'redock-backup-')))
  await page.getByRole('button', { name: /(Choose backup|Change) folder/ }).click()
  await page.getByRole('button', { name: 'Back up now' }).click()
  await expect(page.getByText(/Backed up [\d,]+ songs/)).toBeVisible({ timeout: 30_000 })
  await page.getByRole('button', { name: /^Restore the backup/ }).first().click()
  await expect(page.getByRole('dialog')).toContainText('Redock backs up the iPod as it is now first')
  await page.getByRole('button', { name: 'Cancel' }).click()
})

test('a playlist is made from chosen songs, reordered and deleted', async ({ page }) => {
  await open(page)
  await page.getByRole('searchbox').fill('glass weather')
  await expect(page.getByRole('status').first()).toHaveText('6 songs')
  const songs = page.getByRole('listbox', { name: /^Songs/ })
  await songs.focus()
  await page.keyboard.press('ArrowDown')
  await page.keyboard.press('Shift+ArrowDown')
  await page.keyboard.press('Shift+ArrowDown')
  await page.getByLabel('Add the chosen songs to a playlist').selectOption('new')
  const name = `Weather ${Date.now()}`
  await page.getByRole('dialog').getByLabel('Name').fill(name)
  await page.getByRole('button', { name: 'Make playlist' }).click()
  await expect(page.getByText(`Added 3 songs to ${name}`)).toBeVisible()

  await page.getByRole('button', { name: 'Playlists' }).click()
  await page.getByRole('navigation', { name: 'Playlists' }).getByRole('button', { name }).click()
  const list = page.getByRole('listbox', { name: new RegExp(`Songs in ${name}`) })
  await expect(list.getByRole('option')).toHaveCount(3)
  const first = await list.getByRole('option').nth(0).innerText()
  await list.focus()
  await page.keyboard.press('Alt+ArrowDown')
  await page.getByRole('button', { name: 'Save playlist' }).click()
  await expect(page.getByRole('button', { name: 'Save playlist' })).toBeHidden({ timeout: 20_000 })
  await expect(list.getByRole('option').nth(1)).toContainText(first.split('\n')[1] ?? '')
  await expect(page.getByText('On the iPod.')).toBeVisible({ timeout: 20_000 })

  await page.getByRole('button', { name: 'Delete', exact: true }).click()
  await page.getByRole('button', { name: 'Delete playlist' }).click()
  await expect(page.getByRole('navigation', { name: 'Playlists' }).getByRole('button', { name })).toBeHidden({ timeout: 20_000 })
})

test('a duplicate is removed and brought back', async ({ page }) => {
  await open(page, 'duplicates')
  await page.getByRole('radio').nth(1).click()
  await page.getByRole('button', { name: 'Review removal' }).first().click()
  await expect(page.getByRole('heading', { name: 'Remove 1 duplicate' })).toBeVisible()
  await page.getByRole('button', { name: /^Approve/ }).click()
  await page.getByRole('dialog').getByRole('button', { name: /^Approve/ }).click()
  await expect(page.getByText('Everything here was changed and checked.')).toBeVisible({ timeout: 30_000 })
  await page.getByRole('button', { name: 'Undo', exact: true }).click()
  await page.getByRole('dialog').getByRole('button', { name: /^Undo/ }).click()
  await expect(page.getByText('Everything was put back as it was.')).toBeVisible({ timeout: 30_000 })
})

test('one name for a split soundtrack is proposed, and can be rejected', async ({ page }) => {
  await open(page, 'tags')
  const composer = page.getByRole('radio', { name: /Composer/ }).first()
  await composer.click()
  await page.getByRole('button', { name: 'Review', exact: true }).first().click()
  await expect(page.getByRole('heading', { name: /^File .* under / })).toBeVisible()
  await page.getByRole('button', { name: 'Reject' }).click()
  await expect(page.getByText('Nothing was changed.')).toBeVisible()
})

test('tag rules are previewed before they are used', async ({ page }) => {
  await open(page, 'settings')
  await expect(page.getByText(/songs? would change/)).toBeVisible({ timeout: 15_000 })
  await expect(page.getByRole('checkbox', { name: /MusicBrainz/ })).not.toBeChecked()
})
