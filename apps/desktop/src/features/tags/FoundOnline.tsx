import { Globe } from '@phosphor-icons/react'
import { useState } from 'react'
import type { FoundTags, Song } from '../../api/client'
import { useActions, useCleanupActions, useFoundOnline, useProposedCover, useStatus } from '../../api/queries'
import { Button } from '../../components/ui/button'
import { JobProgress } from '../../components/JobProgress'
import { ActionBar, Empty } from '../../components/Page'
import { Table, TableHead } from '../../components/Table'
import { Checkbox } from '../../components/ui/check'
import { cn } from '../../lib/cn'
import { FIELD_NAMES, TagText } from '../../components/TagText'
import { songs as songCount } from '../../lib/format'
import { review } from '../../lib/review'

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
        <div className="flex border-b border-line-subtle px-4 py-3">
          <JobProgress job={job} note=". This takes a second or two for each song." onStop={() => cancel.mutate(job.id)} />
        </div>
      )}
      {!found.length ? (
        !job && <Empty small {...(data?.last_result?.status === 'failed' ? { tone: 'wrong' } : { icon: Globe })} title={data?.last_result?.status === 'failed' ? 'The lookup stopped' : 'Nothing better was found'}>{data?.last_result?.message}</Empty>
      ) : (
        <div className="scroll-area min-h-0 flex-1">
          <Table>
            <TableHead>
              <tr><th className="w-[34%]">Song</th><th className="w-36">Use</th><th>Now</th><th>Found</th></tr>
            </TableHead>
            {found.map((item) => {
              const song = songs.get(item.song_id)
              const fields = fieldsOf(item)
              return (
                <tbody key={item.song_id} className="border-b border-line-subtle [content-visibility:auto]">
                  {fields.map((field, index) => (
                    <tr key={field} className="align-top">
                      {index === 0 && (
                        <td rowSpan={fields.length}>
                          <span className="block truncate type-ui text-fg" title={song?.title}>{song?.title || 'No title'}</span>
                          <span className="block truncate type-meta text-fg-tertiary">{song?.artist || 'No artist'}</span>
                          <span className={cn('block type-meta', item.confident ? 'text-fg-tertiary' : 'text-warning')}>{SOURCES[item.source]}: {item.confident ? 'likely' : 'unsure'}{item.reasons.length > 0 && ` (${item.reasons.join(', ')})`}</span>
                        </td>
                      )}
                      <td>
                        <label className="flex items-center gap-2">
                          <Checkbox checked={on(item, field)} onChange={(event) => setChanged(new Map(changed).set(key(item.song_id, field), event.target.checked))} />
                          {FIELD_NAMES[field] ?? field}
                        </label>
                      </td>
                      <td className="break-words text-fg-tertiary">{field === 'cover' ? 'No cover' : <TagText text={song?.[field as 'title']} />}</td>
                      <td className="break-words text-fg">{field === 'cover' && item.cover ? <img src={address(item.cover)} alt="Cover found online" className="size-14 rounded-[4px] object-cover" /> : <TagText text={item.changes[field]} />}</td>
                    </tr>
                  ))}
                </tbody>
              )
            })}
          </Table>
        </div>
      )}
      {found.length > 0 && (
        <ActionBar>
          <p role={useFound.error ? 'alert' : undefined} className={cn('mr-auto type-body', useFound.error && 'text-danger')}>{useFound.error?.message ?? 'Unsure matches start unticked. They may be another song or version.'}</p>
          <Button disabled={!count || useFound.isPending} onClick={() => useFound.mutate(choices, { onSuccess: ({ batch_id }) => review(batch_id) })}>Review {songCount(count)}</Button>
        </ActionBar>
      )}
    </>
  )
}
