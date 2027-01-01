import type { ComponentProps } from 'react'
import { cn } from '../lib/cn'

/** Row heights and padding shared by every plain table. The song list draws its own. */
export function Table({ className, ...rest }: ComponentProps<'table'>) {
  return <table className={cn('w-full table-fixed text-left [&_td]:px-2 [&_td]:py-2 [&_td:first-child]:pl-4 [&_td:last-child]:pr-4 [&_th]:px-2 [&_th:first-child]:pl-4 [&_th:last-child]:pr-4', className)} {...rest} />
}

export function TableHead(props: ComponentProps<'thead'>) {
  return <thead className="sticky top-0 z-10 bg-surface-1 shadow-[0_1px_0_var(--border-subtle)] [&_th]:h-7 [&_th]:type-eyebrow [&_th]:text-fg-quaternary" {...props} />
}
