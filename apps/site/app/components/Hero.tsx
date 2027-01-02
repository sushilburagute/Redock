import type { CSSProperties } from 'react'
import { Link } from 'react-router'
import type { Release } from '../lib/release'
import { DownloadButtons } from './DownloadButtons'

/** Places and sizes are in hundredths of the stage's width. */
const COVERS = [
  { name: 'american-idiot', x: 20, y: 0, size: 20, turn: '-11deg' },
  { name: 'starboy', x: 72, y: 3, size: 15, turn: '9deg' },
  { name: 'x', x: 0, y: 30, size: 9, turn: '8deg' },
  { name: 'true', x: 47, y: 7, size: 10, turn: '14deg' },
  { name: 'jab-we-met', x: -2, y: 66, size: 13, turn: '-9deg' },
  { name: 'rockstar', x: 72, y: 68, size: 19, turn: '12deg' },
]

export function Hero({ release }: { release: Release }) {
  return (
    <section className="overflow-clip">
      <div className="relative mx-auto max-w-[90rem] px-5 pb-16 sm:px-8 lg:min-h-[min(54rem,calc(100svh-3.75rem))] lg:px-11 lg:pb-24 xl:px-24">
        <div className="relative z-10 pt-14 lg:pt-20">
          <h1 className="type-hero">
            Your iPod<br />deserves better<br />than iTunes.
          </h1>
          <p className="mt-7 max-w-[25rem] type-lead text-fg-tertiary">
            Sync, tidy and back up an iPod Classic. See every change first, and <strong className="font-[590] text-fg">undo it later</strong>.
          </p>
          <div className="mt-8"><DownloadButtons release={release} /></div>
          <p className="mt-5 max-w-[25rem] text-[0.8125rem] leading-5 text-fg-tertiary">
            Free, for the iPod Classic 6th gen. Version {release.version} is early, so back up your iPod first. <Link to="/download" className="text-fg-secondary underline decoration-line-strong underline-offset-4 hover:text-fg">How to install it</Link>
          </p>
        </div>
        <div className="stage relative mt-14 aspect-[100/88] lg:absolute lg:top-10 lg:left-1/2 lg:mt-0 lg:w-[54%]">
          <img src="/pictures/cover-flow.webp" alt="Redock showing a music library as Cover Flow, with the iPod connected" width={2720} height={1720} className="stage-window" />
          {COVERS.map(({ name, x, y, size, turn }, nth) => (
            <img key={name} src={`/pictures/${name}.webp`} alt="" width={600} height={600} className="stage-cover" style={{ '--x': x, '--y': y, '--size': size, '--turn': turn, '--nth': nth } as CSSProperties} />
          ))}
        </div>
      </div>
    </section>
  )
}
