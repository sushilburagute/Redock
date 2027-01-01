import { ChartBar, ClockCounterClockwise, Copy, DeviceMobile, FilmStrip, FolderPlus, GearSix, MusicNotes, Playlist, PlugsConnected, Tag, VinylRecord, type Icon } from '@phosphor-icons/react'
import { useStatus } from '../api/queries'
import { cn } from '../lib/cn'
import { go, useRoute, type Route } from '../lib/route'
import { Dot } from './Dot'
import { Tooltip } from './ui/tooltip'

interface Place {
  route: Route
  label: string
  icon: Icon
}

const MUSIC: Place[] = [
  { route: 'coverflow', label: 'Cover Flow', icon: VinylRecord },
  { route: 'library', label: 'Library', icon: MusicNotes },
  { route: 'playlists', label: 'Playlists', icon: Playlist },
  { route: 'videos', label: 'Videos', icon: FilmStrip },
  { route: 'ipod', label: 'iPod', icon: DeviceMobile },
  { route: 'analytics', label: 'Analytics', icon: ChartBar },
]
const ORGANIZE: Place[] = [
  { route: 'add', label: 'Add music', icon: FolderPlus },
  { route: 'changes', label: 'Changes', icon: ClockCounterClockwise },
  { route: 'duplicates', label: 'Duplicates', icon: Copy },
  { route: 'tags', label: 'Tag problems', icon: Tag },
]
const TOOLS: Place[] = [
  { route: 'claude', label: 'Connect an assistant', icon: PlugsConnected },
  { route: 'settings', label: 'Settings', icon: GearSix },
]

/**
 * Every icon stays exactly where it is as the sidebar opens and closes. Only the width
 * changes, and the words fade, so nothing jumps.
 */
export function Sidebar({ open }: { open: boolean }) {
  const list = (places: Place[]) => places.map((place) => <Item key={place.route} place={place} open={open} />)
  return (
    <nav aria-label="Main" className={cn('flex shrink-0 flex-col gap-px overflow-x-hidden overflow-y-auto px-2.5 pt-1 pb-2 transition-[width] duration-200 ease-out', open ? 'w-56' : 'w-[52px]')}>
      {list(MUSIC)}
      <div className="relative h-9 shrink-0">
        <h2 className={cn('absolute bottom-1.5 left-2 type-eyebrow whitespace-nowrap text-fg-quaternary transition-opacity', !open && 'opacity-0')}>Organize</h2>
        <hr className={cn('absolute inset-x-1.5 top-1/2 border-line transition-opacity', open && 'opacity-0')} />
      </div>
      {list(ORGANIZE)}
      <span className="flex-1" />
      {list(TOOLS)}
    </nav>
  )
}

function Item({ place: { route, label, icon: Icon }, open }: { place: Place; open: boolean }) {
  const here = useRoute().route === route
  const status = useStatus().data
  const toReview = route === 'changes' ? (status?.to_review ?? 0) : 0
  const faded = cn('transition-opacity', !open && 'opacity-0')
  const button = (
    <button
      type="button"
      aria-current={here ? 'page' : undefined}
      onClick={() => go(route)}
      className={cn(
        'group relative flex h-[30px] shrink-0 items-center gap-2 rounded-md px-2 type-ui whitespace-nowrap transition-colors ease-out',
        here ? 'bg-surface-3 text-fg' : 'text-fg-secondary hover:bg-surface-2 hover:text-fg',
      )}
    >
      <Icon weight={here ? 'fill' : 'regular'} className={cn('shrink-0', here ? 'text-fg' : 'text-fg-tertiary group-hover:text-fg')} />
      <span className={faded}>{label}</span>
      {route === 'ipod' && status?.ipod?.connected && <Dot state="good" className={cn('absolute right-3', !open && 'top-1.5 right-1.5')} />}
      {toReview > 0 && (
        <>
          <span className={cn('absolute right-2 rounded-[4px] bg-brand-muted px-1.5 type-meta font-ui text-fg', faded)}>{toReview}<span className="sr-only"> to review</span></span>
          <span aria-hidden className={cn('absolute top-1.5 right-1.5 size-1.5 rounded-full bg-brand transition-opacity', open && 'opacity-0')} />
        </>
      )}
    </button>
  )
  // The tooltip is always there, but only says anything when the words are hidden.
  return <Tooltip text={toReview ? `${label}, ${toReview} to review` : label} side="right" off={open}>{button}</Tooltip>
}
