import type { Status } from '../../api/client'
import { Button } from '../../components/ui/button'
import { openSite } from '../../lib/open'
import { usePart, useRoute } from '../../lib/route'
import { later, releasePage, useUpdate } from '../../lib/updates'
import { UpdateSteps } from './UpdateSteps'

/** Says that a newer Redock is out. It stays away once the owner chooses Later, and where Settings says the same. */
export function UpdateCard({ status }: { status?: Status }) {
  const { step, version, hidden } = useUpdate()
  const shown = step === 'found' || step === 'ready' ? !hidden : step === 'downloading' || step === 'installing'
  const { route } = useRoute()
  const inSettings = usePart() === 'about' && route === 'settings'
  if (!shown || (inSettings && status)) return null
  return (
    <section aria-label="Update" className="origin-bottom-right animate-pop rounded-[10px] border border-line-strong bg-surface-2 p-4 shadow-card">
      <h2 className="type-section text-fg">Redock {version} is ready</h2>
      <UpdateSteps status={status}>
        <Button size="sm" variant="ghost" onClick={() => openSite(releasePage(version))}>What’s new</Button>
        {step !== 'downloading' && <Button size="sm" variant="ghost" onClick={later}>Later</Button>}
      </UpdateSteps>
    </section>
  )
}
