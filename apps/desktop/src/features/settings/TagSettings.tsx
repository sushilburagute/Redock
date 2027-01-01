import { useEffect, useState } from 'react'
import { useCleanupActions, useOnline, useStyle, type OnlineChoice, type StyleChoice } from '../../api/queries'
import { Button } from '../../components/Button'
import { FIELD_NAMES, TagText } from '../../components/TagText'
import { songs as songCount } from '../../lib/format'

/** One choice for the whole library, shown on the owner's own songs before it's used. */
export function TagStyle() {
  const saved = useStyle().data
  const { setStyle, previewStyle, tidy } = useCleanupActions()
  const { mutate: preview, data: shown } = previewStyle
  useEffect(() => { if (saved) preview(saved) }, [saved, preview])
  if (!saved) return null
  const change = (part: Partial<StyleChoice>) => setStyle.mutate({ ...saved, ...part })
  const select = 'rounded-md border border-edge bg-face px-2.5 py-1.5'
  return (
    <section>
      <h2 className="text-lg font-semibold">How tags are written</h2>
      <div className="mt-2 grid w-fit grid-cols-[auto_auto] items-center gap-x-6 gap-y-2">
        <label htmlFor="separator">Between artists</label>
        <select id="separator" className={select} value={saved.artist_separator} onChange={(event) => change({ artist_separator: event.target.value as StyleChoice['artist_separator'] })}>
          <option value=", ">Comma: A, B</option><option value="; ">Semicolon: A; B</option><option value=" & ">And sign: A &amp; B</option>
        </select>
        <label htmlFor="featuring">Guest artists (feat.)</label>
        <select id="featuring" className={select} value={saved.featuring} onChange={(event) => change({ featuring: event.target.value as StyleChoice['featuring'] })}>
          <option value="leave">Leave where they are</option><option value="title">In the title</option><option value="artist">With the artist</option>
        </select>
      </div>
      <Tick label="Drop “Remastered” from titles and albums" checked={saved.drop_remastered} onChange={(drop_remastered) => change({ drop_remastered })} />
      <Tick label="Drop “(Original Motion Picture Soundtrack)” from albums" checked={saved.drop_soundtrack_suffix} onChange={(drop_soundtrack_suffix) => change({ drop_soundtrack_suffix })} />
      {shown && (shown.songs === 0 ? <p className="mt-3 text-ink-soft">Your tags already follow these rules.</p> : (
        <div className="mt-3 max-w-3xl">
          <p>{songCount(shown.songs)} would change. For example:</p>
          <ul className="narrow mt-1">
            {shown.examples.map((example, index) => (
              <li key={index} className="grid grid-cols-[7rem_minmax(0,1fr)_minmax(0,1fr)] gap-x-4 border-t border-line py-1 first:border-0">
                <span className="text-ink-soft">{FIELD_NAMES[example.field] ?? example.field}</span>
                <span className="truncate text-ink-soft" title={example.before}><TagText text={example.before} /></span>
                <span className="truncate" title={example.after}><TagText text={example.after} /></span>
              </li>
            ))}
          </ul>
          <Button className="mt-3" disabled={tidy.isPending} onClick={() => tidy.mutate()}>Review {songCount(shown.songs)}</Button>
        </div>
      ))}
      {(setStyle.error ?? tidy.error) && <p role="alert" className="mt-2 text-hold">{(setStyle.error ?? tidy.error)?.message}</p>}
    </section>
  )
}

export function OnlineServices() {
  const saved = useOnline().data
  const { setOnline } = useCleanupActions()
  const [keys, setKeys] = useState<{ acoustid_key?: string; acoustid_user_key?: string }>({})
  if (!saved) return null
  const change = (part: Partial<OnlineChoice>) => setOnline.mutate({ ...saved, ...keys, ...part })
  const field = (name: 'acoustid_key' | 'acoustid_user_key', label: string) => (
    <label className="block"><span className="text-sm text-ink-soft">{label}</span>
      <input type="password" autoComplete="off" value={keys[name] ?? saved[name]} onChange={(event) => setKeys({ ...keys, [name]: event.target.value.trim() })} className="mt-0.5 block w-72 rounded-md border border-edge bg-face px-2.5 py-1.5" />
    </label>
  )
  return (
    <section>
      <h2 className="text-lg font-semibold">Online services</h2>
      <p className="mt-1 max-w-[68ch] text-ink-soft">Each one is off until you turn it on. Redock only contacts them when you or Claude look songs up, and sends song names, lengths or sound fingerprints. Never your audio.</p>
      <Tick label="MusicBrainz, to find titles, albums and years by name" checked={saved.musicbrainz} onChange={(musicbrainz) => change({ musicbrainz })} />
      <Tick label="Cover Art Archive, to fill in missing covers" checked={saved.covers} onChange={(covers) => change({ covers })} />
      <Tick label="AcoustID, to recognize songs by sound" checked={saved.acoustid} onChange={(acoustid) => change({ acoustid })} />
      <div className="mt-2 flex flex-wrap items-end gap-3 pl-6">
        {field('acoustid_key', 'AcoustID application key')}
        {field('acoustid_user_key', 'AcoustID user key')}
        <Button quiet disabled={!Object.keys(keys).length || setOnline.isPending} onClick={() => setOnline.mutate({ ...saved, ...keys }, { onSuccess: () => setKeys({}) })}>Save keys</Button>
      </div>
      <p className="mt-1 pl-6 text-sm text-ink-soft">Both are free from acoustid.org.</p>
      {setOnline.error && <p role="alert" className="mt-2 text-hold">{setOnline.error.message}</p>}
    </section>
  )
}

function Tick({ label, checked, onChange }: { label: string; checked: boolean; onChange: (on: boolean) => void }) {
  return (
    <label className="mt-2 flex w-fit items-center gap-2">
      <input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} className="size-4 accent-lit" />
      {label}
    </label>
  )
}
