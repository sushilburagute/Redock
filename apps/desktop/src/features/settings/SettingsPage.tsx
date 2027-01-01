import { useActions, useStatus } from '../../api/queries'
import { FolderPicker } from '../../components/FolderPicker'
import { Page } from '../../components/Page'
import { ago } from '../../lib/format'
import { OnlineServices, TagStyle } from './TagSettings'
import { setFinish, useFinish, type Finish } from '../../lib/finish'

const FINISHES: { id: Finish; label: string }[] = [
  { id: 'match', label: 'Match Windows' },
  { id: 'silver', label: 'Silver' },
  { id: 'black', label: 'Black' },
]

export function SettingsPage() {
  const status = useStatus().data
  const finish = useFinish()
  const { chooseLibrary } = useActions()
  const library = status?.library
  return (
    <Page title="Settings">
      <div className="scroll-area min-h-0 flex-1 space-y-9 px-6 pb-8">
        <section>
          <h2 className="text-lg font-semibold">Music folder</h2>
          {library && (
            <p className="mt-1 mb-3 select-text">
              {library.path}
              <span className="block text-sm text-ink-soft">{library.last_scan ? `Scanned ${ago(library.last_scan)}` : 'Not scanned yet'}</span>
            </p>
          )}
          <FolderPicker quiet label="Choose another folder" name="Music folder" current={library?.path} busy={chooseLibrary.isPending} error={chooseLibrary.error} onChoose={(path) => chooseLibrary.mutate(path)} />
        </section>
        <TagStyle />
        <OnlineServices />
        <fieldset>
          <legend className="text-lg font-semibold">Finish</legend>
          <div className="mt-2 flex gap-2">
            {FINISHES.map(({ id, label }) => (
              <label key={id} className={`rounded-md border px-3.5 py-1.5 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-lit ${finish === id ? 'border-lit bg-lit-dim font-semibold' : 'border-edge hover:bg-face-alt'}`}>
                <input type="radio" name="finish" value={id} checked={finish === id} onChange={() => setFinish(id)} className="sr-only" />
                {label}
              </label>
            ))}
          </div>
        </fieldset>
        {status && (
          <section>
            <h2 className="text-lg font-semibold">Helpers</h2>
            <dl className="mt-2 grid w-fit grid-cols-[auto_auto] gap-x-8 gap-y-1">
              <dt>Chromaprint, to find duplicates by sound</dt>
              <dd className={status.tools.fpcalc ? 'text-ink-soft' : 'text-hold'}>{status.tools.fpcalc ? 'Installed' : 'Not installed'}</dd>
              <dt>FFmpeg, to convert music and video later on</dt>
              <dd className={status.tools.ffmpeg ? 'text-ink-soft' : 'text-hold'}>{status.tools.ffmpeg ? 'Installed' : 'Not installed'}</dd>
            </dl>
          </section>
        )}
        <section className="max-w-[68ch] text-sm text-ink-soft">
          <p>Redock {status?.version}. Free software under GPL-3.0-or-later, built on the iPod engine from iOpenPod by John Gibbons. Not affiliated with Apple, Spotify or iOpenPod.</p>
        </section>
      </div>
    </Page>
  )
}
