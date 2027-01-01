import type { Video } from '../../api/client'

export const KINDS: Record<Video['kind'], string> = { movie: 'Film', tv_show: 'TV show', music_video: 'Music video' }

/** The line under a title: where an episode belongs, or who made it. */
export function subtitleOf({ kind, show, season, episode, artist }: Pick<Video, 'kind' | 'show' | 'season' | 'episode' | 'artist'>): string {
  if (kind !== 'tv_show') return artist || (kind === 'movie' ? '' : 'No artist')
  return [show || 'No show', season > 0 && `season ${season}`, episode > 0 && `episode ${episode}`].filter(Boolean).join(', ')
}
