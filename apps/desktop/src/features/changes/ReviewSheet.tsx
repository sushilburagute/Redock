import { Dialog as Primitive } from 'radix-ui'
import { useEffect, useState } from 'react'
import { lost, useBatch } from '../../api/queries'
import { Failed, Loading } from '../../components/Page'
import { review, useReviewing } from '../../lib/review'
import { useRoute } from '../../lib/route'
import { Review } from './Review'

/** A change, reviewed beside the page it came from. Closing it decides nothing. */
export function ReviewSheet() {
  const id = useReviewing()
  const { route } = useRoute()
  const batch = useBatch(id)
  // Going somewhere else leaves it behind.
  useEffect(() => () => review(null), [route])
  // What it showed last, for while it slides away.
  const [last, setLast] = useState(batch.data)
  if (batch.data && batch.data !== last) setLast(batch.data)
  const shown = id === null ? last : batch.data
  return (
    <Primitive.Root open={id !== null} onOpenChange={(open) => { if (!open) review(null) }}>
      <Primitive.Portal>
        <Primitive.Overlay className="fixed inset-0 z-40 bg-scrim-soft data-[state=closed]:animate-fade-out data-[state=open]:animate-fade" />
        <Primitive.Content aria-describedby={undefined} className="@container fixed inset-y-1.5 right-1.5 z-40 flex w-[min(58rem,calc(100vw-5rem))] flex-col data-[state=closed]:animate-sheet-out data-[state=open]:animate-sheet-in overflow-hidden rounded-[10px] border border-line-strong bg-surface-1 text-fg-secondary shadow-dialog outline-none [&>section]:min-h-0 [&>section]:flex-1">
          <Primitive.Title className="sr-only">Review a change</Primitive.Title>
          {lost(batch).length ? <Failed small title="This change couldn’t be loaded" of={[batch]} /> : shown ? <Review key={shown.id} batch={shown} onClose={() => review(null)} /> : <Loading>Loading this change</Loading>}
        </Primitive.Content>
      </Primitive.Portal>
    </Primitive.Root>
  )
}
