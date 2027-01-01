import { useVirtualizer } from '@tanstack/react-virtual'
import { useEffect, useId, useRef, type KeyboardEvent } from 'react'
import { number } from '../lib/format'
import type { Group } from '../lib/songs'
import { Cover } from './Cover'

/** One level of the drill-down. The first row, `all`, is every group at once. */
export function ColumnList({ label, all, groups, value, onChange, covers = false }: {
  label: string
  all: string
  groups: Group[]
  value: string | null
  onChange: (key: string | null) => void
  covers?: boolean
}) {
  const rowHeight = covers ? 54 : 32
  const scroller = useRef<HTMLDivElement>(null)
  const id = useId()
  // eslint-disable-next-line react-hooks/incompatible-library -- nothing memoized reads it
  const rows = useVirtualizer({
    count: groups.length + 1,
    getScrollElement: () => scroller.current,
    estimateSize: (index) => (index === 0 ? 32 : rowHeight),
    overscan: 10,
  })
  const index = value === null ? 0 : groups.findIndex((group) => group.key === value) + 1
  const indexRef = useRef(index)
  indexRef.current = index

  useEffect(() => {
    rows.scrollToIndex(indexRef.current)
    // Only when the list itself changes; moving within it scrolls as it goes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [groups])

  const select = (next: number) => {
    onChange(next === 0 ? null : (groups[next - 1]?.key ?? null))
    rows.scrollToIndex(next)
  }
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const last = groups.length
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
      if (wrapped >= 0) select(wrapped + 1)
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
      className="narrow scroll-area group min-h-0 border-r border-line outline-none"
    >
      <div style={{ height: rows.getTotalSize() }} className="relative">
        {rows.getVirtualItems().map((row) => {
          const group = groups[row.index - 1]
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
              style={{ height: row.size, transform: `translateY(${row.start}px)` }}
              className={`absolute inset-x-0 top-0 flex items-center gap-2.5 px-4 ${selected ? 'bg-lit-dim group-focus:bg-lit group-focus:text-lit-ink' : 'hover:bg-face-alt'}`}
            >
              {!group ? (
                <span className="font-semibold">{all}</span>
              ) : (
                <>
                  {covers && <Cover song={group.songs.find((song) => song.has_artwork && song.in_library)} size={42} />}
                  <span className="min-w-0 flex-1">
                    <span className={`block truncate ${group.name ? '' : 'text-hold group-focus:text-inherit'}`} title={group.name}>
                      {group.name || (covers ? 'No album' : 'No artist')}
                    </span>
                    {covers && <span className="block truncate text-sm opacity-75">{group.detail}</span>}
                  </span>
                  {!covers && <span className="text-sm opacity-75">{number(group.songs.length)}</span>}
                </>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
