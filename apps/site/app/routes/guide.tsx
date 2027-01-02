import { Link, useLocation } from 'react-router'
import mac from '../../../../docs/mac-test.md?raw'
import assistants from '../../../../docs/mcp.md?raw'
import setup from '../../../../docs/setup.md?raw'
import { Frame } from '../components/Frame'
import { Prose } from '../components/Prose'
import { REPO } from '../lib/links'
import { read, type Document } from '../lib/markdown'
import { describe } from '../lib/page'

const PAGES = [
  { path: '/guide', name: 'Install and set up', file: 'setup.md', about: 'Install Redock, turn off iTunes syncing, back up your iPod Classic and sync it for the first time.' },
  { path: '/guide/mac', name: 'On a Mac', file: 'mac-test.md', about: 'Install and test the new Mac version of Redock.' },
  { path: '/guide/assistants', name: 'Claude and Codex', file: 'mcp.md', about: 'Connect Claude or Codex to Redock, so they can search your music and suggest changes.' },
] as const
const TEXT = { 'setup.md': setup, 'mac-test.md': mac, 'mcp.md': assistants }
const at = (path: string) => PAGES.find((page) => page.path === path.replace(/\/$/, '')) ?? PAGES[0]

export const loader = ({ request }: { request: Request }) => read(TEXT[at(new URL(request.url).pathname.replace(/\.data$/, '')).file])

export const meta = ({ location }: { location: { pathname: string } }) => {
  const page = at(location.pathname)
  return describe(page.path, `${page.name} | Redock guide`, page.about)
}

const LINK = 'block rounded-sm py-1.5 text-[0.9375rem] leading-5 text-fg-tertiary transition-colors ease-out hover:text-fg'

function Parts({ parts }: { parts: Document['parts'] }) {
  return <ul>{parts.map(({ id, name }) => <li key={id}><a href={`#${id}`} className={LINK}>{name}</a></li>)}</ul>
}

export default function Guide({ loaderData: { title, html, parts } }: { loaderData: Document }) {
  const { file, path: here } = at(useLocation().pathname)
  return (
    <Frame>
      <div className="mx-auto grid max-w-[90rem] grid-cols-[minmax(0,1fr)] gap-x-16 px-5 pt-10 pb-24 sm:px-8 lg:grid-cols-[15rem_minmax(0,1fr)] lg:px-11 lg:pt-16">
        <aside className="lg:sticky lg:top-24 lg:max-h-[calc(100svh-7rem)] lg:self-start lg:overflow-y-auto">
          <nav aria-label="Guide" className="flex flex-wrap gap-x-6 lg:block">
            {PAGES.map(({ path, name }) => <Link key={path} to={path} aria-current={path === here ? 'page' : undefined} className={`${LINK} font-[590] aria-[current=page]:text-fg`}>{name}</Link>)}
          </nav>
          <nav aria-labelledby="on-this-page" className="mt-8 border-t border-line pt-6 max-lg:hidden">
            <h2 id="on-this-page" className="mb-2 text-[0.9375rem] font-[590]">On this page</h2>
            <Parts parts={parts} />
          </nav>
        </aside>
        <article className="min-w-0 max-w-[46rem] max-lg:mt-8">
          <h1 className="text-[clamp(2.125rem,1.5rem+2.4vw,3.5rem)] leading-[1.06] font-[590] tracking-[-0.042em] text-balance">{title}</h1>
          <details className="mt-6 rounded-lg border border-line px-4 py-3 lg:hidden">
            <summary className="cursor-pointer font-[590]">On this page</summary>
            <div className="pt-2"><Parts parts={parts} /></div>
          </details>
          <Prose key={file} html={html} className="mt-8" />
          <p className="mt-16 text-[0.9375rem] leading-6 text-fg-tertiary">This guide follows the newest code. If something here isn’t in your copy of Redock yet, it comes with the next version.</p>
          <p className="mt-6 border-t border-line pt-6 text-[0.9375rem] text-fg-tertiary">
            Something wrong or missing? <a href={`${REPO}/edit/main/docs/${file}`} className="text-fg underline decoration-line-strong underline-offset-4 hover:decoration-fg">Edit this page on GitHub</a>
          </p>
        </article>
      </div>
    </Frame>
  )
}
