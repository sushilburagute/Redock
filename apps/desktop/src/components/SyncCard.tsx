import { HoverCard } from 'radix-ui'
import type { ReactNode } from 'react'
import { useComparison } from '../api/queries'
import type { Status } from '../api/client'
import { ago, number, songs } from '../lib/format'
import { Parts } from './charts'
import { Dot } from './Dot'

/** More about how the library and the iPod compare, shown when the summary is pointed at. */
export function SyncCard({ status, children }: { status: Status; children: ReactNode }) {
  return (
    <HoverCard.Root openDelay={150} closeDelay={120}>
      <HoverCard.Trigger asChild>{children}</HoverCard.Trigger>
      <HoverCard.Portal>
        <HoverCard.Content side="top" sideOffset={8} collisionPadding={8} className="z-50 w-[22rem] origin-(--radix-hover-card-content-transform-origin) animate-pop rounded-[10px] border border-line-strong bg-surface-2 p-4 shadow-card">
          <Details status={status} />
        </HoverCard.Content>
      </HoverCard.Portal>
    </HoverCard.Root>
  )
}

/** On its own, so the comparison is only worked out once someone looks. */
function Details({ status: { library, ipod, match, to_review, waiting_for_ipod } }: { status: Status }) {
  const different = useComparison().data?.different.length
  const line = (name: string, value: string, state: 'good' | 'warning' | 'bad' | 'off') => (
    <div className="flex items-center gap-2 py-1"><Dot state={state} /><dt className="text-fg-secondary">{name}</dt><dd className="ml-auto pl-6 text-fg-tertiary">{value}</dd></div>
  )
  const total = match.both + match.only_in_library + match.only_on_ipod
  const same = total > 0 && match.both === total
  return (
    <>
      <p className="type-section text-fg">{same ? 'Everything matches' : `${songs(total - match.both)} to bring in step`}</p>
      <p className="mt-0.5 mb-3 type-meta text-fg-tertiary">{ipod?.last_synced ? `iPod last changed by Redock ${ago(ipod.last_synced)}` : 'Redock hasn’t synced this iPod yet'}</p>
      <Parts
        label="Where songs are"
        parts={[
          { key: 'both', name: 'On both', value: match.both, shown: number(match.both), color: 'bg-chart-3' },
          { key: 'library', name: 'Only in your library', value: match.only_in_library, shown: number(match.only_in_library), color: 'bg-chart-2' },
          { key: 'ipod', name: 'Only on the iPod', value: match.only_on_ipod, shown: number(match.only_on_ipod), color: 'bg-chart-1' },
        ]}
      />
      <dl className="mt-3 border-t border-line-subtle pt-2 type-meta">
        {line('iPod read', ipod?.last_read ? ago(ipod.last_read) : 'Never', ipod?.connected ? 'good' : 'off')}
        {line('Library scanned', library?.last_scan ? ago(library.last_scan) : 'Never', !library?.online ? 'bad' : library.last_scan ? 'good' : 'warning')}
        {different !== undefined && line('Different tags', different ? songs(different) : 'None', different ? 'warning' : 'good')}
        {line('Changes to review', to_review ? number(to_review) : 'None', to_review ? 'warning' : 'good')}
        {waiting_for_ipod > 0 && line('Waiting for the iPod', number(waiting_for_ipod), 'warning')}
      </dl>
      <p className="mt-2 type-meta text-fg-tertiary">Click to compare them</p>
    </>
  )
}
