import { useState } from 'react'
import { useActions, useClaudeConnection } from '../../api/queries'
import { Button } from '../../components/Button'
import { Empty, Loading, Page } from '../../components/Page'

const QUESTIONS = [
  'Which albums are missing artwork?',
  'Which songs have I never played on my iPod?',
  'Do I have any songs twice?',
  'Which soundtracks are split into several albums, and why?',
  'Copy my Gym playlist from Spotify, using songs I have.',
]

export function ClaudePage() {
  const connection = useClaudeConnection()
  const { replaceClaudeToken } = useActions()
  const [confirming, setConfirming] = useState(false)
  if (connection.error) return <Page title="Connect Claude"><Empty title="The connection details couldn’t be loaded">{connection.error.message}</Empty></Page>
  if (!connection.data) return <Page title="Connect Claude"><Loading>Getting the connection details</Loading></Page>
  const { address, token } = connection.data

  return (
    <Page title="Connect Claude" intro="Claude can look through your library and answer questions about it. It can suggest changes, but only you can approve them, here in Redock. It works while Redock is open.">
      <div className="scroll-area grid min-h-0 flex-1 content-start gap-x-14 gap-y-8 px-6 pb-8 lg:grid-cols-[minmax(0,34rem)_minmax(0,24rem)]">
        <section>
          <h2 className="text-lg font-semibold">Set it up in T3 Code</h2>
          <ol className="mt-3 list-decimal space-y-5 pl-5 marker:text-ink-soft">
            <li>
              Make a separate project for music, with file writing and shell commands turned off. Downloaded songs can carry hidden instructions in their tags, and this keeps them harmless.
            </li>
            <li>
              Add an MCP server over HTTP with this address:
              <Copyable label="Address" value={address} />
            </li>
            <li>
              Give it this header, which is Claude’s key to Redock:
              <Copyable label="Authorization header" value={`Authorization: Bearer ${token}`} hide={token} />
            </li>
            <li>Ask Claude something about your music.</li>
          </ol>
          <div className="mt-6 border-t border-line pt-4">
            {confirming ? (
              <div role="alertdialog" aria-label="Replace the key" className="flex flex-wrap items-center gap-3">
                <p className="w-full">Claude loses access until you paste the new key into T3 Code.</p>
                <Button onClick={() => { replaceClaudeToken.mutate(); setConfirming(false) }}>Replace the key</Button>
                <Button quiet onClick={() => setConfirming(false)}>Keep this key</Button>
              </div>
            ) : (
              <Button quiet onClick={() => setConfirming(true)}>Replace the key</Button>
            )}
          </div>
        </section>
        <section>
          <h2 className="text-lg font-semibold">Things to ask</h2>
          <ul className="mt-3 space-y-2">
            {QUESTIONS.map((question) => <li key={question} className="select-text">“{question}”</li>)}
          </ul>
          <h2 className="mt-8 text-lg font-semibold">What Claude sees</h2>
          <p className="mt-2 text-ink-soft">Song names, tags, plays, ratings and file paths inside your music folder. What it reads is sent to Anthropic. Your audio never leaves this computer.</p>
        </section>
      </div>
    </Page>
  )
}

function Copyable({ label, value, hide }: { label: string; value: string; hide?: string }) {
  const [copied, setCopied] = useState(false)
  const shown = hide ? value.replace(hide, '•'.repeat(16)) : value
  return (
    <span className="mt-2 flex items-center gap-2">
      <code aria-label={label} className="min-w-0 flex-1 truncate rounded-md bg-face-alt px-3 py-1.5 font-sans select-text">{shown}</code>
      <Button
        quiet
        aria-label={`Copy ${label.toLowerCase()}`}
        onClick={() => {
          void navigator.clipboard.writeText(value).then(() => {
            setCopied(true)
            setTimeout(() => setCopied(false), 2000)
          })
        }}
      >
        {copied ? 'Copied' : 'Copy'}
      </Button>
    </span>
  )
}
