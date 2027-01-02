import { useState } from 'react'
import { Link } from 'react-router'
import { Heading } from './Heading'

/** The questions are from docs/mcp.md. The answers are made up. */
const ASKED = [
  { short: 'A playlist', question: 'Make a playlist of my 30 most played songs.', answer: 'Here it is, from your iPod’s play counts. Green Day has nine of the thirty.', change: 'New playlist: Most played', count: '30 songs' },
  { short: 'Split albums', question: 'Which soundtracks are split into several albums?', answer: 'Three are, because each song names a different album artist. One name for each would join them.', change: 'Join three split soundtracks', count: '24 songs' },
  { short: 'Copies', question: 'Which songs do I have twice?', answer: 'Twenty recordings. I’d keep the copies you’ve played more.', change: 'Remove duplicate songs', count: '20 songs' },
]

export function Assistants() {
  const [at, setAt] = useState(0)
  const asked = ASKED[at]
  if (!asked) return null
  return (
    <section aria-labelledby="assistants" className="overflow-clip">
      <div className="mx-auto max-w-[90rem] px-5 py-20 sm:px-8 lg:px-11 lg:py-36">
        <Heading id="assistants" lines={['Ask about your music.', 'Keep the last word.']} />
        <p className="mt-6 max-w-[36rem] type-lead text-fg-tertiary">
          Connect Claude or Codex, if you like. They can search your library and suggest changes, but <strong className="font-[590] text-fg">only you can approve one</strong>.
        </p>
        <div role="group" aria-label="Example questions" className="mt-10 flex flex-wrap gap-2">
          {ASKED.map(({ short }, index) => (
            <button key={short} type="button" aria-pressed={index === at} onClick={() => setAt(index)} className="h-10 rounded-lg border border-line-strong px-4 text-[0.9375rem] font-[510] text-fg-tertiary transition-colors ease-out hover:text-fg aria-pressed:border-transparent aria-pressed:bg-surface-over aria-pressed:text-fg">{short}</button>
          ))}
        </div>
        <div aria-live="polite" className="mt-10 lg:ml-[7%]">
          <p className="flex max-w-[66rem] items-center rounded-3xl border border-line-strong bg-surface px-6 py-7 text-[clamp(1.5rem,0.9rem+2.5vw,3.25rem)] leading-[1.1] font-[590] tracking-[-0.04em] text-balance sm:px-10 sm:py-10 lg:min-h-[12.5rem] lg:-rotate-1">
            <span key={at} className="block animate-arrive">{asked.question}</span>
          </p>
          <div key={at} className="mt-10 grid max-w-[58rem] animate-arrive gap-x-12 gap-y-6 sm:grid-cols-2 lg:ml-[9%]" style={{ animationDelay: '90ms' }}>
            <p className="type-lead text-fg-secondary">{asked.answer}</p>
            <div className="border-l-2 border-brand pl-5">
              <p className="type-term">{asked.change}</p>
              <p className="mt-1 leading-6 text-fg-tertiary">{asked.count}, waiting in Redock for you to approve. Nothing has changed yet.</p>
            </div>
          </div>
        </div>
        <p className="mt-12 max-w-[36rem] leading-6 text-fg-tertiary">
          What an assistant reads, such as song names and plays, goes to the company behind it. Your audio never does.{' '}
          <Link to="/guide/assistants" className="text-fg underline decoration-line-strong underline-offset-4 hover:decoration-fg">Set up an assistant</Link>
        </p>
      </div>
    </section>
  )
}
