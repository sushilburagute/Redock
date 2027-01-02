// Runs after the build: names each page guide.html instead of guide/index.html, which Vercel and the
// local preview both serve as /guide, and lists the pages for search engines.
import { glob, rename, rmdir, writeFile } from 'node:fs/promises'

const OUT = new URL('build/client/', import.meta.url)
const files = (await Array.fromAsync(glob('*/**/index.html', { cwd: OUT }))).map((file) => file.replaceAll('\\', '/'))
// The deepest first, so that each folder is empty when its own page moves out.
for (const file of files.sort((a, b) => b.length - a.length)) {
  const folder = file.replace('/index.html', '')
  await rename(new URL(file, OUT), new URL(`${folder}.html`, OUT))
  await rmdir(new URL(folder, OUT)).catch(() => undefined) // Still holds other pages.
}
const pages = ['', ...files.map((file) => file.replace('/index.html', '')).filter((page) => page !== '404')].sort()
const urls = pages.map((page) => `  <url><loc>https://redock.sush.dev/${page}</loc></url>`)
await writeFile(new URL('sitemap.xml', OUT), `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls.join('\n')}\n</urlset>\n`)
console.log(`${pages.length} pages`)
