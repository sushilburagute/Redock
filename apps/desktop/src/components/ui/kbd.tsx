import type { ReactNode } from 'react'

export function Kbd({ children }: { children: ReactNode }) {
  return <kbd className="rounded-[4px] border border-line bg-fill-hover px-1.5 py-0.5 font-mono text-[11px] leading-none font-medium text-fg-quaternary">{children}</kbd>
}
