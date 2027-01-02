import { mkdtempSync, readdirSync, readFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { expect, test } from '@playwright/test'
import { open } from './open'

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

test('duplicates, tag problems and the assistants’ details load', async ({ page }) => {
  await open(page, 'duplicates')
  await expect(page.getByRole('button', { name: /^Play / }).first()).toBeVisible()
  await page.getByRole('button', { name: 'Tag problems' }).click()
  await page.getByRole('button', { name: /No artwork/ }).click()
  await expect(page.getByRole('option').first()).toBeVisible()
  await page.getByRole('button', { name: 'Connect an assistant' }).click()
  await expect(page.getByLabel('Address', { exact: true })).toHaveText(/127\.0\.0\.1:\d+\/mcp/)
  await expect(page.getByLabel('Header value', { exact: true })).toContainText('Bearer ••••')
  await page.getByRole('tab', { name: 'Claude Code' }).click()
  await expect(page.getByLabel('Command', { exact: true })).toHaveText(/^claude mcp add .*\/mcp --header "Authorization: Bearer •+"$/)
  await page.getByRole('tab', { name: 'Codex' }).click()
  await expect(page.getByLabel('Lines', { exact: true })).toContainText('[mcp_servers.redock]')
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
  await row.locator('[data-tick]').click()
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
  // All of it happened beside the library, which is still there.
  await page.getByRole('button', { name: 'Close', exact: true }).click()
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
  await page.getByRole('button', { name: 'Add the chosen songs to a playlist' }).click()
  await page.getByRole('menuitem', { name: 'New playlist…' }).click()
  const name = `Weather ${Date.now()}`
  await page.getByRole('dialog').getByLabel('Name').fill(name)
  await page.getByRole('button', { name: 'Make playlist' }).click()
  await expect(page.getByText(`Added 3 songs to ${name}`)).toBeVisible({ timeout: 20_000 })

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
  // Identical copies come marked. Ones that only share a title don't.
  await expect(page.getByRole('button', { name: /^Remove \d+ songs$/ })).toBeEnabled()
  await page.getByRole('tab', { name: /Same title only/ }).click()
  await expect(page.getByRole('button', { name: 'Remove 0 songs' })).toBeDisabled()
  const group = page.getByRole('tabpanel').getByRole('listitem').first()
  await group.getByRole('button', { name: 'Remove', exact: true }).first().click()
  await expect(group).toContainText('Removes 1 of')
  await page.getByRole('button', { name: 'Remove 1 song' }).click()
  const sure = page.getByRole('dialog')
  await expect(sure.getByRole('list', { name: 'What stays and what goes' })).toContainText('Keep')
  await sure.getByRole('button', { name: 'Remove 1 song' }).click()
  await expect(page.getByText('Removing 1 song. You can undo it in Changes.')).toBeVisible({ timeout: 20_000 })
  await page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name: /^Changes/ }).click()
  await page.getByRole('navigation', { name: 'Changes' }).getByRole('button', { name: /^Remove 1 duplicate/ }).first().click()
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
  await expect(page.getByRole('heading', { name: /^File .* under / })).toBeVisible({ timeout: 30_000 })
  await page.getByRole('button', { name: 'Reject', exact: true }).click()
  await expect(page.getByText('Nothing was changed.')).toBeVisible()
})

test('tag rules are previewed before they are used', async ({ page }) => {
  await open(page, 'settings/tags')
  await expect(page.getByText(/songs? would change/)).toBeVisible({ timeout: 15_000 })
  await page.getByRole('button', { name: 'Online lookup' }).click()
  await expect(page.getByRole('checkbox', { name: /MusicBrainz/ })).not.toBeChecked()
})

test('the sidebar collapses from the keyboard, and stays that way', async ({ page }) => {
  await open(page)
  await expect(page.getByRole('button', { name: 'Collapse sidebar' })).toBeVisible()
  await page.keyboard.press('Control+b')
  await expect(page.getByRole('button', { name: 'Expand sidebar' })).toBeVisible()
  await page.reload()
  await expect(page.getByRole('button', { name: 'Expand sidebar' })).toBeVisible()
  await page.getByRole('button', { name: 'Duplicates', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Duplicates', level: 1 })).toBeVisible()
})

test('the theme follows Windows until one is chosen', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'light' })
  await open(page, 'settings/appearance')
  await expect(page.locator('html')).toHaveClass('light')
  await page.emulateMedia({ colorScheme: 'dark' })
  await expect(page.locator('html')).toHaveClass('dark')
  await page.getByText('Light', { exact: true }).click()
  await expect(page.locator('html')).toHaveClass('light')
  await page.reload()
  await expect(page.locator('html')).toHaveClass('light')
})

