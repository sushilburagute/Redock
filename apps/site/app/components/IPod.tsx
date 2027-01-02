import { CaretRight, Play } from '@phosphor-icons/react/ssr'

export interface Row {
  title: string
  artist: string
  cover: string
}

/** A photo of a black iPod Classic, with its screen drawn here so that the songs on it can change. */
export function IPod({ songs, label, className = '' }: { songs: Row[]; label: string; className?: string }) {
  const first = songs[0]
  return (
    <div role="group" aria-label={label} className={`relative aspect-[505/844] w-[19rem] drop-shadow-[0_2rem_2.5rem_rgb(0_0_0/0.6)] ${className}`}>
      <img src="/pictures/ipod.webp" alt="" width={505} height={844} loading="lazy" className="size-full" />
      <div className="absolute top-[5.33%] left-[9.11%] grid h-[36.97%] w-[82.2%] grid-cols-2 overflow-hidden rounded-[2px] bg-black text-black">
        <div className="min-w-0 bg-white">
          <p className="flex h-4.5 items-center justify-between border-b border-black/30 bg-linear-to-b from-[#f4f5f6] to-[#b9bdc2] px-1.5 text-[0.6875rem] leading-none font-[650]">
            <span className="relative">Songs</span>
            <span aria-hidden className="flex items-center gap-1">
              <Play size={8} weight="fill" className="text-[#3d83c9]" />
              <span className="h-2 w-4 rounded-[1px] border border-black/45 bg-linear-to-b from-[#a5dc7c] to-[#58a62c]" />
            </span>
          </p>
          <ul>
            {songs.map(({ title, artist }, index) => (
              <li key={title} className={`flex animate-arrive items-center justify-between gap-1 px-1.5 py-[0.3125rem] leading-[1.15] ${index ? '' : 'bg-linear-to-b from-[#4f9be0] to-[#2165bd] text-white'}`}>
                <span className="min-w-0">
                  <span className="block truncate text-[0.75rem] font-[650] tracking-[-0.02em]">{title}</span>
                  <span className={`block truncate text-[0.6875rem] tracking-[-0.01em] ${index ? 'text-black/65' : 'text-white'}`}>{artist}</span>
                </span>
                {!index && <CaretRight size={9} weight="bold" aria-hidden className="shrink-0" />}
              </li>
            ))}
          </ul>
        </div>
        {/* As on the iPod, the other half shows the cover of the chosen song. */}
        {first && <img key={first.cover} src={`/pictures/${first.cover}.webp`} alt="" width={600} height={600} loading="lazy" className="size-full animate-arrive object-cover" />}
      </div>
    </div>
  )
}
