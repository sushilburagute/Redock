import { AppleLogo, GithubLogo, WindowsLogo } from '@phosphor-icons/react/ssr'
import { REPO } from '../lib/links'
import type { Release } from '../lib/release'

const BUTTON = 'flex h-12 items-center justify-center gap-2 rounded-lg px-4 font-[590] tracking-[-0.012em] transition-[background-color,scale] ease-out active:scale-[0.98]'

/** Both systems are always offered. The visitor's own comes first, and wide. */
export function DownloadButtons({ release }: { release: Release }) {
  return (
    <div className="grid w-full max-w-[25rem] [reading-flow:grid-order] grid-cols-2 gap-2.5">
      <a href={release.windows.url} data-for="windows" className={`download ${BUTTON}`}>
        <WindowsLogo size={18} weight="fill" aria-hidden />
        <span><span className="download-verb">Download for </span>Windows</span>
      </a>
      <a href={release.mac.url} data-for="mac" className={`download ${BUTTON}`}>
        <AppleLogo size={18} weight="fill" aria-hidden />
        <span><span className="download-verb">Download for </span>Mac</span>
      </a>
      <a href={REPO} className={`order-2 border border-line-strong hover:bg-surface ${BUTTON}`}>
        <GithubLogo size={18} weight="fill" aria-hidden />
        Source code
      </a>
    </div>
  )
}
