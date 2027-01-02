import { Heading } from './Heading'

const DOES: [string, string][] = [
  ['Checks the space', 'Says whether a sync fits on the iPod before you start it.'],
  ['Keeps a history', 'Every change you approved, and what was there before.'],
  ['Backs up the iPod', 'To a folder you choose, and restores it from there.'],
  ['Converts FLAC', 'To 320 kbps MP3, with tags and covers kept.'],
  ['Copies music off', 'Songs that are only on the iPod can join your library.'],
  ['Recovers', 'If the iPod is unplugged halfway, you can carry on or undo.'],
  ['Ejects safely', 'And says when you can unplug.'],
  ['Stays on your computer', 'No account, and the app collects no statistics.'],
]
const NOT: [string, string][] = [
  ['Other iPods', 'It only writes to the iPod Classic 6th gen, formatted for Windows.'],
  ['Podcasts, photos and smart playlists', 'Any already on your iPod stay there.'],
  ['Signed installers', 'Windows and macOS warn you when you open it. The guide says what to do.'],
  ['A tested Mac app', 'It opens and runs, but hasn’t been tried with a real iPod yet.'],
]

function List({ items }: { items: [string, string][] }) {
  return items.map(([name, text]) => (
    <div key={name}>
      <dt className="type-term">{name}</dt>
      <dd className="mt-1 max-w-[38ch] leading-6 text-pretty text-fg-tertiary">{text}</dd>
    </div>
  ))
}

export function Everything() {
  return (
    <section aria-labelledby="everything" className="mx-auto max-w-[90rem] px-5 py-20 sm:px-8 lg:px-11 lg:py-28">
      <Heading id="everything" lines={['The rest of it,', 'and what’s missing.']} />
      <div className="mt-14 grid gap-x-16 gap-y-16 lg:grid-cols-[2fr_1fr]">
        <div>
          <h3 className="text-[1.375rem] font-[590] tracking-[-0.022em]">It also does this</h3>
          <dl className="mt-7 grid gap-x-12 gap-y-7 sm:grid-cols-2"><List items={DOES} /></dl>
        </div>
        <div className="lg:border-l lg:border-line lg:pl-16">
          <h3 className="text-[1.375rem] font-[590] tracking-[-0.022em]">It doesn’t have this yet</h3>
          <dl className="mt-7 grid gap-y-7 sm:max-lg:grid-cols-2 sm:max-lg:gap-x-12"><List items={NOT} /></dl>
        </div>
      </div>
    </section>
  )
}
