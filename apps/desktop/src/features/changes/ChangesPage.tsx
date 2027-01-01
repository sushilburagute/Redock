import { useBatch, useBatches } from '../../api/queries'
import { Empty, Loading, Page, Pane } from '../../components/Page'
import { Button } from '../../components/ui/button'
import { go, useRoute } from '../../lib/route'
import { ChangeLog } from './ChangeLog'
import { Review } from './Review'
import { NEEDS_YOU } from './status'

export function ChangesPage() {
  const batches = useBatches()
  const { detail } = useRoute()
  const chosen = detail ?? batches.data?.find((batch) => NEEDS_YOU.has(batch.status))?.id ?? batches.data?.[0]?.id ?? null
  const batch = useBatch(chosen)

  if (batches.error) return <Page title="Changes"><Empty wrong title="Your changes couldn’t be loaded">{batches.error.message}</Empty></Page>
  if (!batches.data) return <Page title="Changes"><Loading>Loading changes</Loading></Page>
  if (!batches.data.length) {
    return (
      <Page title="Changes">
        <Empty title="No changes yet" action={<Button variant="secondary" onClick={() => go('library')}>Go to your library</Button>}>
          Choose songs in your library and edit their tags, or ask your assistant to suggest something. Every change waits here for you to approve it, and you can undo it later.
        </Empty>
      </Page>
    )
  }
  return (
    <Pane>
      <div className="grid min-h-0 flex-1 grid-cols-[17rem_minmax(0,1fr)] grid-rows-[minmax(0,1fr)] @min-[64rem]:grid-cols-[21rem_minmax(0,1fr)]">
        <ChangeLog batches={batches.data} chosen={chosen} onChoose={(id) => go('changes', id)} />
        {batch.error ? <Empty wrong title="This change couldn’t be loaded">{batch.error.message}</Empty> : batch.data ? <Review key={batch.data.id} batch={batch.data} order={batches.data.map((item) => item.id)} waiting={batches.data.filter((item) => item.status === 'waiting_for_ipod').length} /> : <Loading>Loading this change</Loading>}
      </div>
    </Pane>
  )
}
