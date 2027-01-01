import { useState } from 'react'
import type { FoundTags, Song } from '../../api/client'
import { useActions, useCleanupActions, useFoundOnline, useProposedCover, useStatus } from '../../api/queries'
import { Button } from '../../components/Button'
import { Empty } from '../../components/Page'
import { FIELD_NAMES, TagText } from '../../components/TagText'
import { number, songs as songCount } from '../../lib/format'
import { go } from '../../lib/route'

const SOURCES = { musicbrainz: 'MusicBrainz', acoustid: 'AcoustID, by sound' } as const
const fieldsOf = (found: FoundTags) => [...Object.keys(found.changes), ...(found.cover ? ['cover'] : [])]

/** What the lookup found. Only confident matches start ticked. */
export function FoundOnline({ songs }: { songs: Map<string, Song> }) {
  const { data } = useFoundOnline()
  const job = useStatus().data?.jobs.find((item) => item.kind === 'lookup')
  const { useFound } = useCleanupActions()
  const { cancel } = useActions()
  const address = useProposedCover()
  const [changed, setChanged] = useState<ReadonlyMap<string, boolean>>(new Map())
  const found = data?.found ?? []
  const key = (id: string, field: string) => `${id} ${field}`
  const on = (item: FoundTags, field: string) => changed.get(key(item.song_id, field)) ?? item.confident
  const choices = Object.fromEntries(found.map((item) => [item.song_id, fieldsOf(item).filter((field) => on(item, field))] as const).filter(([, fields]) => fields.length))
  const count = Object.keys(choices).length

  return (
    <>
      {job && (
        <div className="flex items-center gap-3 border-b border-line px-5 py-3">
          <div className="flex-1">
            <p role="status">{job.message || 'Starting'}{job.total > 0 && `, ${number(job.done)} of ${number(job.total)}`}. This takes a second or two for each song.</p>
            <progress value={job.total ? job.done : undefined} max={job.total || undefined} aria-label="Progress" className="mt-1 h-1.5 w-full accent-lit" />
          </div>
          <Button quiet onClick={() => cancel.mutate(job.id)}>Stop</Button>
        </div>
      )}
      {!found.length ? (
        !job && <Empty title={data?.last_result?.status === 'failed' ? 'The lookup stopped' : 'Nothing better was found'}>{data?.last_result?.message}</Empty>
      ) : (
        <div className="scroll-area min-h-0 flex-1">
          <table className="narrow w-full table-fixed text-left">
            <thead className="sticky top-0 z-10 bg-face text-sm text-ink-soft shadow-[0_1px_0_var(--line)]">
              <tr><th className="w-[34%] py-1.5 pl-5 font-normal">Song</th><th className="w-36 font-normal">Use</th><th className="font-normal">Now</th><th className="font-normal">Found</th></tr>
            </thead>
            {found.map((item) => {
              const song = songs.get(item.song_id)
              const fields = fieldsOf(item)
              return (
                <tbody key={item.song_id} className="border-b border-line [content-visibility:auto]">
                  {fields.map((field, index) => (
                    <tr key={field} className="align-top">
                      {index === 0 && (
                        <td rowSpan={fields.length} className="py-2 pr-4 pl-5">
                          <span className="block truncate font-medium" title={song?.title}>{song?.title || 'No title'}</span>
                          <span className="block truncate text-sm text-ink-soft">{song?.artist || 'No artist'}</span>
                          <span className={`block text-sm ${item.confident ? 'text-ink-soft' : 'text-hold'}`}>{SOURCES[item.source]}: {item.confident ? 'likely' : 'unsure'}{item.reasons.length > 0 && ` (${item.reasons.join(', ')})`}</span>
                        </td>
                      )}
                      <td className="py-2">
                        <label className="flex items-center gap-2">
                          <input type="checkbox" checked={on(item, field)} onChange={(event) => setChanged(new Map(changed).set(key(item.song_id, field), event.target.checked))} className="size-4 accent-lit" />
                          {FIELD_NAMES[field] ?? field}
                        </label>
                      </td>
                      <td className="py-2 pr-4 break-words text-ink-soft">{field === 'cover' ? 'No cover' : <TagText text={song?.[field as 'title']} />}</td>
                      <td className="py-2 pr-4 break-words">{field === 'cover' && item.cover ? <img src={address(item.cover)} alt="Cover found online" className="size-14 rounded-[3px] object-cover" /> : <TagText text={item.changes[field]} />}</td>
                    </tr>
                  ))}
                </tbody>
              )
            })}
          </table>
        </div>
      )}
      {found.length > 0 && (
        <footer className="flex items-center gap-3 border-t border-line bg-face-alt px-5 py-3">
          <p role={useFound.error ? 'alert' : undefined} className={`mr-auto ${useFound.error ? 'text-hold' : 'text-ink-soft'}`}>{useFound.error?.message ?? 'Unsure matches start unticked. They may be another song or version.'}</p>
          <Button disabled={!count || useFound.isPending} onClick={() => useFound.mutate(choices, { onSuccess: ({ batch_id }) => go('changes', batch_id) })}>Review {songCount(count)}</Button>
        </footer>
      )}
    </>
  )
}
