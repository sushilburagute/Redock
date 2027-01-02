import type { Icon } from '@phosphor-icons/react'
import { AppleLogo, WindowsLogo } from '@phosphor-icons/react/ssr'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import changelog from '../../../../CHANGELOG.md?raw'
import { Frame } from '../components/Frame'
import { Prose } from '../components/Prose'
import { RELEASES } from '../lib/links'
import { read } from '../lib/markdown'
import { describe } from '../lib/page'
import { newestRelease, type File } from '../lib/release'
import type { Route } from './+types/download'

export const loader = async () => {
  const release = await newestRelease()
  const part = changelog.split(/^## /m).find((text) => text.startsWith(`${release.version}\n`) || text.startsWith(`${release.version}\r`))
  return { release, news: part ? read(part.slice(part.indexOf('\n'))).html : null }
}

export const meta: Route.MetaFunction = () => describe('/download', 'Download Redock for Windows and Mac', 'Get the newest version of Redock for Windows 11 or a Mac with Apple silicon, and see how to open it the first time.')

const day = new Intl.DateTimeFormat('en', { dateStyle: 'long', timeZone: 'UTC' })
const LINK = 'text-fg underline decoration-line-strong underline-offset-4 hover:decoration-fg'

function System({ id, Logo, name, file, needs, children }: { id: 'windows' | 'mac'; Logo: Icon; name: string; file: File; needs: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id}>
      <h2 id={id} className="flex items-center gap-3 text-[1.75rem] leading-9 font-[590] tracking-[-0.03em]"><Logo size={28} weight="fill" aria-hidden />{name}</h2>
      <p className="mt-2 min-h-12 leading-6 text-fg-tertiary">{needs}</p>
      <a href={file.url} className="mt-5 flex h-12 items-center justify-center rounded-lg bg-brand px-4 font-[590] tracking-[-0.012em] text-white transition-[background-color,scale] ease-out hover:bg-brand-over active:scale-[0.98]">Download for {name} ({file.size} MB)</a>
      <h3 className="mt-9 type-term">The first time you open it</h3>
      <ol className="mt-3 grid list-decimal gap-3 pl-5 leading-6 text-fg-tertiary marker:text-fg-tertiary">{children}</ol>
    </section>
  )
}

export default function Download({ loaderData: { release, news } }: Route.ComponentProps) {
  return (
    <Frame>
      <div className="mx-auto max-w-[90rem] px-5 pt-14 pb-24 sm:px-8 lg:px-11 lg:pt-20">
        <h1 className="type-heading">Download Redock</h1>
        <p className="mt-5 max-w-[40rem] type-lead text-pretty text-fg-tertiary">
          Version {release.version}, from {day.format(new Date(release.date))}. It’s early software for the iPod Classic 6th gen, so <strong className="font-[590] text-fg">back up your iPod before your first sync</strong>.
        </p>
        <div className="mt-14 grid max-w-[66rem] gap-x-20 gap-y-16 md:grid-cols-2">
          <System id="windows" Logo={WindowsLogo} name="Windows" file={release.windows} needs="Needs Windows 11.">
            <li>Open the file. Windows may say it <strong>protected your PC</strong>, because the installer isn’t signed.</li>
            <li>Choose <strong>More info</strong>, then <strong>Run anyway</strong>.</li>
            <li>Install the <Link to="/guide#1-install" className={LINK}>two free helper programs</Link>, then follow the guide.</li>
          </System>
          <System id="mac" Logo={AppleLogo} name="Mac" file={release.mac} needs="Needs Apple silicon and macOS 13.3 or later. It hasn’t been tried with a real iPod yet.">
            <li>Open the file, and drag Redock to <strong>Applications</strong>.</li>
            <li>Open Redock. macOS blocks it, because it isn’t signed. Choose <strong>Done</strong>, not <strong>Move to Trash</strong>.</li>
            <li>In <strong>System Settings → Privacy &amp; Security</strong>, scroll down and choose <strong>Open Anyway</strong>.</li>
            <li>Follow the <Link to="/guide/mac" className={LINK}>Mac guide</Link>.</li>
          </System>
        </div>
        <p className="mt-14 max-w-[40rem] leading-6 text-fg-tertiary">
          Only skip these warnings for files from this page or from <a href={RELEASES} className={LINK}>Redock’s releases on GitHub</a>, which has older versions and the source code too.
        </p>
        {news && (
          <section aria-labelledby="news" className="mt-24 max-w-[46rem]">
            <h2 id="news" className="text-[1.75rem] leading-9 font-[590] tracking-[-0.03em]">What’s in {release.version}</h2>
            <Prose html={news} className="mt-6" />
          </section>
        )}
      </div>
    </Frame>
  )
}
