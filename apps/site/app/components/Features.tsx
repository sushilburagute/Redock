import { Heading } from './Heading'
import { Points } from './Points'
import { Screenshot } from './Screenshot'

const WRAP = 'mx-auto max-w-[90rem] px-5 py-20 sm:px-8 lg:px-11 lg:py-28'

export function Tidy() {
  return (
    <section aria-labelledby="tidy" className="overflow-clip">
      <div className={`${WRAP} grid items-center gap-14 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)] lg:gap-16`}>
        <Screenshot name="duplicates" alt="Studio and live versions of the same songs listed together in Redock, each marked to keep or remove" className="w-full max-lg:order-2 lg:w-[116%] lg:max-w-none lg:-translate-x-[14%] lg:rotate-[3deg]" />
        <div>
          <Heading id="tidy" lines={['Tidy up years', 'of music.']} />
          <Points className="mt-10" points={[
            ['Duplicates', 'Finds copies of the same recording, even under different names. Live and deluxe versions are listed together, so you can choose.'],
            ['Tags and covers', 'Lists missing artwork, artists spelled two ways and albums split in pieces. Can look up the right details online, if you turn that on.'],
            ['New music', 'Checks each new song for damage, missing tags and copies you already have before it joins your library.'],
          ]} />
        </div>
      </div>
    </section>
  )
}

export function Listen() {
  return (
    <section aria-labelledby="listen" className="overflow-clip">
      <div className={`${WRAP} grid items-center gap-14 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.5fr)] lg:gap-16`}>
        <div>
          <Heading id="listen" lines={['Listen before', 'you sync.']} />
          <Points className="mt-10" points={[
            ['A real player', 'Cover Flow, a waveform for every song and a ten-band equalizer.'],
            ['Playlists', 'Make your own, or bring one in from a file or Spotify. Redock matches it to songs you already have and lists what’s missing.'],
            ['Films and music videos', 'Converts them to a size the iPod can play. Your originals stay as they are.'],
            ['Your colors', 'Light or dark today. Six themes come with the next version.'],
          ]} />
        </div>
        <Screenshot name="artist-light" alt="One artist’s albums and songs in Redock’s light theme" className="w-full lg:w-[122%] lg:max-w-none lg:translate-x-[3%] lg:-rotate-[3deg]" />
      </div>
    </section>
  )
}

export function History() {
  return (
    <section aria-labelledby="history" className="overflow-clip">
      <div className={WRAP}>
        <div className="flex flex-wrap items-end justify-between gap-x-16 gap-y-6">
          <Heading id="history" lines={['Get to know', 'your own collection.']} />
          <p className="max-w-[25rem] type-lead text-fg-tertiary">
            See your genres, your decades and how your library grew. Redock also reads the plays and skips your iPod counted, so you can find your top songs and the ones you never got round to. The full set of charts comes with the next version.
          </p>
        </div>
        <Screenshot name="analytics" alt="A library in numbers in Redock: songs, artists and hours, genres, decades, and the artists with the most songs" className="mt-14 w-full" />
      </div>
    </section>
  )
}
