import { useState } from 'react'
import { useStatus } from '../../api/queries'
import { Button } from '../../components/ui/button'
import { openSite } from '../../lib/open'
import { checkForUpdate, checksByItself, releasePage, setChecksByItself, useUpdate } from '../../lib/updates'
import { UpdateSteps } from '../updates/UpdateSteps'
import { Tick } from './TagSettings'

export function Updates() {
  const status = useStatus().data
  const { step, version, problem } = useUpdate()
  const [automatic, setAutomatic] = useState(checksByItself)
  const page = <Button size="sm" variant="secondary" onClick={() => openSite(releasePage(version))}>{version ? 'What’s new' : 'Open the Releases page'}</Button>
  if (step === 'off') {
    return (
      <>
        <p className="mt-0.5 mb-3 max-w-[66ch] type-body">This copy of Redock doesn’t update itself. New versions are on the Releases page.</p>
        {page}
      </>
    )
  }
  return (
    <div className="max-w-[34rem]">
      {step === 'idle' || step === 'checking' || step === 'newest' ? (
        <>
          <p role="status" className="mt-0.5 type-body">{step === 'checking' ? 'Looking for updates' : step === 'newest' ? 'You have the newest version.' : `You have Redock ${status?.version ?? ''}.`}</p>
          {problem && <p role="alert" className="mt-1 type-body text-danger">{problem}</p>}
          <div className="mt-3 flex gap-1.5">
            <Button size="sm" variant="secondary" disabled={step === 'checking'} onClick={() => void checkForUpdate()}>Check for updates</Button>
            {page}
          </div>
        </>
      ) : (
        <>
          <p className="mt-0.5 type-ui text-fg">Redock {version} is ready</p>
          <UpdateSteps status={status}>{page}</UpdateSteps>
        </>
      )}
      <div className="mt-4"><Tick label="Look for updates once a day" checked={automatic} onChange={(on) => { setChecksByItself(on); setAutomatic(on) }} /></div>
      <p className="mt-1 pl-[22px] type-meta text-fg-tertiary">Redock asks GitHub for the newest version. It sends nothing about your music or iPod.</p>
    </div>
  )
}
