import { Check, Copy } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import { useLog, useSaveSupportFile } from '../../api/queries'
import { Alert } from '../../components/Alert'
import { FolderPicker } from '../../components/FolderPicker'
import { Loading } from '../../components/Page'
import { Button } from '../../components/ui/button'
import { Select } from '../../components/ui/select'
import { cn } from '../../lib/cn'
import { number } from '../../lib/format'
import { system } from '../../lib/system'

const SHOWS = [['all', 'Everything'], ['problems', 'Only problems']] as const
const LENGTHS = [['100', 'Last 100 lines'], ['500', 'Last 500 lines'], ['all', 'All of it']] as const
const PROBLEM = /^\S+ \S+ (WARNING|ERROR|CRITICAL) /
const ENTRY = /^\d{4}-\d\d-\d\d /

/** An entry can run over several lines, such as what led up to an error. They stay together. */
function problemsOnly(lines: string[]): string[] {
  let on = false
  return lines.filter((line) => {
    if (ENTRY.test(line)) on = PROBLEM.test(line)
    return on
  })
}

export function Logs() {
  const log = useLog()
  const support = useSaveSupportFile()
  const [show, setShow] = useState<(typeof SHOWS)[number][0]>('all')
  const [most, setMost] = useState<(typeof LENGTHS)[number][0]>('100')
  const [copied, setCopied] = useState(false)
  const box = useRef<HTMLPreElement>(null)
  const every = log.data?.text.split('\n').filter(Boolean) ?? []
  const chosen = show === 'problems' ? problemsOnly(every) : every
  const lines = most === 'all' ? chosen : chosen.slice(-Number(most))
  const text = lines.join('\n')
  // The newest is at the bottom, and stays in view as more comes in.
  useEffect(() => { if (box.current) box.current.scrollTop = box.current.scrollHeight }, [text])
  const copy = () => void navigator.clipboard.writeText(`${log.data?.details}\n\n${text}`).then(() => {
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  })

  return (
    <section className="flex h-full flex-col">
      <h2 className="type-section text-fg">Logs</h2>
      <p className="mt-0.5 max-w-[66ch] type-body text-fg-tertiary">What Redock has been doing, for working out what went wrong. It stays on this {system.computer}. Song names appear in it, so look it over before you share it. Keys and your Windows name are left out.</p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Select label="What to show" value={show} options={SHOWS} onChange={setShow} />
        <Select label="How much" value={most} options={LENGTHS} onChange={setMost} />
        <p role="status" className="type-meta text-fg-tertiary">{number(lines.length)} {lines.length === 1 ? 'line' : 'lines'}</p>
        <Button className="ml-auto" disabled={!lines.length} onClick={copy}>{copied ? <Check size={14} weight="bold" /> : <Copy size={14} />}{copied ? 'Copied' : 'Copy'}</Button>
      </div>
      {log.error ? <Alert tone="error" className="mt-3">{log.error.message}</Alert> : !log.data ? <Loading>Reading the log</Loading> : (
        // It scrolls, so the keyboard has to be able to get into it.
        // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
        <pre ref={box} tabIndex={0} aria-label="Log" className="scroll-area mt-3 min-h-48 flex-1 rounded-md border border-line bg-surface-2 p-3 type-mono text-[11.5px] leading-[18px] whitespace-pre-wrap text-fg-secondary select-text">
          {lines.length ? lines.map((line, index) => <span key={index} className={cn('block break-words', / (ERROR|CRITICAL) /.test(line) ? 'text-danger' : / WARNING /.test(line) && 'text-warning')}>{line}</span>) : <em className="text-fg-tertiary">{show === 'problems' ? 'No problems. That’s good.' : 'Nothing yet.'}</em>}
        </pre>
      )}
      {log.data && <p className="mt-2 type-meta text-fg-quaternary select-text">{log.data.details}. Kept in {log.data.folder}</p>}
      <section aria-label="Support file" className="mt-4 shrink-0 border-t border-line-subtle pt-4">
        <h3 className="type-section text-fg">Get help</h3>
        <p className="mt-0.5 mb-2.5 max-w-[66ch] type-body text-fg-tertiary">Save a file with this log, versions and the state of your iPod, to send to someone who’s helping you. Serial numbers, keys, and the names of your iPod and folders are left out. Song names stay in, so read it first.</p>
        <FolderPicker quiet label="Save a support file" name="Folder for the support file" busy={support.isPending} error={support.error} onChoose={(path) => support.mutate(path)} />
        {support.data && !support.error && <p role="status" className="mt-2 type-body break-all text-fg select-text">Saved as {support.data.path}</p>}
      </section>
    </section>
  )
}
