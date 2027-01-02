import { Dialog as Primitive } from 'radix-ui'
import type { ReactNode } from 'react'
import { cn } from '../../lib/cn'
import { fadesAway } from '../../lib/leave'

/** Shown for as long as it's rendered. Focus stays inside, and Escape closes it. */
export function Dialog({ title, wide = false, onClose, children }: { wide?: boolean; title: string; onClose: () => void; children: ReactNode }) {
  return (
    <Primitive.Root open onOpenChange={(open) => { if (!open) onClose() }}>
      <Primitive.Portal>
        <Primitive.Overlay ref={fadesAway} className="fixed inset-0 z-40 grid animate-fade place-items-center bg-scrim p-4 backdrop-blur-[2px]">
          <Primitive.Content
            aria-describedby={undefined}
            // A stray click outside shouldn't throw away what was typed.
            onInteractOutside={(event) => event.preventDefault()}
            className={cn('scroll-area max-h-full max-w-full animate-dialog rounded-[10px] border border-line-strong bg-surface-2 p-5 type-body text-fg-secondary shadow-dialog outline-none', wide ? 'w-[60rem]' : 'w-[34rem]')}
          >
            <Primitive.Title className="type-title text-fg">{title}</Primitive.Title>
            {children}
          </Primitive.Content>
        </Primitive.Overlay>
      </Primitive.Portal>
    </Primitive.Root>
  )
}

export function DialogActions({ children }: { children: ReactNode }) {
  return <div className="mt-5 flex items-center justify-end gap-2">{children}</div>
}
