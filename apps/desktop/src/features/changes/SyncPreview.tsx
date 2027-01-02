import { ArrowsClockwise, MinusCircle, PencilSimple, PlusCircle, WarningCircle, type Icon } from '@phosphor-icons/react'
import type { BatchDetail, BatchItem, Status } from '../../api/client'
import { Parts } from '../../components/charts'
import { cn } from '../../lib/cn'
import { gigabytes, number, songs as songCount, videos as videoCount } from '../../lib/format'

export interface Part {
  id: string
  label: string
  icon: Icon
  ink: string
  holds: (item: BatchItem) => boolean
}

const PARTS: Part[] = [
  { id: 'add', label: 'Add', icon: PlusCircle, ink: 'text-success', holds: (item) => item.kind === 'ipod_add' },
  { id: 'convert', label: 'Convert to MP3 first', icon: ArrowsClockwise, ink: 'text-info', holds: (item) => item.kind === 'ipod_add' && Boolean(item.after.convert) },
  { id: 'change', label: 'Update tags', icon: PencilSimple, ink: 'text-brand-strong', holds: (item) => item.kind === 'ipod_edit' },
  { id: 'remove', label: 'Remove', icon: MinusCircle, ink: 'text-danger', holds: (item) => item.kind === 'ipod_remove' },
]

/** Changes that send or take away songs, where room on the iPod matters. */
export const isSync = (batch: BatchDetail) => batch.contents.some((item) => item.kind === 'ipod_add' || item.kind === 'ipod_remove')

export interface Room {
  adding: number
  removing: number
  free: number
  capacity: number
  /** Below zero when it doesn't fit. Songs are added before any are removed. */
  left: number
  fits: boolean
}

/** The same sums the service does before it starts. Null when the iPod isn't there to ask. */
export function roomFor(batch: BatchDetail, ipod: Status['ipod'] | undefined): Room | null {
  if (!ipod?.connected || !ipod.capacity_bytes) return null
  const size = (kind: BatchItem['kind']) => batch.contents.reduce((sum, item) => sum + (item.selected && item.kind === kind ? item.size : 0), 0)
  const adding = size('ipod_add')
  const left = ipod.free_bytes - adding - batch.spare_bytes
  return { adding, removing: size('ipod_remove'), free: ipod.free_bytes, capacity: ipod.capacity_bytes, left, fits: !adding || left >= 0 }
}

/** What a sync would do and whether it fits, before anything happens. */
export function SyncPreview({ batch, room, part, onPart }: { batch: BatchDetail; room: Room | null; part: Part | null; onPart: (part: Part | null) => void }) {
  const films = batch.contents.every((item) => item.after.video)
  const count = films ? videoCount : songCount
  return (
    <section aria-label="Sync preview" className="rounded-lg border border-line bg-surface-2 p-3">
      <div className="grid grid-cols-[repeat(auto-fit,minmax(8.5rem,1fr))] gap-2">
        {PARTS.map((one) => {
          const items = batch.contents.filter(one.holds)
          const ticked = items.filter((item) => item.selected).length
          if (!items.length) return null
          const on = part?.id === one.id
          return (
            <button key={one.id} type="button" aria-pressed={on} onClick={() => onPart(on ? null : one)} className={cn('rounded-md border px-3 py-2 text-left transition-colors ease-out', on ? 'border-brand-border bg-brand-muted' : 'border-line bg-surface-1 hover:border-line-strong')}>
              <span className="flex items-center gap-1.5 type-meta text-fg-secondary"><one.icon weight="fill" size={14} className={cn('shrink-0', one.ink)} />{one.label}</span>
              <span className="mt-0.5 block type-title text-fg">{number(ticked)}</span>
              <span className="block type-meta text-fg-tertiary">{ticked < items.length ? `of ${count(items.length)}, rest not ticked` : count(ticked).split(' ')[1]}</span>
            </button>
          )
        })}
      </div>
      {room ? (
        <div className="mt-3">
          <Parts
            label="Room on the iPod after this"
            parts={[
              { key: 'used', name: 'On it now', value: room.capacity - room.free, shown: gigabytes(room.capacity - room.free), color: 'bg-fg-quaternary' },
              { key: 'adding', name: 'This sync', value: room.adding, shown: gigabytes(room.adding), color: room.fits ? 'bg-chart-3' : 'bg-danger' },
              { key: 'free', name: 'Free after', value: Math.max(0, room.free - room.adding), shown: gigabytes(Math.max(0, room.free - room.adding)), color: 'bg-surface-4' },
            ]}
          />
          <p role={room.fits ? 'status' : 'alert'} className={cn('mt-2 flex items-start gap-1.5 type-ui', room.fits ? 'text-success' : 'text-danger')}>
            {!room.fits && <WarningCircle weight="fill" className="mt-px shrink-0" />}
            {room.fits ? 'It fits.' : `It doesn’t fit. Untick ${films ? 'videos' : 'songs'} until ${gigabytes(-room.left)} less is being added.`}
            {room.fits && room.removing > 0 && <span className="font-normal text-fg-tertiary">Removing songs then frees {gigabytes(room.removing)} more.</span>}
          </p>
        </div>
      ) : <p className="mt-3 type-meta text-fg-tertiary">Connect the iPod to see whether this fits.</p>}
    </section>
  )
}
