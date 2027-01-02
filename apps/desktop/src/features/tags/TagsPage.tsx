import { Tag } from '@phosphor-icons/react'
import { useMemo, useState } from 'react'
import type { Song, TagProblem } from '../../api/client'
import { lost, useCleanupActions, useFoundOnline, useOnline, useSongs, useStatus, useTagProblems } from '../../api/queries'
import { Button } from '../../components/ui/button'
import { Empty, Failed, Loading, Page } from '../../components/Page'
import { SongTable } from '../../components/SongTable'
import { cn } from '../../lib/cn'
import { number, songs as songCount } from '../../lib/format'
import { go } from '../../lib/route'
import { FoundOnline } from './FoundOnline'
import { SplitAlbums } from './SplitAlbums'

type Kind = TagProblem['kind']
const KINDS: { kind: Kind; label: string; why: string }[] = [
  { kind: 'split_album', label: 'Split albums', why: 'One album filed under several album artists. The iPod shows each as a separate album.' },
  { kind: 'artist_spelling', label: 'Artist spellings', why: 'One artist written more than one way. The iPod lists each spelling separately.' },
  { kind: 'missing_artwork', label: 'No artwork', why: 'These show a blank sleeve in Cover Flow.' },
  { kind: 'missing_title', label: 'No title', why: 'The iPod can’t name these songs.' },
  { kind: 'missing_artist', label: 'No artist', why: 'You won’t find these under Artists on the iPod.' },
  { kind: 'missing_album', label: 'No album', why: 'You won’t find these under Albums on the iPod.' },
  { kind: 'missing_album_artist', label: 'No album artist', why: 'Redock uses the song’s artist instead, which can split an album with guests.' },
  { kind: 'missing_genre', label: 'No genre', why: 'You won’t find these under Genres on the iPod.' },
  { kind: 'missing_year', label: 'No year', why: 'The release year is empty.' },
  { kind: 'missing_track_number', label: 'No track number', why: 'These albums can play out of order.' },
  { kind: 'spacing', label: 'Extra spaces', why: 'A tag has spaces at its ends or doubled inside. The iPod may sort it wrongly.' },
]

export function TagsPage() {
  const problems = useTagProblems()
  const allSongs = useSongs()
  const songs = allSongs.data
  const [picked, setPicked] = useState<Kind | 'found' | null>(null)
  const found = useFoundOnline().data?.found.length ?? 0
  const looking = useStatus().data?.jobs.some((job) => job.kind === 'lookup')
  const byId = useMemo(() => new Map(songs?.map((song) => [song.id, song])), [songs])
  const present = KINDS.map((item) => ({ ...item, found: problems.data?.filter((p) => p.kind === item.kind) ?? [] })).filter((item) => item.found.length)
  const showFound = picked === 'found' && (found > 0 || looking)
  const chosen = present.find((item) => item.kind === picked) ?? present[0]

  const frame = {
    title: 'Tag problems',
    intro: 'What’s missing or inconsistent in your library. You can ask an assistant about any of these.',
    actions: <Button variant="secondary" onClick={() => go('settings', 'tags')}>Tidy by rules</Button>,
  }
  const missing = lost(problems, allSongs)
  if (missing.length) return <Page {...frame}><Failed title="Tags couldn’t be checked" of={missing} /></Page>
  if (!problems.data || !songs) return <Page {...frame}><Loading>Checking your tags</Loading></Page>
  if (!chosen) return <Page {...frame}><Empty {...(songs.length ? { tone: 'good' } : { icon: Tag })} title={songs.length ? 'Your tags are in order' : 'No songs to check yet'}>{songs.length ? 'Redock looks again after every scan.' : 'Redock checks them once it has read your music folder.'}</Empty></Page>

  const grouped = chosen.kind === 'split_album' || chosen.kind === 'artist_spelling'
  return (
    <Page {...frame}>
      <div className="grid min-h-0 flex-1 mt-1 grid-cols-[13rem_minmax(0,1fr)] border-t border-line-subtle">
        <nav aria-label="Kinds of problem" className="scroll-area space-y-px border-r border-line-subtle p-1.5">
          {(found > 0 || looking) && (
            <button
              type="button"
              aria-current={showFound}
              onClick={() => setPicked('found')}
              className={cn('flex h-[30px] w-full items-center justify-between gap-2 rounded-md px-2.5 text-left type-ui -outline-offset-2 transition-colors ease-out', showFound ? 'bg-surface-3 text-fg' : 'hover:bg-surface-2 hover:text-fg')}
            >
              Found online
              <span className="type-meta text-fg-tertiary">{looking ? 'Looking' : number(found)}</span>
            </button>
          )}
          {present.map((item) => (
            <button
              key={item.kind}
              type="button"
              aria-current={!showFound && item.kind === chosen.kind}
              onClick={() => setPicked(item.kind)}
              className={cn('flex h-[30px] w-full items-center justify-between gap-2 rounded-md px-2.5 text-left type-ui -outline-offset-2 transition-colors ease-out', !showFound && item.kind === chosen.kind ? 'bg-surface-3 text-fg' : 'hover:bg-surface-2 hover:text-fg')}
            >
              {item.label}
              <span className="type-meta text-fg-tertiary">
                {number(['split_album', 'artist_spelling'].includes(item.kind) ? item.found.length : item.found.reduce((sum, p) => sum + p.song_ids.length, 0))}
              </span>
            </button>
          ))}
        </nav>
        <section aria-label={showFound ? 'Found online' : chosen.label} className="flex min-h-0 flex-col">
          {showFound ? <FoundOnline songs={byId} /> : (
            <>
              <div className="flex items-center gap-4 px-4 py-2.5">
                <p className="mr-auto type-body">{chosen.why}</p>
                {!grouped && <LookUp ids={chosen.found.flatMap((problem) => problem.song_ids)} onStart={() => setPicked('found')} />}
              </div>
              {chosen.kind === 'split_album' ? <SplitAlbums /> : grouped ? <Clashes problems={chosen.found} songs={byId} /> : <Affected key={chosen.kind} problems={chosen.found} songs={byId} label={chosen.label} />}
            </>
          )}
        </section>
      </div>
    </Page>
  )
}

