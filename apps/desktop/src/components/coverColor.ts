import { useQuery } from '@tanstack/react-query'
import type { CSSProperties } from 'react'
import type { Song } from '../api/client'
import { useMedia } from '../api/queries'
import { readCoverColor } from '../lib/coverColor'
import { useLook } from '../lib/theme'

/**
 * Sets `--cover-color` from a song's cover, for the element it's given to and all inside.
 * Undefined when there's no colour to take, or the owner turned this off. It's for
 * decoration only: words and buttons keep the theme's colours, which are known to read well.
 */
export function useCoverColor(song: Song | null | undefined): CSSProperties | undefined {
  const { covers } = useLook()
  const address = useMedia()(song?.id ?? '', 'cover/small')
  const color = useQuery({
    queryKey: ['cover-color', song?.cover],
    enabled: Boolean(covers && address && song?.has_artwork && song.cover),
    staleTime: Infinity,
    retry: false,
    queryFn: () => readCoverColor(address ?? ''),
  }).data
  return covers && song && color ? ({ '--cover-color': `oklch(var(--cover-lightness) ${color.chroma} ${color.hue})` } as CSSProperties) : undefined
}
