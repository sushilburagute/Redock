import { Link } from 'react-router'
import { AUTHOR, AUTHOR_GITHUB, ENGINE, REPO } from '../lib/links'

const LINKS = [['Guide', '/guide'], ['Download', '/download'], ['Privacy', '/privacy'], ['Source code', REPO], ['sush.dev', AUTHOR], ['More on GitHub', AUTHOR_GITHUB]] as const

export function Footer() {
  return (
    <footer className="mx-auto flex max-w-[90rem] flex-wrap justify-between gap-x-12 gap-y-6 px-5 py-10 text-[0.8125rem] leading-5 text-fg-tertiary sm:px-8 lg:px-11">
      <p className="max-w-[62ch]">
        Made by <a href={AUTHOR} className="text-fg-secondary underline decoration-line-strong underline-offset-4 hover:text-fg">Sushil Buragute</a>. Free software under GPL-3.0, with the iPod engine from{' '}
        <a href={ENGINE} className="text-fg-secondary underline decoration-line-strong underline-offset-4 hover:text-fg">iOpenPod</a>. Redock isn’t affiliated with Apple, Spotify or iOpenPod. Album covers belong to their owners.
      </p>
      <nav aria-label="Footer" className="flex flex-wrap gap-x-6 gap-y-2">
        {LINKS.map(([name, url]) => <Link key={name} to={url} className="transition-colors ease-out hover:text-fg">{name}</Link>)}
      </nav>
    </footer>
  )
}
