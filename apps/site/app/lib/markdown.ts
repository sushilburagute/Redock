import { Marked } from 'marked'
import { RELEASES, REPO } from './links'

/** Where each file in docs/ is on the site. */
const PAGES: Record<string, string> = { 'setup.md': '/guide', 'mac-test.md': '/guide/mac', 'mcp.md': '/guide/assistants' }

export interface Document {
  title: string
  html: string
  parts: { id: string; name: string }[]
}

/** The same ids GitHub makes, so links inside the docs work in both places. */
const slug = (text: string) => text.toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu, '').trim().replace(/\s/g, '-')
const plain = (html: string) => html.replace(/<[^>]+>/g, '').replace(/&#39;/g, '’').replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&')

function address(href: string): string {
  if (href === RELEASES) return '/download'
  const [file = '', part] = href.split('#')
  const page = PAGES[file]
  if (page) return part ? `${page}#${part}` : page
  return /^(https?:|#)/.test(href) ? href : `${REPO}/blob/main/docs/${href}`
}

/** Runs while the site is built. The text is this repo's own, so its HTML is trusted. */
export function read(markdown: string): Document {
  let title = ''
  const parts: Document['parts'] = []
  const marked = new Marked({
    renderer: {
      heading({ tokens, depth }) {
        const html = this.parser.parseInline(tokens)
        const name = plain(html)
        if (depth === 1) {
          title = name
          return ''
        }
        const id = slug(name)
        if (depth === 2) parts.push({ id, name })
        return `<h${depth} id="${id}"><a href="#${id}">${html}</a></h${depth}>\n`
      },
      link({ href, tokens }) {
        return `<a href="${address(href)}">${this.parser.parseInline(tokens)}</a>`
      },
      code({ text }) {
        const safe = text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
        return `<div class="code"><pre tabindex="0"><code>${safe}</code></pre><button type="button" aria-live="polite" data-copy>Copy</button></div>\n`
      },
      checkbox: () => '',
    },
    hooks: { postprocess: (html) => html.replace(/<table>/g, '<div class="wide" tabindex="0" role="region" aria-label="Table"><table>').replace(/<\/table>/g, '</table></div>') },
  })
  const html = marked.parse(markdown, { async: false })
  return { title, html, parts }
}
