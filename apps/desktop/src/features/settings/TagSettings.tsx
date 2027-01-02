import { useEffect, useState } from 'react'
import { lost, useCleanupActions, useOnline, useStyle, type OnlineChoice, type StyleChoice } from '../../api/queries'
import { Button } from '../../components/ui/button'
import { Checkbox } from '../../components/ui/check'
import { Failed } from '../../components/Page'
import { Input } from '../../components/ui/input'
import { Select } from '../../components/ui/select'
import { FIELD_NAMES, TagText } from '../../components/TagText'
import { songs as songCount } from '../../lib/format'

const SEPARATORS = [[', ', 'Comma: A, B'], ['; ', 'Semicolon: A; B'], [' & ', 'And sign: A & B']] as const
const FEATURING = [['leave', 'Leave where they are'], ['title', 'In the title'], ['artist', 'With the artist']] as const

/** One choice for the whole library, shown on the owner's own songs before it's used. */
export function TagStyle() {
  const style = useStyle()
  const saved = style.data
  const { setStyle, previewStyle, tidy } = useCleanupActions()
  const { mutate: preview, data: shown } = previewStyle
  useEffect(() => { if (saved) preview(saved) }, [saved, preview])
  if (lost(style).length) return <Failed small title="Your tag rules couldn’t be loaded" of={[style]} />
  if (!saved) return null
  const problem = setStyle.error ?? tidy.error ?? previewStyle.error
  const change = (part: Partial<StyleChoice>) => setStyle.mutate({ ...saved, ...part })
  return (
    <section>
      <h2 className="type-section text-fg">How tags are written</h2>
      <div className="mt-2 grid w-fit grid-cols-[auto_auto] items-center gap-x-6 gap-y-2 type-body">
        <label htmlFor="separator">Between artists</label>
        <Select id="separator" className="w-52" value={saved.artist_separator} options={SEPARATORS} onChange={(artist_separator) => change({ artist_separator })} />
        <label htmlFor="featuring">Guest artists (feat.)</label>
        <Select id="featuring" className="w-52" value={saved.featuring} options={FEATURING} onChange={(featuring) => change({ featuring })} />
      </div>
      <Tick label="Drop “Remastered” from titles and albums" checked={saved.drop_remastered} onChange={(drop_remastered) => change({ drop_remastered })} />
      <Tick label="Drop “(Original Motion Picture Soundtrack)” from albums" checked={saved.drop_soundtrack_suffix} onChange={(drop_soundtrack_suffix) => change({ drop_soundtrack_suffix })} />
      {shown && (shown.songs === 0 ? <p className="mt-3 type-body text-fg-tertiary">Your tags already follow these rules.</p> : (
        <div className="mt-3 max-w-3xl">
          <p className="type-body">{songCount(shown.songs)} would change. For example:</p>
          <ul className="mt-1">
            {shown.examples.map((example, index) => (
              <li key={index} className="grid grid-cols-[7rem_minmax(0,1fr)_minmax(0,1fr)] gap-x-4 border-t border-line-subtle py-1 first:border-0">
                <span className="text-fg-tertiary">{FIELD_NAMES[example.field] ?? example.field}</span>
                <span className="truncate text-fg-tertiary" title={example.before}><TagText text={example.before} /></span>
                <span className="truncate" title={example.after}><TagText text={example.after} /></span>
              </li>
            ))}
          </ul>
          <Button className="mt-3" disabled={tidy.isPending} onClick={() => tidy.mutate()}>Review {songCount(shown.songs)}</Button>
        </div>
      ))}
      {problem && <p role="alert" className="mt-2 text-danger">{problem.message}</p>}
    </section>
  )
}

export function OnlineServices() {
  const online = useOnline()
  const saved = online.data
  const { setOnline } = useCleanupActions()
  const [keys, setKeys] = useState<{ acoustid_key?: string; acoustid_user_key?: string }>({})
  if (lost(online).length) return <Failed small title="Your online services couldn’t be loaded" of={[online]} />
  if (!saved) return null
  const change = (part: Partial<OnlineChoice>) => setOnline.mutate({ ...saved, ...keys, ...part })
  const field = (name: 'acoustid_key' | 'acoustid_user_key', label: string) => (
    <label className="block"><span className="type-meta text-fg-tertiary">{label}</span>
      <Input type="password" autoComplete="off" value={keys[name] ?? saved[name]} onChange={(event) => setKeys({ ...keys, [name]: event.target.value.trim() })} className="mt-1 block w-72" />
    </label>
  )
  return (
    <section>
      <h2 className="type-section text-fg">Online services</h2>
      <p className="mt-1 max-w-[66ch] type-body">Each one is off until you turn it on. Redock only contacts them when you or an assistant look songs up, and sends song names, lengths or sound fingerprints. Never your audio.</p>
      <Tick label="MusicBrainz, to find titles, albums and years by name" checked={saved.musicbrainz} onChange={(musicbrainz) => change({ musicbrainz })} />
      <Tick label="Cover Art Archive, to fill in missing covers" checked={saved.covers} onChange={(covers) => change({ covers })} />
      <Tick label="AcoustID, to recognize songs by sound" checked={saved.acoustid} onChange={(acoustid) => change({ acoustid })} />
      <div className="mt-2 flex flex-wrap items-end gap-2 pl-[22px]">
        {field('acoustid_key', 'AcoustID application key')}
        {field('acoustid_user_key', 'AcoustID user key')}
        <Button variant="secondary" disabled={!Object.keys(keys).length || setOnline.isPending} onClick={() => setOnline.mutate({ ...saved, ...keys }, { onSuccess: () => setKeys({}) })}>Save keys</Button>
      </div>
      <p className="mt-1 pl-[22px] type-meta text-fg-tertiary">Both are free from acoustid.org.</p>
      {setOnline.error && <p role="alert" className="mt-2 text-danger">{setOnline.error.message}</p>}
    </section>
  )
}

export function Tick({ label, checked, onChange }: { label: string; checked: boolean; onChange: (on: boolean) => void }) {
  return (
    <label className="mt-2 flex w-fit items-center gap-2 type-body">
      <Checkbox checked={checked} onChange={(event) => onChange(event.target.checked)} />
      {label}
    </label>
  )
}
