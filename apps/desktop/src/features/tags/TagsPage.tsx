import { useMemo, useState } from 'react'
import type { Song, TagProblem } from '../../api/client'
import { useCleanupActions, useFoundOnline, useOnline, useSongs, useStatus, useTagProblems } from '../../api/queries'
import { Button } from '../../components/Button'
import { Empty, Loading, Page } from '../../components/Page'
import { SongTable } from '../../components/SongTable'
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
  const songs = useSongs().data
  const [picked, setPicked] = useState<Kind | 'found' | null>(null)
  const found = useFoundOnline().data?.found.length ?? 0
  const looking = useStatus().data?.jobs.some((job) => job.kind === 'lookup')
  const byId = useMemo(() => new Map(songs?.map((song) => [song.id, song])), [songs])
  const present = KINDS.map((item) => ({ ...item, found: problems.data?.filter((p) => p.kind === item.kind) ?? [] })).filter((item) => item.found.length)
  const showFound = picked === 'found' && (found > 0 || looking)
  const chosen = present.find((item) => item.kind === picked) ?? present[0]

  if (problems.error) return <Page title="Tag problems"><Empty title="Tags couldn’t be checked">{problems.error.message}</Empty></Page>
  if (!problems.data || !songs) return <Page title="Tag problems"><Loading>Checking your tags</Loading></Page>
  if (!chosen) return <Page title="Tag problems"><Empty title={songs.length ? 'Your tags are in order' : 'No songs to check yet'} /></Page>

  const grouped = chosen.kind === 'split_album' || chosen.kind === 'artist_spelling'
  return (
    <Page
      title="Tag problems"
      intro="What’s missing or inconsistent in your library. You can ask Claude about any of these."
      actions={<Button quiet onClick={() => go('settings')}>Tidy by rules</Button>}
    >
      <div className="grid min-h-0 flex-1 grid-cols-[14rem_minmax(0,1fr)] border-t border-line">
        <nav aria-label="Kinds of problem" className="scroll-area border-r border-line py-2">
          {(found > 0 || looking) && (
            <button
              type="button"
              aria-current={showFound}
              onClick={() => setPicked('found')}
              className={`mb-2 flex w-full items-baseline justify-between border-b border-line px-4 pt-1 pb-2.5 text-left -outline-offset-2 ${showFound ? 'bg-lit-dim font-semibold' : 'hover:bg-face-alt'}`}
            >
              Found online
              <span className="text-sm font-normal text-ink-soft">{looking ? 'Looking' : number(found)}</span>
            </button>
          )}
          {present.map((item) => (
            <button
              key={item.kind}
              type="button"
              aria-current={!showFound && item.kind === chosen.kind}
              onClick={() => setPicked(item.kind)}
              className={`flex w-full items-baseline justify-between px-4 py-1.5 text-left -outline-offset-2 ${!showFound && item.kind === chosen.kind ? 'bg-lit-dim font-semibold' : 'hover:bg-face-alt'}`}
            >
              {item.label}
              <span className="text-sm font-normal text-ink-soft">
                {number(['split_album', 'artist_spelling'].includes(item.kind) ? item.found.length : item.found.reduce((sum, p) => sum + p.song_ids.length, 0))}
              </span>
            </button>
          ))}
        </nav>
        <section aria-label={showFound ? 'Found online' : chosen.label} className="flex min-h-0 flex-col">
          {showFound ? <FoundOnline songs={byId} /> : (
            <>
              <div className="flex items-center gap-4 px-5 py-3">
                <p className="mr-auto text-ink-soft">{chosen.why}</p>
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
  if (!online.musicbrainz && !online.acoustid) return <Button quiet onClick={() => go('settings')}>Set up online lookup</Button>
  const some = ids.slice(0, AT_ONCE)
  return (
    <>
      {lookUp.error && <span role="alert" className="text-hold">{lookUp.error.message}</span>}
      <Button quiet className="shrink-0" disabled={lookUp.isPending} onClick={() => lookUp.mutate(some, { onSuccess: onStart })}>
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
    <ul className="scroll-area min-h-0 flex-1 px-5 pb-5">
      {problems.map((problem) => {
        const members = problem.song_ids.flatMap((id) => songs.get(id) ?? [])
        const uses = (value: string) =>
          members.filter((song) => (problem.kind === 'split_album' ? song.album_artist || song.artist : song.artist) === value).length
        return (
          <li key={problem.song_ids.join()} className="border-t border-line py-3">
            <h2 className="font-semibold">{problem.subject}</h2>
            <ul className="narrow mt-1 grid gap-x-6 sm:grid-cols-2 xl:grid-cols-3">
              {problem.values.map((value) => (
                <li key={value} className="flex justify-between gap-3">
                  <span className="truncate" title={value}>{value || 'Empty'}</span>
                  <span className="shrink-0 text-ink-soft">{songCount(uses(value))}</span>
                </li>
              ))}
            </ul>
          </li>
        )
      })}
    </ul>
  )
}
