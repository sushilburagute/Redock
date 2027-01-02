import { ArrowCounterClockwise, Check } from '@phosphor-icons/react/ssr'
import { useState } from 'react'
import { Heading } from './Heading'
import { IPod } from './IPod'

const SONGS = [
  { title: 'I Feel It Coming', artist: 'The Weeknd', cover: 'starboy', change: 'Add', before: 'Only in your library', after: 'Also on the iPod' },
  { title: 'Wake Me Up', artist: 'Avicii', cover: 'true', change: 'Add', before: 'Only in your library', after: 'Also on the iPod' },
  { title: 'Saadda Haq', artist: 'Mohit Chauhan', cover: 'rockstar', change: 'Artist', before: 'mohit chauhan', after: 'Mohit Chauhan' },
  { title: 'Tum Se Hi (Remix)', artist: 'Pritam', cover: 'jab-we-met', change: 'Remove', before: 'Only on the iPod', after: 'Copied to your library, then removed' },
] as const
type Title = (typeof SONGS)[number]['title']

const songs = (count: number) => `${count} ${count === 1 ? 'song' : 'songs'}`

/** A small working copy of the app's review. The iPod beside it changes only after Approve. */
export function Approval() {
  // As in the app, a song that would leave the iPod starts without a tick.
  const [ticked, setTicked] = useState<ReadonlySet<Title>>(new Set(['I Feel It Coming', 'Wake Me Up', 'Saadda Haq']))
  const [done, setDone] = useState(false)
  const did = (title: Title) => done && ticked.has(title)
  const toggle = (title: Title) => setTicked((now) => {
    const next = new Set(now)
    if (!next.delete(title)) next.add(title)
    return next
  })
  const onIPod = SONGS.filter(({ title, change }) => (change === 'Add' ? did(title) : change === 'Remove' ? !did(title) : true))

  return (
    <section id="features" aria-labelledby="approval" className="mx-auto max-w-[90rem] scroll-mt-16 px-5 py-20 sm:px-8 lg:px-11 lg:py-32">
      <Heading id="approval" lines={['See every change.', 'Then say yes.']} />
      <p className="mt-6 max-w-[34rem] type-lead text-pretty text-fg-tertiary">
        Redock lists what it wants to do, song by song, and waits. Nothing is written until you approve it, and you can undo it later. Try it.
      </p>
      <div className="mt-12 grid items-center gap-12 lg:mt-16 lg:grid-cols-[minmax(0,1fr)_auto] lg:gap-20 xl:pr-16">
        <div className="overflow-hidden rounded-xl border border-line-strong bg-surface">
          <div className="flex min-h-16 flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3 sm:px-5">
            <div>
              <h3 className="type-term">Sync the iPod with my library</h3>
              <p role="status" className={`text-[0.8125rem] leading-5 ${done ? 'text-success' : 'text-fg-tertiary'}`}>{done ? 'Everything here was changed and checked.' : 'Nothing has changed yet.'}</p>
            </div>
            <button
              type="button"
              disabled={!ticked.size}
              onClick={() => setDone(!done)}
              className={`flex h-10 items-center gap-2 rounded-lg px-4 text-[0.9375rem] font-[590] transition-[background-color,scale] ease-out active:scale-[0.98] disabled:opacity-45 ${done ? 'border border-line-strong hover:bg-surface-over' : 'bg-brand text-white enabled:hover:bg-brand-over'}`}
            >
              {done ? <><ArrowCounterClockwise size={16} weight="bold" aria-hidden />Undo</> : <><Check size={16} weight="bold" aria-hidden />Approve {songs(ticked.size)}</>}
            </button>
          </div>
          <ul>
            {SONGS.map(({ title, artist, cover, change, before, after }) => (
              <li key={title} className="border-b border-line last:border-0">
                <div className={`relative grid grid-cols-[1.25rem_2.5rem_minmax(0,1fr)] items-center gap-x-3.5 gap-y-1 px-4 py-3 transition-opacity ease-out sm:grid-cols-[1.25rem_2.5rem_minmax(0,1fr)_minmax(0,1.25fr)] sm:px-5 ${done ? '' : 'hover:bg-surface-over/50'} ${done && !ticked.has(title) ? 'opacity-45' : ''}`}>
                  <input id={`song-${cover}`} type="checkbox" checked={ticked.has(title)} disabled={done} onChange={() => toggle(title)} className="size-4 accent-brand" />
                  <img src={`/pictures/${cover}.webp`} alt="" width={40} height={40} loading="lazy" className="rounded-[3px]" />
                  <span className="min-w-0">
                    {/* Covers the whole row, so a click anywhere on it counts. */}
                    <label htmlFor={`song-${cover}`} className={`block truncate font-[590] tracking-[-0.012em] after:absolute after:inset-0 ${done ? '' : 'after:cursor-pointer'}`}>{title}</label>
                    <span className="block truncate text-[0.8125rem] leading-5 text-fg-tertiary">{artist}</span>
                  </span>
                  <span className="text-[0.8125rem] leading-5 max-sm:col-start-3">
                    <span className={`block font-[510] ${change === 'Remove' ? 'text-danger' : 'text-fg-secondary'}`}>{change}</span>
                    <span className="block text-fg-tertiary">{before} <span aria-hidden>→</span><span className="sr-only">becomes</span> <span className="text-fg-secondary">{after}</span></span>
                  </span>
                </div>
              </li>
            ))}
          </ul>
        </div>

        <IPod
          label={`The iPod has ${songs(onIPod.length)}`}
          songs={onIPod.map(({ title, artist, cover, change, before }) => ({ title, cover, artist: change === 'Artist' && !did(title) ? before : artist }))}
          className="mx-auto rotate-[4deg]"
        />
      </div>
    </section>
  )
}