test('a theme and an accent can be chosen, and are kept', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark' })
  await open(page, 'settings/appearance')
  const canvas = () => page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--bg-canvas'))
  await page.getByText('Dracula', { exact: true }).click()
  expect(await canvas()).toBe('#21222c')
  await page.getByText('Light', { exact: true }).click()
  expect(await canvas()).toBe('#f3eedb')
  await page.getByText('Teal', { exact: true }).click()
  await page.reload()
  await expect(page.getByRole('radio', { name: 'Dracula' })).toBeChecked()
  await expect(page.getByRole('radio', { name: 'Teal' })).toBeChecked()
  expect(await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--accent'))).toBe('#05837e')
})

test('the player takes its colour from the cover, unless that is turned off', async ({ page }) => {
  await open(page)
  await page.getByRole('tab', { name: 'Songs' }).click()
  await page.getByRole('searchbox').fill('glass weather')
  await page.getByRole('listbox', { name: 'Songs' }).getByRole('option').first().click()
  const colored = page.getByRole('region', { name: 'Now playing' }).locator('[style*="--cover-color"]')
  await expect(colored).toHaveCount(1)
  await page.goto('/#settings/appearance')
  await page.getByLabel(/Use colors from album covers/).uncheck()
  await expect(colored).toHaveCount(0)
})

test('someone new sees the introduction once, then chooses a folder', async ({ page }) => {
  await page.route('**/status', async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), library: null } })
  })
  await page.goto('/')
  const next = page.getByRole('button', { name: 'Next' })
  await expect(page.getByRole('heading', { name: 'See your music and your iPod side by side' })).toBeVisible({ timeout: 90_000 })
  await next.focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: 'Nothing changes until you approve it' })).toBeVisible()
  await expect(next).toBeFocused()
  await page.keyboard.press('ArrowRight')
  await page.keyboard.press('ArrowRight')
  await page.getByRole('button', { name: 'Choose your music folder' }).click()
  await expect(page.getByRole('heading', { name: 'Where do you keep your music?' })).toBeVisible()
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Where do you keep your music?' })).toBeVisible()
  await page.unrouteAll({ behavior: 'ignoreErrors' })
})

test('the introduction can be seen again from Settings, and skipped', async ({ page }) => {
  await open(page, 'settings')
  await page.getByRole('navigation', { name: 'Settings' }).getByRole('button', { name: 'About' }).click()
  await page.getByRole('button', { name: 'Show the introduction' }).click()
  await expect(page.getByRole('heading', { name: 'See your music and your iPod side by side' })).toBeVisible()
  await page.getByRole('button', { name: 'Skip' }).click()
  await expect(page.getByRole('heading', { name: 'Settings', level: 1 })).toBeVisible()
})

test('Redock opens to Cover Flow, where a cover turns over to play its songs', async ({ page }) => {
  await page.goto('/')
  const albums = page.getByRole('listbox', { name: 'Albums' })
  await expect(albums).toBeVisible({ timeout: 90_000 })
  const middle = albums.getByRole('option', { selected: true })
  const first = await middle.getAttribute('aria-label')
  await albums.focus()
  await page.keyboard.press('ArrowRight')
  await page.keyboard.press('ArrowRight')
  await expect(middle).toHaveAttribute('aria-posinset', '3')
  expect(await middle.getAttribute('aria-label')).not.toBe(first)
  await page.keyboard.press('Enter')
  const songs = page.getByRole('list', { name: /^Songs on/ })
  await expect(songs).toBeVisible()
  const title = (await songs.getByRole('button').first().locator('span[title]').getAttribute('title')) ?? ''
  await songs.getByRole('button').first().click()
  await expect(page.getByRole('region', { name: 'Now playing' })).toContainText(title)
  await page.keyboard.press('Escape')
  await expect(songs).toBeHidden()
  await expect(albums).toBeFocused()
})

