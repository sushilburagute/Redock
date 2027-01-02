import type { Release } from '../lib/release'
import { DownloadButtons } from './DownloadButtons'

export function LastCall({ release }: { release: Release }) {
  return (
    <section aria-labelledby="last-call" className="mx-auto max-w-[90rem] px-5 pt-20 pb-24 sm:px-8 lg:px-11 lg:pt-32 lg:pb-36">
      <h2 id="last-call" className="type-hero">Go find your cable.</h2>
      <div className="mt-10"><DownloadButtons release={release} /></div>
    </section>
  )
}
