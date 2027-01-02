import { useEffect, useRef, type ReactNode } from 'react'
import type { Status } from '../../api/client'
import { Bar } from '../../components/Bar'
import { Button } from '../../components/ui/button'
import { installUpdate, startUpdate, useUpdate, working } from '../../lib/updates'

const MEGABYTE = 1_000_000

/** The button that updates Redock, and how far that is. `children` are the buttons beside it. */
export function UpdateSteps({ status, children }: { status?: Status; children?: ReactNode }) {
  const { step, done, total, problem } = useUpdate()
  const busy = working(status)
  // The download takes a while, so what matters is whether something is running once it ends.
  const now = useRef(busy)
  useEffect(() => { now.current = busy }, [busy])
  if (step === 'installing') {
    return (
      <>
        <p role="status" className="mt-1 type-body">Closing safely, then installing. Redock opens again by itself.</p>
        <Bar done={0} total={0} className="mt-3" />
      </>
    )
  }
  const text = step === 'downloading'
    ? total ? `Downloading, ${Math.floor(done / MEGABYTE)} of ${Math.ceil(total / MEGABYTE)} MB` : 'Downloading'
    : busy ? 'You can update when what Redock is doing now has finished.'
      : step === 'ready' ? 'It’s downloaded. Redock closes to install it, then opens again.'
        : 'Redock downloads it, closes to install it, then opens again.'
  return (
    <>
      <p role="status" className="mt-1 type-body">{text}</p>
      {problem && <p role="alert" className="mt-1 type-body text-danger">{problem}</p>}
      {step === 'downloading' && <Bar done={done} total={total} className="mt-3" />}
      <div className="mt-3 flex items-center gap-1.5">
        {step !== 'downloading' && <Button size="sm" disabled={busy} onClick={() => void (step === 'ready' ? installUpdate() : startUpdate(() => now.current))}>Update and restart</Button>}
        {children}
      </div>
    </>
  )
}