test('Cover Flow stays smooth all the way through the library', async ({ page }) => {
  await open(page, 'coverflow')
  const albums = page.getByRole('listbox', { name: 'Albums' })
  await albums.hover()
  const gaps = albums.evaluate(async () => {
    const found: number[] = []
    let last = performance.now()
    while (found.length < 150) {
      await new Promise(requestAnimationFrame)
      const now = performance.now()
      found.push(now - last)
      last = now
    }
    return found.sort((a, b) => b - a)
  })
  for (let turn = 0; turn < 40; turn++) await page.mouse.wheel(0, 240)
  const slowest = (await gaps)[7] ?? 0
  expect(slowest).toBeLessThan(33)
  expect(await albums.getByRole('option').count()).toBeLessThan(25)
  await expect(albums.getByRole('option', { selected: true })).not.toHaveAttribute('aria-posinset', '1')
})

test('the sidebar’s icons stay where they are as it opens and closes', async ({ page }) => {
  await open(page)
  const icons = page.getByRole('navigation', { name: 'Main' }).locator('svg')
  const places = () => icons.evaluateAll((all) => all.map((icon) => { const { x, y } = icon.getBoundingClientRect(); return `${x},${y}` }))
  const before = await places()
  await page.keyboard.press('Control+b')
  await page.waitForTimeout(300)
  expect(await places()).toEqual(before)
})

test('a playlist file is imported, and more songs are added to it in one go', async ({ page }) => {
  await open(page, 'playlists')
  const name = `Imported ${Date.now()}`
  await page.getByLabel('Import a playlist file').setInputFiles({
    name: `${name}.csv`,
    mimeType: 'text/csv',
    buffer: Buffer.from('Track Name,Artist Name(s)\nBarometer,Nadia Okafor\nCold Front,Nadia Okafor\nNot Here,Nobody\n'),
  })
  const found = page.getByRole('dialog')
  await expect(found).toContainText('You have 2 of 3 songs.')
  await found.getByRole('button', { name: 'Import 2 songs' }).click()
  await expect(page.getByRole('heading', { name, exact: true })).toBeVisible({ timeout: 20_000 })
  await page.getByRole('button', { name: 'Add songs' }).click()
  const picker = page.getByRole('dialog')
  await picker.getByRole('searchbox').fill('isobar')
  await picker.getByRole('option', { name: /Isobar/ }).click()
  await picker.getByRole('searchbox').fill('dew point')
  await picker.getByRole('option', { name: /Dew Point/ }).click()
  await picker.getByRole('button', { name: 'Add 2 songs' }).click()
  const list = page.getByRole('listbox', { name: new RegExp(`Songs in ${name}`) })
  await expect(list.getByRole('option')).toHaveCount(4)
  await page.getByRole('button', { name: 'Save playlist' }).click()
  await expect(page.getByRole('button', { name: 'Save playlist' })).toBeHidden({ timeout: 20_000 })
  await page.getByRole('button', { name: 'Delete', exact: true }).click()
  await page.getByRole('button', { name: 'Delete playlist' }).click()
})

test('analytics and the iPod overview add up', async ({ page }) => {
  await open(page, 'analytics')
  await expect(page.getByRole('region', { name: 'Top songs' }).getByRole('listitem')).toHaveCount(8, { timeout: 20_000 })
  await page.getByRole('button', { name: 'iPod', exact: true }).click()
  await expect(page.getByRole('region', { name: 'Your iPod' })).toContainText('Connected')
  await expect(page.getByRole('img', { name: /^Space on the iPod: Music/ })).toBeVisible()
  await page.getByRole('region', { name: 'In step with your library' }).getByRole('button', { name: /Only in your library/ }).click()
  await expect(page.getByRole('tab', { name: /Only in your library/ })).toHaveAttribute('aria-selected', 'true')
})

test('analytics describes the music even when nothing has been played', async ({ page }) => {
  await page.route('**/api/v1/tracks', async (route) => {
    const response = await route.fetch()
    const { songs } = (await response.json()) as { songs: object[] }
    await route.fulfill({ response, json: { songs: songs.map((song) => ({ ...song, plays: 0, skips: 0, last_played: 0 })) } })
  })
  await open(page, 'analytics')
  await expect(page.getByRole('region', { name: 'What you play' })).toContainText('hasn’t counted any plays yet')
  const genres = page.getByRole('region', { name: 'Genres', exact: true })
  await expect(genres.getByRole('table')).toBeVisible()
  await genres.getByRole('button', { name: 'Bar chart' }).click()
  await expect(genres.getByRole('list')).toBeVisible()
  await expect(genres.getByRole('table')).toHaveCount(0)
})

