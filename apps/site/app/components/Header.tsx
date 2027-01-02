import { Link, NavLink } from 'react-router'
import { REPO } from '../lib/links'
import { Signature } from './Signature'

const ITEM = 'rounded-sm py-2 text-[0.8125rem] text-fg-tertiary transition-colors ease-out hover:text-fg aria-[current=page]:text-fg'

export function Header() {
  return (
    <header className="sticky top-0 z-20 border-b border-line bg-canvas">
      <div className="mx-auto flex h-15 max-w-[90rem] items-center justify-between gap-6 px-5 sm:px-8 lg:px-11">
        <div className="flex items-center gap-2.5">
          <Link to="/" className="flex items-center gap-2.5 rounded-sm font-[590] tracking-[-0.02em]">
            <img src="/favicon.svg" alt="" width={22} height={22} />
            Redock
          </Link>
          <Signature className="max-sm:hidden" />
        </div>
        <nav aria-label="Main" className="flex items-center gap-5 sm:gap-7">
          <Link to="/#features" className={`${ITEM} max-sm:hidden`}>Features</Link>
          <NavLink to="/guide" className={ITEM}>Guide</NavLink>
          <NavLink to="/download" className={ITEM}>Download</NavLink>
          <a href={REPO} className={ITEM}>GitHub</a>
        </nav>
      </div>
    </header>
  )
}
