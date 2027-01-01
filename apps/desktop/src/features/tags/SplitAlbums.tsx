import { useState } from 'react'
import { useCleanupActions, useSplitAlbums } from '../../api/queries'
import { Button } from '../../components/ui/button'
import { Empty, Loading } from '../../components/Page'
import { Radio } from '../../components/ui/check'
import { cn } from '../../lib/cn'
import { songs as songCount } from '../../lib/format'
import { go } from '../../lib/route'

/** Redock never picks. It shows the real names and how many songs each fits. */
export function SplitAlbums() {
  const albums = useSplitAlbums()
  if (albums.error) return <Empty wrong title="Albums couldn’t be checked">{albums.error.message}</Empty>
  if (!albums.data) return <Loading>Comparing albums</Loading>
  return (
    <ul className="scroll-area min-h-0 flex-1 px-4 pb-4">
      {albums.data.map((album) => <Album key={album.song_ids.join()} {...album} />)}
    </ul>
  )
}

const ROLES = { composer: 'Composer', first_artist: 'First artist' } as const

function Album({ album, song_ids, names, options }: NonNullable<ReturnType<typeof useSplitAlbums>['data']>[number]) {
  const { chooseAlbumArtist } = useCleanupActions()
  const [choice, setChoice] = useState<string | null>(null)
  const [other, setOther] = useState('')
  const name = choice === 'other' ? other.trim() : choice
  const unique = options.filter((option, index) => options.findIndex((o) => o.name === option.name) === index)
  const box = 'flex h-[30px] items-center gap-2 rounded-md border px-2.5 type-ui transition-colors ease-out has-focus-visible:outline-2 has-focus-visible:outline-brand'
  const look = (on: boolean) => cn(box, on ? 'border-brand-border bg-brand-muted text-fg' : 'border-line bg-fill hover:border-line-strong hover:bg-fill-hover')
  return (
    <li className="border-t border-line-subtle py-3">
      <form onSubmit={(event) => { event.preventDefault(); if (name) chooseAlbumArtist.mutate({ songIds: song_ids, albumArtist: name }, { onSuccess: ({ batch_id }) => go('changes', batch_id) }) }}>
        <fieldset>
          <legend className="type-section text-fg">{album}</legend>
          <p className="truncate type-meta text-fg-tertiary" title={names.join('; ')}>{songCount(song_ids.length)}, now under {names.join('; ')}</p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            {unique.map((option) => (
              <label key={option.role} className={look(choice === option.name)}>
                <Radio name={`artist-${song_ids[0]}`} checked={choice === option.name} onChange={() => setChoice(option.name)} />
                <span>{option.name} <span className="type-meta text-fg-tertiary">{ROLES[option.role]}, {songCount(option.songs)}</span></span>
              </label>
            ))}
            <label className={look(choice === 'other')}>
              <Radio name={`artist-${song_ids[0]}`} checked={choice === 'other'} onChange={() => setChoice('other')} />
              <span className="sr-only">Another name</span>
              <input value={other} placeholder="Another name" aria-label={`Another album artist for ${album}`} onFocus={() => setChoice('other')} onChange={(event) => setOther(event.target.value)} className="w-44 bg-transparent outline-none select-text placeholder:italic" />
            </label>
            <Button variant="secondary" type="submit" className="ml-auto" disabled={!name || chooseAlbumArtist.isPending}>Review</Button>
          </div>
          {chooseAlbumArtist.error && <p role="alert" className="mt-2 text-danger">{chooseAlbumArtist.error.message}</p>}
        </fieldset>
      </form>
    </li>
  )
}
