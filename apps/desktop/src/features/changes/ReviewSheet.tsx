import { Dialog as Primitive } from 'radix-ui'
import { useEffect } from 'react'
import { useBatch } from '../../api/queries'
import { Empty, Loading } from '../../components/Page'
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
  if (id === null) return null
  return (
    <Primitive.Root open onOpenChange={(open) => { if (!open) review(null) }}>
      <Primitive.Portal>
        <Primitive.Overlay className="fixed inset-0 z-40 animate-fade bg-black/45" />
        <Primitive.Content aria-describedby={undefined} className="@container fixed inset-y-1.5 right-1.5 z-40 flex w-[min(58rem,calc(100vw-5rem))] animate-slide flex-col overflow-hidden rounded-[10px] border border-line-strong bg-surface-1 text-fg-secondary shadow-[0_16px_48px_rgba(0,0,0,0.55)] outline-none [&>section]:min-h-0 [&>section]:flex-1">
          <Primitive.Title className="sr-only">Review a change</Primitive.Title>
          {batch.error ? <Empty wrong title="This change couldn’t be loaded">{batch.error.message}</Empty> : batch.data ? <Review key={batch.data.id} batch={batch.data} onClose={() => review(null)} /> : <Loading>Loading this change</Loading>}
        </Primitive.Content>
      </Primitive.Portal>
    </Primitive.Root>
  )
}
