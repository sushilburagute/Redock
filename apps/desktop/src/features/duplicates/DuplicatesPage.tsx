import { useMemo, useState } from 'react'
import type { DuplicateGroup, Song } from '../../api/client'
import { useDuplicates, useSongs, useStatus } from '../../api/queries'
import { Cover } from '../../components/Cover'
import { Empty, Loading, Page } from '../../components/Page'
import { usePlayer } from '../../components/playerContext'
import { Tabs } from '../../components/Tabs'
import { length, number, songs as songCount } from '../../lib/format'

type Kind = DuplicateGroup['kind']
const KINDS: { id: Kind; label: string; meaning: string; none: string }[] = [
  { id: 'same_recording', label: 'Same recording', meaning: 'The audio is the same in each of these. You probably only need one.', none: 'No song is here twice' },
  { id: 'similar_audio', label: 'Similar audio', meaning: 'These sound alike but aren’t identical. Often it’s a remaster, an edit or another rip, so listen before deciding.', none: 'No songs sound alike' },
  { id: 'same_title', label: 'Same title only', meaning: 'Same name and artist, but different audio. Most are live, acoustic or remix versions worth keeping.', none: 'No titles repeat' },
]

export function DuplicatesPage() {
  const groups = useDuplicates()
  const songs = useSongs().data
  const status = useStatus().data
  const [kind, setKind] = useState<Kind>('same_recording')
  const byId = useMemo(() => new Map(songs?.map((song) => [song.id, song])), [songs])
  const waiting = status?.library?.waiting_to_be_heard ?? 0
  const chosen = KINDS.find((item) => item.id === kind)
  const shown = groups.data?.filter((group) => group.kind === kind) ?? []

  return (
    <Page
      title="Duplicates"
      intro={
        waiting > 0
          ? status?.tools.fpcalc
            ? `Redock is still listening to ${songCount(waiting)}, so more may appear.`
            : 'Redock can only compare exact copies and titles. Install Chromaprint to compare songs by sound.'
          : 'Songs that may be in your library more than once.'
      }
    >
      {groups.error ? <Empty title="Duplicates couldn’t be checked">{groups.error.message}</Empty> : !groups.data || !songs ? <Loading>Comparing your songs</Loading> : (
        <Tabs<Kind>
          label="Kind of duplicate"
          value={kind}
          onChange={setKind}
          tabs={KINDS.map(({ id, label }) => ({ id, label, count: groups.data.filter((group) => group.kind === id).length }))}
        >
          {shown.length === 0 ? <Empty title={chosen?.none ?? ''} /> : (
            <div className="scroll-area min-h-0 flex-1 px-6 pb-6">
              <p className="max-w-[68ch] py-3 text-ink-soft">{chosen?.meaning}</p>
              <ul className="flex flex-col gap-5">
                {shown.map((group) => (
                  <li key={group.song_ids.join()}>
                    <Group songs={group.song_ids.flatMap((id) => byId.get(id) ?? [])} />
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Tabs>
      )}
    </Page>
  )
}

function Group({ songs }: { songs: Song[] }) {
  const player = usePlayer()
  return (
    <ul className="narrow border-l-4 border-contact">
      {songs.map((song) => (
        <li key={song.id} className="grid grid-cols-[auto_minmax(0,3fr)_minmax(0,3fr)_3.5rem_8rem_5rem_4rem] items-center gap-x-4 py-1.5 pl-3 odd:bg-face-alt">
          <Cover song={song} size={40} />
          <span className="min-w-0">
            <span className="block truncate font-medium" title={song.title}>{song.title || 'No title'}</span>
            <span className="block truncate text-sm text-ink-soft">{song.artist || 'No artist'}</span>
          </span>
          <span className="min-w-0">
            <span className="block truncate" title={song.album}>{song.album || 'No album'}</span>
            <span className="block truncate text-sm text-ink-soft" title={song.path}>{song.path}</span>
          </span>
          <span className="text-right">{length(song.duration_ms)}</span>
          <span className="text-right">{song.bitrate_kbps} kbps {song.format.toUpperCase()}</span>
          <span className="text-right text-ink-soft">{song.plays === 1 ? '1 play' : `${number(song.plays)} plays`}</span>
          <button type="button" onClick={() => player.play(song)} aria-label={`Play ${song.title} from ${song.album || 'no album'}`} className="justify-self-start rounded-md px-2 py-1 text-lit hover:underline">
            Play
          </button>
        </li>
      ))}
    </ul>
  )
}
