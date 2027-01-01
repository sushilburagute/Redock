import { useBackupActions, useBatches } from '../../api/queries'
import { Button } from '../../components/ui/button'
import { go } from '../../lib/route'

/** Shown when a write was cut off: one choice, with what each side of it means. */
export function Interrupted() {
  const { recover } = useBackupActions()
  const change = useBatches().data?.find((batch) => batch.status === 'needs_recovery')
  return (
    <div className="px-4 py-6">
      <h2 className="type-section text-fg">Redock was interrupted while writing to this iPod</h2>
      {change ? (
        <>
          <p className="mt-1 max-w-[62ch] type-body">It was working on “{change.title}”. Open that change to finish it or take it back.</p>
          <Button className="mt-4" onClick={() => go('changes', change.id)}>Open the change</Button>
        </>
      ) : (
        <>
          <p className="mt-1 max-w-[62ch] type-body">
            Keep the iPod connected and choose which library it should have. Putting the earlier one back is the safe choice. Keep what’s there only if you know the work had finished.
          </p>
          <div className="mt-4 flex gap-2">
            <Button disabled={recover.isPending} onClick={() => recover.mutate(false)}>Put the earlier library back</Button>
            <Button variant="secondary" disabled={recover.isPending} onClick={() => recover.mutate(true)}>Keep what’s there</Button>
          </div>
        </>
      )}
      {recover.error && <p role="alert" className="mt-4 text-danger">{recover.error.message}</p>}
    </div>
  )
}