test('one click plays a song, and once one is ticked a click ticks instead', async ({ page }) => {
  await open(page)
  await page.getByRole('tab', { name: 'Songs' }).click()
  await page.getByRole('searchbox').fill('glass weather')
  const songs = page.getByRole('listbox', { name: 'Songs' })
  const playing = page.getByRole('region', { name: 'Now playing' })
  await songs.getByRole('option', { name: /Isobar/ }).getByText('Isobar').click()
  await expect(playing).toContainText('Nadia Okafor')
  await expect(songs.getByRole('option', { selected: true })).toHaveCount(0)
  await songs.getByRole('option', { name: /Barometer/ }).locator('[data-tick]').click()
  await songs.getByRole('option', { name: /Petrichor/ }).getByText('Petrichor').click()
  await expect(songs.getByRole('option', { selected: true })).toHaveCount(2)
  await expect(page.getByText('2 songs ticked')).toBeVisible()
  await songs.press('Escape')
  await expect(songs.getByRole('option', { selected: true })).toHaveCount(0)
})

test('each way of seeing the library works, and a menu leads between them', async ({ page }) => {
  await open(page)
  await page.getByRole('tab', { name: 'Newly added' }).click()
  await expect(page.getByRole('list', { name: 'Newly added albums' }).getByRole('button', { name: 'Glass Weather by Nadia Okafor', exact: true })).toBeVisible()
  await page.getByRole('tab', { name: 'Albums' }).click()
  await page.getByRole('searchbox').fill('glass weather')
  const album = page.getByRole('list', { name: 'Albums' }).getByRole('button', { name: 'Glass Weather by Nadia Okafor', exact: true })
  await album.click()
  await expect(page.getByRole('listbox', { name: 'Songs on Glass Weather' }).getByRole('option')).toHaveCount(6)
  await page.getByRole('button', { name: 'All albums' }).click()
  await album.click({ button: 'right' })
  await page.getByRole('menuitem', { name: 'Go to artist' }).click()
  await expect(page.getByRole('region', { name: 'Nadia Okafor' })).toContainText('1 album')
  const row = page.getByRole('listbox', { name: 'Songs by Nadia Okafor' }).getByRole('option').first()
  await row.hover()
  await row.getByRole('button', { name: /^Options for/ }).click()
  await page.getByRole('menuitem', { name: 'Edit tags' }).click()
  await expect(page.getByRole('dialog')).toContainText('You’ll see every change before it happens.')
  await page.keyboard.press('Escape')
  await page.getByRole('tab', { name: 'Browse' }).click()
})

test('the volume is kept, and pointing at the summary tells more', async ({ page }) => {
  await open(page)
  const volume = page.getByRole('slider', { name: 'Volume' })
  await volume.fill('0.4')
  await page.getByRole('button', { name: 'Mute' }).click()
  await expect(volume).toHaveValue('0')
  await page.getByRole('button', { name: 'Turn the sound on' }).click()
  await page.reload()
  await expect(page.getByRole('slider', { name: 'Volume' })).toHaveValue('0.4')
  await page.getByRole('button', { name: /songs match/ }).hover()
  await expect(page.getByText('Changes to review')).toBeVisible()
})

test('the equalizer changes the sound that is playing, and is kept', async ({ page }) => {
  // Notes every filter the page makes, since what reaches the speakers can't be seen.
  await page.addInitScript(() => {
    const made: BiquadFilterNode[] = []
    const Real = window.BiquadFilterNode
    window.BiquadFilterNode = class extends Real { constructor(...args: ConstructorParameters<typeof Real>) { super(...args); made.push(this) } }
    Object.assign(window, { heard: () => made.map((filter) => Math.round(filter.gain.value)) })
  })
  const heard = () => page.evaluate(() => (window as unknown as { heard: () => number[] }).heard())
  await open(page)
  await page.getByRole('searchbox').fill('barometer')
  await page.getByRole('option', { name: /Barometer/ }).first().dblclick()
  await expect.poll(heard).toEqual(Array(10).fill(0))
  await page.getByRole('button', { name: 'Equalizer, off' }).click()
  await page.getByRole('combobox', { name: 'Preset' }).click()
  await page.getByRole('option', { name: 'More bass' }).click()
  await expect.poll(heard).toEqual([6, 5, 4, 2, 0, 0, 0, 0, 0, 0])
  const lowest = page.getByRole('slider', { name: '31 hertz' })
  await lowest.focus()
  await page.keyboard.press('ArrowDown')
  await expect(lowest).toHaveValue('5.5')
  await expect(page.getByRole('combobox', { name: 'Preset' })).toHaveText('Your own')
  await page.getByRole('checkbox', { name: 'Equalizer' }).uncheck()
  await expect.poll(heard).toEqual(Array(10).fill(0))
  await page.getByRole('checkbox', { name: 'Equalizer' }).check()
  await page.reload()
  await page.getByRole('button', { name: 'Equalizer, on' }).click()
  await expect(lowest).toHaveValue('5.5')
})

