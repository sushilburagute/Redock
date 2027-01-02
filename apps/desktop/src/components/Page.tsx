import { ArrowClockwise, CheckCircle, Info, WarningCircle, type Icon } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import type { Loaded } from '../api/queries'
import { cn } from '../lib/cn'
import { Meter } from './Meter'
import { Button } from './ui/button'

/** The framed pane every screen sits in. Its parts scroll; it never does. */
export function Pane({ children }: { children: ReactNode }) {
  return <main className="@container flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden rounded-lg border border-line-subtle bg-surface-1">{children}</main>
}

/** The slim strip along the top of a pane. */
export function Toolbar({ children }: { children: ReactNode }) {
  return <div className="flex h-[42px] shrink-0 items-center gap-2 border-b border-line-subtle px-4">{children}</div>
}

export function Page({ title, intro, actions, children }: { title: string; intro?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <Pane>
      <Toolbar>
        <h1 className="mr-auto truncate type-title text-fg">{title}</h1>
        {actions}
      </Toolbar>
      {intro && <p className="max-w-[calc(66ch+2rem)] px-4 pt-3 pb-2 type-body text-pretty">{intro}</p>}
      {children}
    </Pane>
  )
}

interface About {
  title: string
  /** Left out, it's the one for the tone. */
  icon?: Icon
  /** `good` is for having nothing left to do, and `wrong` for something that failed. */
  tone?: 'plain' | 'good' | 'wrong'
  /** Inside a tab, a card or a sheet, rather than filling a page. */
  small?: boolean
  heading?: 'h1' | 'h2'
  children?: ReactNode
  action?: ReactNode
}

const MARKS = {
  plain: { icon: Info, ink: 'text-fg-tertiary' },
  good: { icon: CheckCircle, ink: 'text-success' },
  wrong: { icon: WarningCircle, ink: 'text-danger' },
}

/** For screens with nothing to list: says why, and what to do about it. */
export function Empty({ title, icon, tone = 'plain', small = false, heading: Heading = 'h2', children, action }: About) {
  const mark = MARKS[tone]
  const Mark = icon ?? mark.icon
  return (
    <div className={cn('grid min-h-0 flex-1 overflow-y-auto', small ? 'p-4' : 'px-6 pt-6 pb-[9vh]')}>
      <div className={cn('m-auto w-fit', small ? 'max-w-[26rem]' : 'max-w-[30rem]')}>
        <Mark aria-hidden weight="light" size={small ? 28 : 40} className={cn('-ml-0.5', mark.ink)} />
        <Heading className={cn('text-balance text-fg', small ? 'mt-2.5 type-section' : 'mt-4 type-display')}>{title}</Heading>
        {children && <div role={tone === 'wrong' ? 'alert' : undefined} className={cn('max-w-[48ch] type-body text-pretty', small ? 'mt-1' : 'mt-1.5')}>{children}</div>}
        {action && <div className={small ? 'mt-3' : 'mt-5'}>{action}</div>}
      </div>
    </div>
  )
}

/** For anything that couldn't be loaded. Trying again only asks for what's missing. */
export function Failed({ title, of, small }: { title: string; of: Loaded<unknown>[]; small?: boolean }) {
  return (
    <Empty tone="wrong" small={small} title={title} action={<Button variant="secondary" onClick={() => of.forEach((one) => void one.refetch())}><ArrowClockwise size={14} />Try again</Button>}>
      {of[0]?.error?.message}
    </Empty>
  )
}

/** Most waits are over before this can be seen, so that nothing flashes. */
export function Loading({ children }: { children: string }) {
  return (
    <div role="status" className="grid min-h-0 flex-1 animate-late p-4">
      <div className="m-auto flex flex-col items-center gap-3">
        <Meter waiting />
        <p className="type-ui text-fg-tertiary">{children}</p>
      </div>
    </div>
  )
}

/** A short line where a list or a chart would be. */
export function Nothing({ icon: Mark, children }: { icon?: Icon; children: ReactNode }) {
  return <p className="flex items-start gap-1.5 type-body text-pretty text-fg-tertiary">{Mark && <Mark aria-hidden className="mt-[3px] shrink-0" />}{children}</p>
}

/** What a decision will do, and the buttons for it, along the bottom of a pane. */
export function ActionBar({ children }: { children: ReactNode }) {
  return <footer className="flex min-h-[50px] shrink-0 items-center gap-2 border-t border-line-subtle bg-surface-2 px-4 py-2">{children}</footer>
}
