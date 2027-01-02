import { Tooltip as Primitive } from 'radix-ui'
import type { ReactNode } from 'react'
import { Kbd } from './kbd'

export const TooltipProvider = Primitive.Provider

/** Names a button that only shows an icon. The button still needs its own label. */
export function Tooltip({ text, keys, side = 'bottom', off = false, children }: { text: string; keys?: string; side?: 'top' | 'right' | 'bottom' | 'left'; off?: boolean; children: ReactNode }) {
  return (
    <Primitive.Root {...(off && { open: false })}>
      <Primitive.Trigger asChild>{children}</Primitive.Trigger>
      <Primitive.Portal>
        <Primitive.Content side={side} sideOffset={6} collisionPadding={8} className="z-50 flex origin-(--radix-tooltip-content-transform-origin) items-center data-[state=delayed-open]:animate-tip gap-2 rounded-md border border-line-strong bg-surface-2 px-2 py-1 type-meta text-fg-secondary">
          {text}
          {keys && <Kbd>{keys}</Kbd>}
        </Primitive.Content>
      </Primitive.Portal>
    </Primitive.Root>
  )
}