test('videos are described, converted and put on the iPod, then taken off', async ({ page }) => {
  await open(page, 'videos')
  const row = page.getByRole('row', { name: /Night Shift/ })
  await expect(row).toContainText('Signal Hill, season 1, episode 2', { timeout: 30_000 })
  await expect(page.getByRole('row', { name: /Red Door/ })).toContainText('Ready as it is')
  await expect(page.getByRole('button', { name: 'Review 0 videos' })).toBeDisabled()
  await row.getByRole('button', { name: /^Edit details/ }).click()
  await page.getByLabel('Title', { exact: true }).fill('The Night Shift')
  await page.getByLabel('Show', { exact: true }).fill('')
  await expect(page.getByRole('button', { name: 'Save' })).toBeDisabled()
  await page.getByLabel('Show', { exact: true }).fill('Signal Hill')
  await page.getByRole('button', { name: 'Save' }).click()
  await page.getByRole('checkbox', { name: 'The Night Shift' }).check()
  await page.getByRole('checkbox', { name: 'Red Door' }).check()
  await page.getByRole('button', { name: 'Review 2 videos' }).click()
  await expect(page.getByRole('cell', { name: /A TV show on the iPod, about/ })).toBeVisible()
  await page.getByRole('button', { name: 'Approve 2 videos' }).click()
  await expect(page.getByText('Everything here was changed and checked.')).toBeVisible({ timeout: 60_000 })
  await page.getByRole('button', { name: 'Close', exact: true }).click()
  await page.getByRole('tab', { name: /^On the iPod/ }).click()
  await expect(page.getByRole('row', { name: /The Night Shift/ })).toBeVisible()
  await page.getByRole('tab', { name: /Problems/ }).click()
  await expect(page.getByRole('row', { name: /Half a download/ })).toBeVisible()

  await page.goto('/#changes')
  await page.getByRole('button', { name: /Put 2 videos on the iPod/ }).first().click()
  await page.getByRole('button', { name: 'Undo', exact: true }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Undo 2 videos' }).click()
  await expect(page.getByText('Everything was put back as it was.')).toBeVisible({ timeout: 30_000 })
})

test('an interrupted change is announced everywhere, with steps that go away', async ({ page }) => {
  // The made-up iPod never fails, so the service's own answers are changed on their way here.
  let steps = ['Connect your iPod with its cable, and wait until Redock shows it.', 'Choose Continue to finish, or Undo to take it all back.']
  let id = 0
  await page.route(/\/api\/v1\/batches(\/\d+)?$/, async (route) => {
    const response = await route.fetch()
    const body = await response.json()
    for (const batch of body.batches ?? [body]) if (batch.id === id) Object.assign(batch, { status: 'needs_recovery', message: 'Redock stopped in the middle of this.', ...(batch.contents && { steps }) })
    await route.fulfill({ response, json: body })
  })
  await open(page)
  // A change of its own, to a song no other test touches, so that it can't get in their way.
  const service = { headers: { Authorization: 'Bearer playwright-only-interface-token' } }
  const base = 'http://127.0.0.1:47611/api/v1'
  const { songs } = await (await page.request.get(`${base}/tracks`, service)).json()
  const song = songs.findLast((one: { in_library: boolean; problem: string | null }) => one.in_library && !one.problem)
  const made = await page.request.post(`${base}/batches/edits`, { ...service, data: { title: 'A change cut short', song_ids: [song.id], changes: { genre: 'Cut short' } } })
  id = (await made.json()).id
  await page.goto('/#settings/logs')
  await page.reload()
  await expect(page.getByText('was interrupted. Nothing more happens until you decide.')).toBeVisible({ timeout: 30_000 })
  await page.getByRole('button', { name: 'See what to do' }).click()
  const next = page.getByRole('region', { name: 'What to do next' })
  await expect(next.getByRole('listitem')).toHaveCount(2)
  await expect(page.getByRole('button', { name: 'Continue', exact: true })).toBeEnabled()
  steps = steps.slice(1)
  await expect(next.getByRole('listitem')).toHaveCount(0)
  await expect(next).toContainText('Choose Continue')
  await page.unrouteAll({ behavior: 'ignoreErrors' })
  await page.request.delete(`${base}/batches/${id}`, service)
})

test('a support file is saved where the owner says', async ({ page }) => {
  await open(page, 'settings/logs')
  const folder = mkdtempSync(join(tmpdir(), 'redock-support-'))
  await page.getByLabel('Folder for the support file').fill(join(folder, 'nowhere'))
  await page.getByRole('button', { name: 'Save a support file' }).click()
  await expect(page.getByRole('alert')).toContainText("doesn't exist")
  await page.getByLabel('Folder for the support file').fill(folder)
  await page.getByRole('button', { name: 'Save a support file' }).click()
  await expect(page.getByText(/^Saved as /)).toBeVisible()
  const [name] = readdirSync(folder)
  expect(readFileSync(join(folder, name ?? ''), 'utf8')).toContain('--- Log ---')
})

test('a sync is previewed, says whether it fits, and can be deleted', async ({ page }) => {
  await open(page, 'ipod')
  await page.getByRole('button', { name: 'Review a sync' }).click()
  const preview = page.getByRole('region', { name: 'Sync preview' })
  await expect(preview).toContainText('It fits.', { timeout: 20_000 })
  await preview.getByRole('button', { name: /^Remove/ }).click()
  await expect(page.getByRole('cell', { name: 'Only on the iPod' }).first()).toBeVisible()
  await page.getByRole('button', { name: 'Delete from Changes' }).click()
  await expect(page.getByText('Deleted from Changes')).toBeVisible()
  await expect(preview).toBeHidden()
  await expect(page.getByRole('region', { name: 'Your iPod' })).toBeVisible()
})

test('a song is removed from the library from its own menu, after a review', async ({ page }) => {
  await open(page)
  await page.getByRole('searchbox').fill('clearing late')
  await page.getByRole('option', { name: /Clearing Late/ }).click({ button: 'right' })
  await page.getByRole('menuitem', { name: 'Remove from library…' }).click()
  await expect(page.getByRole('heading', { name: 'Remove “Clearing Late”' })).toBeVisible({ timeout: 20_000 })
  await expect(page.getByRole('cell', { name: 'In Redock’s trash, and off the iPod' })).toBeVisible()
  await page.getByRole('button', { name: 'Reject', exact: true }).click()
  await expect(page.getByText('Nothing was changed.')).toBeVisible()
})

test('the log can be read and copied from Settings', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  await open(page, 'settings/logs')
  await expect(page.getByLabel('Log', { exact: true })).toContainText('scan done in')
  await page.getByRole('button', { name: 'Copy' }).click()
  expect(await page.evaluate(() => navigator.clipboard.readText())).toMatch(/^Redock \d/)
})

