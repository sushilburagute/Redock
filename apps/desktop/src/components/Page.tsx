import type { ReactNode } from 'react'

/** The white face that every screen sits on, with the shell showing around it. */
export function Page({ title, intro, actions, children }: { title: string; intro?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <main className="mx-3 flex min-h-0 flex-1 flex-col overflow-hidden rounded-lg bg-face">
      <header className="flex items-start justify-between gap-6 px-6 pt-5 pb-4">
        <div>
          <h1 className="wide text-2xl leading-tight font-semibold">{title}</h1>
          {intro && <p className="mt-1 max-w-[68ch] text-ink-soft">{intro}</p>}
        </div>
        {actions}
      </header>
      {children}
    </main>
  )
}

/** For screens with nothing to list: says why, and what to do about it. */
export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-1 flex-col items-start gap-2 px-6 py-8">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children && <p className="max-w-[60ch] text-ink-soft">{children}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  )
}

export function Loading({ children }: { children: string }) {
  return <p role="status" className="px-6 py-8 text-ink-soft">{children}</p>
}
