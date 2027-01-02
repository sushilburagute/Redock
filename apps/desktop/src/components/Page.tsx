import { WarningCircle } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import type { Loaded } from '../api/queries'
import { cn } from '../lib/cn'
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

/** For screens with nothing to list: says why, and what to do about it. */
export function Empty({ title, children, action, wrong = false }: { title: string; /** Something failed, rather than there being nothing. */ wrong?: boolean; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-1 flex-col items-start gap-1 px-4 py-6">
      <h2 className="flex items-center gap-1.5 type-section text-fg">{wrong && <WarningCircle weight="fill" className="shrink-0 text-danger" />}{title}</h2>
      {children && <p role={wrong ? 'alert' : undefined} className={cn('max-w-[60ch] type-body', wrong ? 'text-danger' : 'text-fg-tertiary italic')}>{children}</p>}
      {action && <div className="mt-3">{action}</div>}
    </div>
  )
}

/** For anything that couldn't be loaded. Trying again only asks for what's missing. */
export function Failed({ title, of }: { title: string; of: Loaded<unknown>[] }) {
  return (
    <Empty wrong title={title} action={<Button variant="secondary" onClick={() => of.forEach((one) => void one.refetch())}>Try again</Button>}>
      {of[0]?.error?.message}
    </Empty>
  )
}

export function Loading({ children }: { children: string }) {
  return <p role="status" className="px-4 py-6 type-body text-fg-tertiary italic">{children}</p>
}

/** What a decision will do, and the buttons for it, along the bottom of a pane. */
export function ActionBar({ children }: { children: ReactNode }) {
  return <footer className="flex min-h-[50px] shrink-0 items-center gap-2 border-t border-line-subtle bg-surface-2 px-4 py-2">{children}</footer>
}
