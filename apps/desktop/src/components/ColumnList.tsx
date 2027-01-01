import { useVirtualizer } from '@tanstack/react-virtual'
import { useEffect, useId, useRef, type KeyboardEvent } from 'react'
import { cn } from '../lib/cn'
import { number } from '../lib/format'
import type { Group } from '../lib/songs'
import { Cover } from './Cover'
import { MenuButton } from './SongMenu'
import { useSongMenu } from './songMenuContext'

/** One level of the drill-down. The first row, `all`, is every group at once. */
export function ColumnList({ label, all, faces = false, groups, value, onChange, covers = false }: {
  label: string
  /** Left out when one group is always chosen. */
  all?: string
  /** A round picture beside each name. */
  faces?: boolean
  groups: Group[]
  value: string | null
  onChange: (key: string | null) => void
  covers?: boolean
}) {
  const rowHeight = covers ? 48 : faces ? 40 : 30
  const openMenu = useSongMenu()
  const first = all === undefined ? 0 : 1
  const scroller = useRef<HTMLDivElement>(null)
  const id = useId()
  // eslint-disable-next-line react-hooks/incompatible-library -- nothing memoized reads it
  const rows = useVirtualizer({
    count: groups.length + first,
    getScrollElement: () => scroller.current,
    estimateSize: (index) => (index < first ? 30 : rowHeight),
    overscan: 10,
  })
  const index = value === null ? 0 : groups.findIndex((group) => group.key === value) + first
  const indexRef = useRef(index)
  indexRef.current = index

  useEffect(() => {
    rows.scrollToIndex(indexRef.current)
    // Only when the list itself changes; moving within it scrolls as it goes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [groups])

  const select = (next: number) => {
    onChange(next < first ? null : (groups[next - first]?.key ?? null))
    rows.scrollToIndex(next)
  }
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const last = groups.length - 1 + first
    const target = { ArrowDown: index + 1, ArrowUp: index - 1, PageDown: index + 12, PageUp: index - 12, Home: 0, End: last }[event.key]
    if (target !== undefined) {
      event.preventDefault()
      select(Math.max(0, Math.min(last, target)))
    } else if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
      // Right goes deeper and left comes back, like the iPod's own menus.
      const lists = [...document.querySelectorAll<HTMLElement>('main [role=listbox]')]
      const next = lists[lists.indexOf(event.currentTarget) + (event.key === 'ArrowRight' ? 1 : -1)]
      if (next) {
        event.preventDefault()
        next.focus()
      }
    } else if (event.key.length === 1 && /\S/.test(event.key) && !event.ctrlKey && !event.metaKey) {
      const found = groups.findIndex((group, i) => i >= index && group.name.toLowerCase().startsWith(event.key.toLowerCase()))
      const wrapped = found >= 0 ? found : groups.findIndex((group) => group.name.toLowerCase().startsWith(event.key.toLowerCase()))
      if (wrapped >= 0) select(wrapped + first)
    }
  }

  return (
    <div
      ref={scroller}
      role="listbox"
      aria-label={label}
      aria-activedescendant={`${id}-${index}`}
      tabIndex={0}
      onKeyDown={onKeyDown}
      className="scroll-area group min-h-0 border-r border-line-subtle p-1.5 outline-none"
    >
      <div style={{ height: rows.getTotalSize() }} className="relative">
        {rows.getVirtualItems().map((row) => {
          const group = groups[row.index - first]
          const selected = row.index === index
          return (
            // eslint-disable-next-line jsx-a11y/click-events-have-key-events -- keys are handled by the list
            <div
              key={row.key}
              id={`${id}-${row.index}`}
              role="option"
              tabIndex={-1}
              aria-selected={selected}
              onClick={() => select(row.index)}
              onContextMenu={(event) => {
                if (!group) return
                event.preventDefault()
                openMenu({ songs: group.songs, name: group.name || (covers ? 'No album' : 'No artist') }, event)
              }}
              style={{ height: row.size, transform: `translateY(${row.start}px)` }}
              className={cn('absolute inset-x-0 top-0 flex items-center gap-2.5 rounded-md px-2 group/line', selected ? 'bg-surface-3 text-fg group-focus:bg-brand-muted' : 'hover:bg-surface-2')}
            >
              {!group ? (
                <span className="type-ui">{all}</span>
              ) : (
                <>
                  {faces && <span className="overflow-hidden rounded-full [&>*]:rounded-full"><Cover song={group.songs.find((song) => song.has_artwork && song.in_library)} size={28} /></span>}
                  {covers && <Cover song={group.songs.find((song) => song.has_artwork && song.in_library)} size={36} />}
                  <span className="min-w-0 flex-1">
                    <span className={cn('block truncate type-ui', !group.name && 'text-fg-tertiary italic')} title={group.name}>
                      {group.name || (covers ? 'No album' : 'No artist')}
                    </span>
                    {covers && <span className="block truncate type-meta text-fg-tertiary">{group.detail}</span>}
                  </span>
                  {!covers && <span className="type-meta text-fg-tertiary group-hover/line:hidden">{number(group.songs.length)}</span>}
                  <MenuButton quiet label={group.name} songs={group.songs} name={group.name || (covers ? 'No album' : 'No artist')} className="hidden group-hover/line:inline-flex hover:bg-surface-4" />
                </>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
