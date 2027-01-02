import { CaretDown, Check } from '@phosphor-icons/react'
import { Select as Primitive } from 'radix-ui'
import { cn } from '../../lib/cn'
import { atOnce } from '../../lib/input'
import { FIELD } from './input'
import { MENU, MENU_ITEM } from './menu'

/** One choice from a short, fixed list. */
export function Select<T extends string>({ id, label, value, options, onChange, className }: {
  id?: string
  /** Left out when a label element points at `id` instead. */
  label?: string
  value: T
  options: readonly (readonly [value: T, label: string])[]
  onChange: (value: T) => void
  className?: string
}) {
  return (
    <Primitive.Root value={value} onValueChange={(next) => onChange(next as T)}>
      <Primitive.Trigger id={id} aria-label={label} className={cn(FIELD, 'group inline-flex items-center justify-between gap-2', className)}>
        <span className="truncate"><Primitive.Value /></span>
        <Primitive.Icon asChild><CaretDown weight="bold" size={12} className="shrink-0 text-fg-tertiary group-hover:text-fg" /></Primitive.Icon>
      </Primitive.Trigger>
      <Primitive.Portal>
        <Primitive.Content ref={atOnce} position="popper" sideOffset={4} className={cn(MENU, 'origin-(--radix-select-content-transform-origin) min-w-(--radix-select-trigger-width)')}>
          <Primitive.Viewport>
            {options.map(([option, name]) => (
              <Primitive.Item key={option} value={option} className={cn(MENU_ITEM, 'pr-7')}>
                <Primitive.ItemText>{name}</Primitive.ItemText>
                <Primitive.ItemIndicator className="absolute right-2"><Check weight="bold" size={12} /></Primitive.ItemIndicator>
              </Primitive.Item>
            ))}
          </Primitive.Viewport>
        </Primitive.Content>
      </Primitive.Portal>
    </Primitive.Root>
  )
}
