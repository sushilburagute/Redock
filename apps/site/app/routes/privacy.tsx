import { Frame } from '../components/Frame'
import { ISSUES } from '../lib/links'
import { describe } from '../lib/page'

export const meta = () => describe('/privacy', 'Privacy | Redock', 'What this website measures with Google Analytics, and why the Redock app collects no statistics.')

export default function Privacy() {
  return (
    <Frame>
      <article className="mx-auto max-w-[90rem] px-5 pt-14 pb-24 sm:px-8 lg:px-11 lg:pt-20">
        <h1 className="type-heading">Privacy</h1>
        <p className="mt-5 max-w-[40rem] type-lead text-pretty text-fg-tertiary">
          This website counts its visits. <strong className="font-[590] text-fg">The Redock app collects no statistics</strong> and sends no crash reports.
        </p>
        <div className="prose mt-12 max-w-[46rem]">
          <h2 id="website">This website</h2>
          <p>It uses <strong>Google Analytics</strong> to see which pages people read and where they came from.</p>
          <ul>
            <li>It sets cookies, such as <code>_ga</code>, that tell returning visitors apart. They can stay for up to two years.</li>
            <li>Google receives the pages you open, the site that sent you here, your kind of device and browser, and roughly where you are.</li>
            <li>Google handles this under <a href="https://policies.google.com/technologies/partner-sites">its own privacy policy</a>.</li>
          </ul>
          <p><strong>To avoid it,</strong> block cookies or trackers in your browser, or install <a href="https://tools.google.com/dlpage/gaoptout">Google’s opt-out add-on</a>. The site works the same without it.</p>
          <p>The site is hosted by Vercel, and downloads come from GitHub. Like any host, each sees your IP address when your browser asks for something.</p>

          <h2 id="app">The app</h2>
          <ul>
            <li>Your library, and everything Redock knows about it, stays on your computer.</li>
            <li>Looking songs up online is off until you turn it on. It then sends song names, lengths or sound fingerprints to MusicBrainz, Cover Art Archive or AcoustID, and never your audio.</li>
            <li>If you connect Claude or Codex, what it reads is sent to the company behind it: song names, tags, plays, ratings and paths inside your music folder.</li>
            <li>From the version after 0.1.0, Redock asks GitHub once a day whether there is a newer version. That sends nothing about your music or iPod, and you can turn it off in <strong>Settings → About</strong>.</li>
          </ul>

          <h2 id="questions">Questions</h2>
          <p>Ask on <a href={ISSUES}>GitHub</a>. Anyone can read what you write there. This page was last changed on January 2, 2027.</p>
        </div>
      </article>
    </Frame>
  )
}