const AT_ONCE = 300

/** Asks the services the owner turned on. Long lists go in parts. */
function LookUp({ ids, onStart }: { ids: string[]; onStart: () => void }) {
  const online = useOnline().data
  const { lookUp } = useCleanupActions()
  if (!online) return null
  if (!online.musicbrainz && !online.acoustid) return <Button variant="secondary" onClick={() => go('settings', 'online')}>Set up online lookup</Button>
  const some = ids.slice(0, AT_ONCE)
  return (
    <>
      {lookUp.error && <span role="alert" className="text-danger">{lookUp.error.message}</span>}
      <Button variant="secondary" className="shrink-0" disabled={lookUp.isPending} onClick={() => lookUp.mutate(some, { onSuccess: onStart })}>
        Look up {some.length < ids.length ? `the first ${number(some.length)}` : songCount(some.length)} online
      </Button>
    </>
  )
}

function Affected({ problems, songs, label }: { problems: TagProblem[]; songs: Map<string, Song>; label: string }) {
  const affected = useMemo(() => problems.flatMap((p) => p.song_ids.flatMap((id) => songs.get(id) ?? [])), [problems, songs])
  return <SongTable songs={affected} label={label} />
}

function Clashes({ problems, songs }: { problems: TagProblem[]; songs: Map<string, Song> }) {
  return (
    <ul className="scroll-area min-h-0 flex-1 px-4 pb-4">
      {problems.map((problem) => {
        const members = problem.song_ids.flatMap((id) => songs.get(id) ?? [])
        const uses = (value: string) =>
          members.filter((song) => (problem.kind === 'split_album' ? song.album_artist || song.artist : song.artist) === value).length
        return (
          <li key={problem.song_ids.join()} className="border-t border-line-subtle py-3">
            <h2 className="type-section text-fg">{problem.subject}</h2>
            <ul className="mt-1 grid gap-x-6 sm:grid-cols-2 xl:grid-cols-3">
              {problem.values.map((value) => (
                <li key={value} className="flex justify-between gap-3">
                  <span className="truncate" title={value}>{value || 'Empty'}</span>
                  <span className="shrink-0 text-fg-tertiary">{songCount(uses(value))}</span>
                </li>
              ))}
            </ul>
          </li>
        )
      })}
    </ul>
  )
}
