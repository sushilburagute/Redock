import { useBatches, useStatus } from '../../api/queries'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/ui/button'
import { review } from '../../lib/review'
import { go, useRoute } from '../../lib/route'

/** Says on every page that something was cut off, because nothing goes on until the owner decides. */
export function RecoveryBanner() {
  const status = useStatus().data
  const change = useBatches().data?.find((batch) => batch.status === 'needs_recovery')
  const { route, detail } = useRoute()
  if (change ? route === 'changes' && detail === change.id : !status?.ipod?.interrupted || route === 'ipod') return null
  return (
    <Alert tone="warning" className="items-center rounded-lg py-1.5">
      <div className="flex items-center gap-3">
        <p className="mr-auto min-w-0 truncate">{change ? `“${change.title}” was interrupted. Nothing more happens until you decide.` : 'Redock was interrupted while writing to your iPod.'}</p>
        <Button size="sm" variant="secondary" onClick={() => (change ? review(change.id) : go('ipod'))}>See what to do</Button>
      </div>
    </Alert>
  )
}
