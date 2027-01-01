import { useMemo, useState } from 'react'
import type { Song, TagProblem } from '../../api/client'
import { useSongs, useTagProblems } from '../../api/queries'
import { Empty, Loading, Page } from '../../components/Page'
import { SongTable } from '../../components/SongTable'
import { number, songs as songCount } from '../../lib/format'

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
  const [picked, setPicked] = useState<Kind | null>(null)
  const byId = useMemo(() => new Map(songs?.map((song) => [song.id, song])), [songs])
  const present = KINDS.map((item) => ({ ...item, found: problems.data?.filter((p) => p.kind === item.kind) ?? [] })).filter((item) => item.found.length)
  const chosen = present.find((item) => item.kind === picked) ?? present[0]

  if (problems.error) return <Page title="Tag problems"><Empty title="Tags couldn’t be checked">{problems.error.message}</Empty></Page>
  if (!problems.data || !songs) return <Page title="Tag problems"><Loading>Checking your tags</Loading></Page>
  if (!chosen) return <Page title="Tag problems"><Empty title={songs.length ? 'Your tags are in order' : 'No songs to check yet'} /></Page>

  const grouped = chosen.kind === 'split_album' || chosen.kind === 'artist_spelling'
  return (
    <Page title="Tag problems" intro="What’s missing or inconsistent in your library. You can ask Claude about any of these.">
      <div className="grid min-h-0 flex-1 grid-cols-[14rem_minmax(0,1fr)] border-t border-line">
        <nav aria-label="Kinds of problem" className="scroll-area border-r border-line py-2">
          {present.map((item) => (
            <button
              key={item.kind}
              type="button"
              aria-current={item.kind === chosen.kind}
              onClick={() => setPicked(item.kind)}
              className={`flex w-full items-baseline justify-between px-4 py-1.5 text-left -outline-offset-2 ${item.kind === chosen.kind ? 'bg-lit-dim font-semibold' : 'hover:bg-face-alt'}`}
            >
              {item.label}
              <span className="text-sm font-normal text-ink-soft">
                {number(['split_album', 'artist_spelling'].includes(item.kind) ? item.found.length : item.found.reduce((sum, p) => sum + p.song_ids.length, 0))}
              </span>
            </button>
          ))}
        </nav>
        <section aria-label={chosen.label} className="flex min-h-0 flex-col">
          <p className="px-5 py-3 text-ink-soft">{chosen.why}</p>
          {grouped ? <Clashes problems={chosen.found} songs={byId} /> : <Affected key={chosen.kind} problems={chosen.found} songs={byId} label={chosen.label} />}
        </section>
      </div>
    </Page>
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