test('Settings shows what Redock takes up, and clears the cache', async ({ page }) => {
  const cover = page.waitForResponse((response) => response.url().includes('/cover/') && response.ok())
  await open(page) // so that there is a cover to clear
  await cover
  await page.goto('/#settings/storage')
  const uses = page.getByRole('region', { name: 'Redock’s own data' })
  await expect(uses.getByRole('listitem').filter({ hasText: 'Your song list' })).toContainText('redock.db')
  await expect(page.getByRole('region', { name: 'In your own folders' })).toContainText('.redock-trash')
  const freed = page.waitForResponse((response) => response.url().endsWith('/storage/cache') && response.request().method() === 'DELETE')
  await page.getByRole('button', { name: 'Clear the cache' }).click()
  expect((await freed).ok()).toBe(true)
  await expect(page.getByText(/^Cleared /)).toBeVisible()
})

test.describe('on a Mac', () => {
  test.use({ userAgent: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko)' })

  test('the interface names the Mac’s own things, and leaves room for its window buttons', async ({ page }) => {
    await page.setViewportSize({ width: 900, height: 560 }) // the smallest the window goes
    await open(page, 'settings/appearance')
    await expect(page.getByText('Match macOS')).toBeVisible()
    const sidebar = await page.getByRole('button', { name: /sidebar/ }).boundingBox()
    expect(sidebar?.x).toBeGreaterThanOrEqual(76)
  })
})
