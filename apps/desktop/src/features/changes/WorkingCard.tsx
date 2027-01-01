import { ArrowsOutSimple } from '@phosphor-icons/react'
import { useActions, useBatches, useStatus } from '../../api/queries'
import { BatchProgress } from '../../components/BatchProgress'
import { Button } from '../../components/ui/button'
import { review, useReviewing } from '../../lib/review'
import { useRoute } from '../../lib/route'

/** Follows a change that is being made, on whichever page the owner goes to meanwhile. */
export function WorkingCard() {
  const job = useStatus().data?.jobs.find((one) => one.kind === 'batch')
  const batch = useBatches().data?.find((one) => one.status === 'applying' || one.status === 'undoing')
  const { cancel } = useActions()
  const { route } = useRoute()
  const reviewing = useReviewing()
  if (!job || !batch || route === 'changes' || reviewing !== null) return null
  return (
    <section aria-label="Change in progress" className="fixed right-3 bottom-11 z-30 w-[22rem] animate-pop [animation-delay:900ms] [animation-fill-mode:backwards] rounded-[10px] border border-line-strong bg-surface-2 p-4 shadow-[0_16px_48px_rgba(0,0,0,0.45)]">
      <div className="mb-2 flex items-center gap-2">
        <h2 className="mr-auto truncate type-section text-fg" title={batch.title}>{batch.title}</h2>
        <Button variant="ghost" size="icon-xs" aria-label="Show every song" title="Show every song" onClick={() => review(batch.id)}><ArrowsOutSimple size={14} /></Button>
      </div>
      <BatchProgress job={job} onStop={() => cancel.mutate(job.id)} />
    </section>
  )
}
