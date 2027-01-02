import { DropdownMenu } from 'radix-ui'
import type { ComponentProps } from 'react'
import { cn } from '../../lib/cn'
import { atOnce } from '../../lib/input'

export const MENU = 'z-50 max-h-80 overflow-y-auto rounded-lg border border-line-strong bg-surface-2 p-1 shadow-menu animate-pop'
/** Grows from what opened it. */
export const MENU_ORIGIN = 'origin-(--radix-dropdown-menu-content-transform-origin)'
export const MENU_ITEM =
  'relative flex h-7 items-center gap-2 rounded-[5px] px-2 type-ui text-fg-secondary outline-none data-disabled:opacity-45 data-highlighted:bg-surface-3 data-highlighted:text-fg'

export const Menu = DropdownMenu.Root
export const MenuTrigger = DropdownMenu.Trigger

export function MenuContent({ className, ...rest }: ComponentProps<typeof DropdownMenu.Content>) {
  return (
    <DropdownMenu.Portal>
      <DropdownMenu.Content ref={atOnce} sideOffset={4} collisionPadding={8} className={cn(MENU, MENU_ORIGIN, 'max-w-72 min-w-44', className)} {...rest} />
    </DropdownMenu.Portal>
  )
}

export function MenuItem({ className, ...rest }: ComponentProps<typeof DropdownMenu.Item>) {
  return <DropdownMenu.Item className={cn(MENU_ITEM, className)} {...rest} />
}

export function MenuSeparator() {
  return <DropdownMenu.Separator className="-mx-1 my-1 h-px bg-line-subtle" />
}
