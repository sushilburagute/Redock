import { useStatus } from '../api/queries'
import { go, useRoute, type Route } from '../lib/route'

const PLACES: { route: Route; label: string }[] = [
  { route: 'library', label: 'Library' },
  { route: 'add', label: 'Add music' },
  { route: 'ipod', label: 'iPod' },
  { route: 'playlists', label: 'Playlists' },
  { route: 'changes', label: 'Changes' },
  { route: 'duplicates', label: 'Duplicates' },
  { route: 'tags', label: 'Tag problems' },
]
const TOOLS: { route: Route; label: string }[] = [
  { route: 'claude', label: 'Connect Claude' },
  { route: 'settings', label: 'Settings' },
]

export function TopBar() {
  const { route } = useRoute()
  const toReview = useStatus().data?.to_review ?? 0
  const link = ({ route: target, label }: { route: Route; label: string }) => (
    <button
      key={target}
      type="button"
      aria-current={route === target ? 'page' : undefined}
      onClick={() => go(target)}
      className={`rounded-md px-3 py-1 ${route === target ? 'bg-face font-semibold' : 'hover:bg-shell-edge/40'}`}
    >
      {label}
      {target === 'changes' && toReview > 0 && (
        <span className="ml-1.5 rounded-full bg-lit px-1.5 text-sm font-semibold text-lit-ink">
          {toReview}<span className="sr-only"> to review</span>
        </span>
      )}
    </button>
  )
  return (
    <nav aria-label="Main" className="flex items-center gap-1 px-3 py-2">
      {PLACES.map(link)}
      <span className="flex-1" />
      {TOOLS.map(link)}
    </nav>
  )
}
