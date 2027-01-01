import type { ComponentProps } from 'react'
import { cn } from '../../lib/cn'

/** Shared with the select, so every field on a row lines up. */
export const FIELD =
  'h-[30px] rounded-md border border-line bg-surface-2 px-2.5 type-ui font-normal text-fg outline-none transition-colors ease-out hover:border-line-strong focus-visible:border-brand-border focus-visible:ring-2 focus-visible:ring-brand-muted disabled:opacity-45'

export function Input({ className, ...rest }: ComponentProps<'input'>) {
  return <input className={cn(FIELD, 'select-text placeholder:italic', className)} {...rest} />
}
