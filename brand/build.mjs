// Draws every icon and picture from the SVGs in this folder: `node brand/build.mjs`.
// Needs `pnpm install` and Microsoft Edge, which the interface tests use too.
import { copyFile, readFile, writeFile } from 'node:fs/promises'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'

const { chromium } = createRequire(new URL('../apps/desktop/package.json', import.meta.url))('@playwright/test')
const at = (path) => fileURLToPath(new URL(`../${path}`, import.meta.url))
const ICONS = 'apps/desktop/src-tauri/icons'

const uri = (data, type) => `data:${type};base64,${data.toString('base64')}`
const svg = async (name) => uri(await readFile(at(`brand/${name}.svg`)), 'image/svg+xml')
const [icon, small, logo] = await Promise.all(['icon', 'icon-small', 'logo-dark'].map(svg))
const inter = uri(await readFile(at('apps/desktop/node_modules/inter-ui/variable/InterVariable.woff2')), 'font/woff2')

const browser = await chromium.launch({ channel: 'msedge' })
const page = await browser.newPage()

async function draw(width, height, body) {
  await page.setViewportSize({ width, height })
  await page.setContent(`<style>
    @font-face { font-family: Inter; src: url(${inter}); font-weight: 100 900 }
    * { box-sizing: border-box } body { margin: 0; overflow: hidden; font-family: Inter; color: #f7f8f8 } img { display: block }
  </style>${body}`)
  await page.evaluate(() => Promise.all([document.fonts.ready, ...[...document.images].map((image) => image.decode())]))
  return page.screenshot({ omitBackground: true })
}

/** `scale` leaves a clear margin around the icon, which macOS expects. */
const square = (size, scale = 1) =>
  draw(size, size, `<img src="${size <= 32 ? small : icon}" style="width:${size * scale}px;margin:${(size * (1 - scale)) / 2}px">`)

/** A 24-bit bitmap, the only kind the Windows installer shows. */
async function bitmap(width, height, body) {
  const png = uri(await draw(width, height, body), 'image/png')
  const rgba = await page.evaluate(async (src) => {
    const image = Object.assign(new Image(), { src })
    await image.decode()
    const canvas = new OffscreenCanvas(image.width, image.height).getContext('2d')
    canvas.drawImage(image, 0, 0)
    return [...canvas.getImageData(0, 0, image.width, image.height).data]
  }, png)
  const stride = Math.ceil((width * 3) / 4) * 4
  const out = Buffer.alloc(54 + stride * height)
  out.write('BM')
  out.writeUInt32LE(out.length, 2)
  out.writeUInt32LE(54, 10)
  out.writeUInt32LE(40, 14)
  out.writeInt32LE(width, 18)
  out.writeInt32LE(height, 22)
  out.writeUInt16LE(1, 26)
  out.writeUInt16LE(24, 28)
  out.writeUInt32LE(stride * height, 34)
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const from = (y * width + x) * 4
      out.set([rgba[from + 2], rgba[from + 1], rgba[from]], 54 + (height - 1 - y) * stride + x * 3)
    }
  }
  return out
}

function ico(images) {
  const head = Buffer.alloc(6 + images.length * 16)
  head.writeUInt16LE(1, 2)
  head.writeUInt16LE(images.length, 4)
  let offset = head.length
  images.forEach(([size, data], index) => {
    const entry = 6 + index * 16
    head[entry] = head[entry + 1] = size % 256
    head.writeUInt16LE(1, entry + 4)
    head.writeUInt16LE(32, entry + 6)
    head.writeUInt32LE(data.length, entry + 8)
    head.writeUInt32LE(offset, entry + 12)
    offset += data.length
  })
  return Buffer.concat([head, ...images.map(([, data]) => data)])
}

function icns(images) {
  const parts = images.map(([type, data]) => {
    const head = Buffer.alloc(8)
    head.write(type)
    head.writeUInt32BE(data.length + 8, 4)
    return Buffer.concat([head, data])
  })
  const head = Buffer.alloc(8)
  head.write('icns')
  head.writeUInt32BE(8 + parts.reduce((sum, part) => sum + part.length, 0), 4)
  return Buffer.concat([head, ...parts])
}

const save = (path, data) => writeFile(at(path), data)
const each = async (pairs, make) => {
  const made = []
  for (const [key, size] of pairs) made.push([key, await make(size)])
  return made
}

// Tauri uses the first size for the window's own icon.
const windows = await each([32, 16, 20, 24, 40, 48, 64, 128, 256].map((size) => [size, size]), (size) => square(size))
await save(`${ICONS}/icon.ico`, ico(windows))
await save(`${ICONS}/icon.png`, await square(512))
// On a Mac the icon fills 824 of 1024 pixels. The artwork has a margin of 12 in 512 already.
const MAC = 824 / 1024 / (488 / 512)
const mac = [['ic11', 32], ['ic12', 64], ['ic07', 128], ['ic13', 256], ['ic08', 256], ['ic14', 512], ['ic09', 512], ['ic10', 1024]]
await save(`${ICONS}/icon.icns`, icns(await each(mac, (size) => square(size, MAC))))

await copyFile(at('brand/icon-small.svg'), at('apps/desktop/public/favicon.svg'))
await copyFile(at('brand/icon.svg'), at('apps/desktop/src/assets/icon.svg'))

// GitHub shows avatars in a circle or a rounded square, so this one fills its corners.
await save('brand/avatar.png', await draw(512, 512, `<div style="height:512px;background:#191b1e;display:grid;place-items:center;overflow:hidden"><img src="${icon}" style="width:512px;clip-path:circle(200px)"></div>`))

await save('brand/social-preview.png', await draw(1280, 640, `
  <div style="position:relative;height:640px;background:#08090a;overflow:hidden">
    <div style="position:absolute;left:80px;top:0;height:640px;width:580px;display:flex;flex-direction:column;justify-content:center">
      <img src="${logo}" style="height:112px;align-self:flex-start;margin-left:-3px">
      <p style="margin:40px 0 0;font-size:44px;line-height:54px;font-weight:600;letter-spacing:-.022em">Organize and sync your iPod&nbsp;Classic</p>
      <p style="margin:20px 0 0;font-size:25px;line-height:36px;color:#a3a8b1">Open source, with Claude or Codex as a helper. Nothing changes until you approve it.</p>
    </div>
    <img src="${icon}" style="position:absolute;left:700px;top:-90px;width:820px;clip-path:circle(38.4%)">
  </div>`))

await save('packaging/windows/header.bmp', await bitmap(150, 57, `<div style="height:57px;background:#fff"><img src="${icon}" style="position:absolute;right:8px;top:6px;width:45px"></div>`))
await save('packaging/windows/sidebar.bmp', await bitmap(164, 314, `
  <div style="position:relative;height:314px;background:#111214;overflow:hidden">
    <img src="${logo}" style="position:absolute;left:16px;top:20px;height:34px">
    <img src="${icon}" style="position:absolute;left:-10px;top:112px;width:300px;clip-path:circle(38.4%)">
  </div>`))

await browser.close()
