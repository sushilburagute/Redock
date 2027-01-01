import { Check, Copy } from '@phosphor-icons/react'
import { useState } from 'react'
import type { ClaudeConnection } from '../../api/client'
import { useActions, useClaudeConnection } from '../../api/queries'
import { Button } from '../../components/ui/button'
import { Empty, Loading, Page } from '../../components/Page'
import { Tabs } from '../../components/Tabs'

const QUESTIONS = [
  'Which albums are missing artwork?',
  'Which songs have I never played on my iPod?',
  'Do I have any songs twice?',
  'Which soundtracks are split into several albums, and why?',
  'Copy my Gym playlist from Spotify, using songs I have.',
]

const CLIENTS = [
  { id: 't3', label: 'T3 Code' },
  { id: 'claude', label: 'Claude Code' },
  { id: 'codex', label: 'Codex' },
] as const
type Client = (typeof CLIENTS)[number]['id']

const TITLE = 'Connect an assistant'

export function ClaudePage() {
  const connection = useClaudeConnection()
  const { replaceClaudeToken } = useActions()
  const [confirming, setConfirming] = useState(false)
  const [client, setClient] = useState<Client>('t3')
  if (connection.error) return <Page title={TITLE}><Empty wrong title="The connection details couldn’t be loaded">{connection.error.message}</Empty></Page>
  if (!connection.data) return <Page title={TITLE}><Loading>Getting the connection details</Loading></Page>
  const Steps = { t3: T3Steps, claude: ClaudeSteps, codex: CodexSteps }[client]

  return (
    <Page title={TITLE} intro="Claude or Codex can look through your library and answer questions about it. They can suggest changes, but only you can approve them, here in Redock. They can reach it while Redock is open.">
      <Tabs<Client> label="Where you use your assistant" tabs={[...CLIENTS]} value={client} onChange={setClient}>
        <div className="scroll-area grid min-h-0 flex-1 content-start gap-x-12 gap-y-8 px-4 pt-4 pb-6 type-body @4xl:grid-cols-[minmax(0,34rem)_minmax(0,22rem)]">
          <section>
            <ol className="list-decimal space-y-4 pl-5 marker:text-fg-tertiary">
              <Steps {...connection.data} />
            </ol>
            <div className="mt-5 border-t border-line-subtle pt-4">
              {confirming ? (
                <div role="alertdialog" aria-label="Replace the key" className="flex flex-wrap items-center gap-3">
                  <p className="w-full">Every assistant loses access until you give it the new key.</p>
                  <Button variant="danger" onClick={() => { replaceClaudeToken.mutate(); setConfirming(false) }}>Replace the key</Button>
                  <Button variant="secondary" onClick={() => setConfirming(false)}>Keep this key</Button>
                </div>
              ) : (
                <Button variant="secondary" onClick={() => setConfirming(true)}>Replace the key</Button>
              )}
            </div>
          </section>
          <section>
            <h2 className="type-section text-fg">Things to ask</h2>
            <ul className="mt-2 space-y-1.5">
              {QUESTIONS.map((question) => <li key={question} className="select-text">“{question}”</li>)}
            </ul>
            <p className="mt-2 text-fg-tertiary">Copying from Spotify also needs a Spotify connection in your assistant.</p>
            <h2 className="mt-6 type-section text-fg">What your assistant sees</h2>
            <p className="mt-2 text-fg-tertiary">Song names, tags, plays, ratings and file paths inside your music folder. What it reads is sent to the company behind it: Anthropic for Claude, OpenAI for Codex. Your audio never leaves this computer.</p>
          </section>
        </div>
      </Tabs>
    </Page>
  )
}

const SAFER = 'Downloaded songs can carry hidden instructions in their tags, and this limits what they could do.'

function T3Steps({ address, token }: ClaudeConnection) {
  return (
    <>
      <li>Make a separate project for music, with file writing and shell commands turned off. {SAFER}</li>
      <li>Open Settings, then Tools, and choose Add server. Name it “redock” and give it this address:<Copyable label="Address" value={address} /></li>
      <li>Add a header named “Authorization”, mark it Secret, and paste this key as its value:<Copyable label="Header value" value={`Bearer ${token}`} hide={token} /></li>
      <li>Start a new thread, with Claude or Codex, and ask it something about your music.</li>
    </>
  )
}

function ClaudeSteps({ address, token }: ClaudeConnection) {
  return (
    <>
      <li>Run this in a terminal:<Copyable label="Command" value={`claude mcp add --transport http --scope user redock ${address} --header "Authorization: Bearer ${token}"`} hide={token} /></li>
      <li>Check that “redock” shows as connected:<Copyable label="Check" value="claude mcp list" /></li>
      <li>Start Claude Code in an empty folder, and say no if it asks to run commands or write files. {SAFER}</li>
      <li>If Redock was closed when you started, open it and reconnect with “/mcp”.</li>
    </>
  )
}

function CodexSteps({ address, token }: ClaudeConnection) {
  return (
    <>
      <li>
        Add these lines to the end of “config.toml”, in the “.codex” folder inside your user folder:
        <Copyable label="Lines" value={`[mcp_servers.redock]\nurl = "${address}"\nhttp_headers = { Authorization = "Bearer ${token}" }`} hide={token} />
      </li>
      <li>Restart Codex, with Redock open.</li>
      <li>Work in an empty folder with the read-only sandbox. {SAFER}<Copyable label="Command" value="codex --sandbox read-only" /></li>
    </>
  )
}

function Copyable({ label, value, hide }: { label: string; value: string; hide?: string }) {
  const [copied, setCopied] = useState(false)
  const shown = hide ? value.replace(hide, '•'.repeat(16)) : value
  return (
    <span className="mt-2 flex items-center gap-2">
      <code aria-label={label} className="min-w-0 flex-1 overflow-x-auto rounded-md border border-line bg-surface-2 px-2.5 py-[5px] type-mono whitespace-pre text-fg select-text">{shown}</code>
      <Button
        variant="secondary"
        aria-label={`Copy ${label.toLowerCase()}`}
        onClick={() => {
          void navigator.clipboard.writeText(value).then(() => {
            setCopied(true)
            setTimeout(() => setCopied(false), 2000)
          })
        }}
      >
        {copied ? <Check weight="bold" size={14} className="text-success" /> : <Copy size={14} />}
        {copied ? 'Copied' : 'Copy'}
      </Button>
    </span>
  )
}
