import { Check, Minus } from '@phosphor-icons/react'
import type { ComponentProps } from 'react'
import { cn } from '../../lib/cn'

const BOX = 'peer col-start-1 row-start-1 size-3.5 appearance-none border border-line-strong bg-surface-2 transition-colors ease-out hover:border-fg-quaternary disabled:opacity-45'
const MARK = 'pointer-events-none col-start-1 row-start-1 size-2.5 text-brand-foreground opacity-0'

/** The browser's own checkbox underneath, because a change can list thousands of them. */
export function Checkbox({ className, some = false, ...rest }: Omit<ComponentProps<'input'>, 'type' | 'ref'> & { some?: boolean }) {
  return (
    <span className={cn('inline-grid shrink-0 place-items-center', className)}>
      <input
        type="checkbox"
        ref={(box) => { if (box) box.indeterminate = some }}
        className={cn(BOX, 'rounded-[4px] checked:border-brand checked:bg-brand indeterminate:border-brand indeterminate:bg-brand')}
        {...rest}
      />
      {some ? <Minus weight="bold" className={cn(MARK, 'opacity-100')} /> : <Check weight="bold" className={cn(MARK, 'peer-checked:opacity-100')} />}
    </span>
  )
}

export function Radio({ className, ...rest }: Omit<ComponentProps<'input'>, 'type'>) {
  return (
    <span className={cn('inline-grid shrink-0 place-items-center', className)}>
      <input type="radio" className={cn(BOX, 'rounded-full checked:border-brand checked:bg-brand')} {...rest} />
      <span className="pointer-events-none col-start-1 row-start-1 size-1.5 rounded-full bg-brand-foreground opacity-0 peer-checked:opacity-100" />
    </span>
  )
}
