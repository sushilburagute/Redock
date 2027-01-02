import { keepPreviousData, useMutation, useQuery, useQueryClient, type QueryClient, type UseQueryResult } from '@tanstack/react-query'
import { createContext, useContext } from 'react'
import { limit } from '../lib/limit'
import { review } from '../lib/review'
import { type BatchDetail, type Connection, type OnlineChoice, type Song, type Status, type StyleChoice, type TagValue, type VideoDetails, unwrap } from './client'

export type { OnlineChoice, StyleChoice }

export const ConnectionContext = createContext<Connection | null>(null)

function useConnection(): Connection {
  const connection = useContext(ConnectionContext)
  if (!connection) throw new Error('No connection')
  return connection
}

const HOUR = 3_600_000

/** What a page needs to know about something it loads. */
export interface Loaded<T> {
  data: T | undefined
  error: Error | null
  refetch: () => unknown
  /** It's from before something changed, and the new one is on its way. */
  old?: boolean
}

/** The newest answer of one kind, such as the songs from before a scan. */
export function lastGood<T>(client: QueryClient, kind: unknown): T | undefined {
  const good = client.getQueryCache().findAll({ queryKey: [kind] }).filter((query) => query.state.data !== undefined)
  return good.sort((a, b) => b.state.dataUpdatedAt - a.state.dataUpdatedAt)[0]?.state.data as T | undefined
}

/** Failing to load something again keeps what was there. `main.tsx` says that it's old. */
const KEEP = { placeholderData: keepPreviousData, meta: { keep: true } }

function useKept<T>(kind: string, { data, error, refetch, isPlaceholderData }: UseQueryResult<T>): Loaded<T> {
  const client = useQueryClient()
  return { data: data ?? (error ? lastGood<T>(client, kind) : undefined), error, refetch, old: isPlaceholderData }
}

/** The ones that failed with nothing to show instead. */
export const lost = (...all: Loaded<unknown>[]) => all.filter((one) => one.error && one.data === undefined)

/** For actions with no place of their own to say that they failed. `main.tsx` says it. */
const TELL = { meta: { tell: true } }

export function useStatus() {
  const { api } = useConnection()
  return useQuery({
    queryKey: ['status'],
    queryFn: () => unwrap(api.GET('/api/v1/status')),
    refetchInterval: (query) => (query.state.data?.jobs.length || query.state.data?.ipod?.reading ? 700 : 2500),
  })
}

/**
 * Changes when a scan or a read has finished. Not while one is running, or every list
 * would load again for each batch of songs.
 */
function revision(status: Status | undefined) {
  if (!status) return null
  const { library, ipod, match } = status
  return [library?.path, library?.last_scan, ipod?.last_read, match.both].join('|')
}

export function useSongs() {
  const { api } = useConnection()
  const at = revision(useStatus().data)
  return useKept('songs', useQuery({
    queryKey: ['songs', at],
    enabled: at !== null,
    ...KEEP,
    queryFn: async () => (await unwrap(api.GET('/api/v1/tracks'))).songs,
    staleTime: Infinity,
  }))
}

export function useComparison() {
  const { api } = useConnection()
  const at = revision(useStatus().data)
  return useKept('comparison', useQuery({
    queryKey: ['comparison', at],
    enabled: at !== null,
    ...KEEP,
    queryFn: () => unwrap(api.GET('/api/v1/reports/ipod')),
    staleTime: Infinity,
  }))
}

export function useSaveSupportFile() {
  const { api } = useConnection()
  return useMutation({ mutationFn: (path: string) => unwrap(api.POST('/api/v1/support', { body: { path } })) })
}

/** The service's log, read again every few seconds while someone looks at it. */
export function useLog() {
  const { api } = useConnection()
  return useQuery({ queryKey: ['log'], queryFn: () => unwrap(api.GET('/api/v1/logs')), refetchInterval: 4000, gcTime: 0 })
}

/** What Redock keeps on the computer. Measured again each time Settings shows it. */
export function useStorage() {
  const { api } = useConnection()
  return useQuery({ queryKey: ['storage'], queryFn: () => unwrap(api.GET('/api/v1/storage')), staleTime: 0, gcTime: 0 })
}

export function useClearCache() {
  const { api } = useConnection()
  const client = useQueryClient()
  return useMutation({
    mutationFn: () => unwrap(api.DELETE('/api/v1/storage/cache')),
    onSettled: () => client.invalidateQueries({ queryKey: ['storage'] }),
  })
}

/** New plays found at each read of the iPod. */
export function useListening() {
  const { api } = useConnection()
  const at = revision(useStatus().data)
  return useKept('listening', useQuery({
    queryKey: ['listening', at],
    enabled: at !== null,
    ...KEEP,
    queryFn: async () => (await unwrap(api.GET('/api/v1/reports/listening'))).days,
    staleTime: Infinity,
  }))
}

export function useTagProblems() {
  const { api } = useConnection()
  const at = revision(useStatus().data)
  return useKept('tag-problems', useQuery({
    queryKey: ['tag-problems', at],
    enabled: at !== null,
    ...KEEP,
    queryFn: async () => (await unwrap(api.GET('/api/v1/reports/tag-problems'))).problems,
    staleTime: Infinity,
  }))
}

export function useDuplicates() {
  const { api } = useConnection()
  const status = useStatus().data
  const at = revision(status)
  // While Redock is still listening, look again every couple of hundred songs.
  const heard = Math.ceil((status?.library?.waiting_to_be_heard ?? 0) / 200)
  return useKept('duplicates', useQuery({
    queryKey: ['duplicates', at, heard],
    enabled: at !== null,
    ...KEEP,
    queryFn: async () => (await unwrap(api.GET('/api/v1/reports/duplicates'))).groups,
    staleTime: Infinity,
  }))
}

function useMediaKey() {
  const { api } = useConnection()
  return useQuery({
    queryKey: ['media-key'],
    queryFn: async () => (await unwrap(api.GET('/api/v1/media-key'))).query,
    staleTime: 12 * HOUR,
    refetchInterval: 12 * HOUR,
  }).data
}

const fewAtOnce = limit(3)

/** A song's loudness along its length. Null when it can't be drawn. */
export function useWaveform(song: Song | null): number[] | null | undefined {
  const { api } = useConnection()
  return useQuery({
    queryKey: ['waveform', song?.id],
    enabled: Boolean(song?.in_library && !song.problem),
    staleTime: Infinity,
    gcTime: HOUR,
    retry: false,
    queryFn: async ({ signal }) => {
      // Rows that are only passing by, as a list is scrolled, aren't worth asking about.
      await new Promise((resolve) => setTimeout(resolve, 200))
      return fewAtOnce(async () => {
        const { data } = await api.GET('/api/v1/tracks/{track_id}/waveform', { params: { path: { track_id: Number(song?.id.slice(1)) } } })
        return data?.levels ?? null
      }, signal)
    },
  }).data
}

export type Media = (songId: string, what: 'cover/small' | 'cover/large' | 'audio') => string | undefined

/** Addresses for covers and audio. Songs that are only on the iPod have none. */
export function useMedia(): Media {
  const { base } = useConnection()
  const key = useMediaKey()
  return (songId, what) =>
    key && songId.startsWith('m') ? `${base}/api/v1/media/${songId.slice(1)}/${what}?${key}` : undefined
}

/** Changes whenever a batch is proposed or moves on, and while one is being worked on. */
function changesRevision(status: Status | undefined) {
  if (!status) return null
  return status.changes_revision + status.jobs.filter((job) => job.kind === 'batch').map((job) => job.done).join()
}

export function useBatches() {
  const { api } = useConnection()
  const at = changesRevision(useStatus().data)
  return useKept('batches', useQuery({
    queryKey: ['batches', at],
    enabled: at !== null,
    ...KEEP,
    queryFn: async () => (await unwrap(api.GET('/api/v1/batches'))).batches,
  }))
}

export function useBatch(id: number | null) {
  const { api } = useConnection()
  const at = changesRevision(useStatus().data)
  return useQuery({
    queryKey: ['batch', id, at],
    enabled: at !== null && id !== null,
    placeholderData: (previous: BatchDetail | undefined) => (previous?.id === id ? previous : undefined),
    // Its next steps depend on what's connected, and go away as the owner does them.
    refetchInterval: (query) => (query.state.data?.steps.length ? 2500 : false),
    queryFn: () => unwrap(api.GET('/api/v1/batches/{batch_id}', { params: { path: { batch_id: id ?? 0 } } })),
  })
}

/** Addresses for covers inside a proposal. */
export function useProposedCover() {
  const { base } = useConnection()
  const key = useMediaKey()
  return (image: string) => (key ? `${base}/api/v1/media/images/${image}?${key}` : undefined)
}

export function useBatchActions() {
  const { api } = useConnection()
  const client = useQueryClient()
  const onSettled = () => client.invalidateQueries({ queryKey: ['status'] })
  const show = (batch: BatchDetail) => client.setQueriesData({ queryKey: ['batch', batch.id] }, batch)
  const path = (batch_id: number) => ({ params: { path: { batch_id } } })
  return {
    select: useMutation({
      // One at a time and in order, so the last tick is the one that counts.
      mutationKey: ['select'],
      scope: { id: 'select' },
      mutationFn: ({ id, items, selected }: { id: number; items: number[] | null; selected: boolean }) =>
        unwrap(api.PATCH('/api/v1/batches/{batch_id}/items', { ...path(id), body: { item_ids: items, selected } })),
      onSuccess: (batch) => {
        // An earlier answer mustn't undo a tick that is still on its way.
        if (client.isMutating({ mutationKey: ['select'] }) <= 1) show(batch)
      },
      onError: (_error, { id }) => client.invalidateQueries({ queryKey: ['batch', id] }),
    }),
    decide: useMutation({
      mutationFn: async ({ id, action }: { id: number; action: 'approve' | 'reject' | 'continue' | 'undo' }) => {
        await unwrap<unknown>(api.POST(`/api/v1/batches/{batch_id}/${action}`, path(id)))
      },
      onSettled,
    }),
    edit: useMutation({
      mutationFn: async (wanted: { title: string; songIds: string[]; changes: Record<string, TagValue>; cover?: File | null }) => {
        const cover = wanted.cover === undefined ? null : wanted.cover === null ? '' : (await unwrap(
          api.POST('/api/v1/images', {
            body: wanted.cover as unknown as string,
            bodySerializer: (file) => file as unknown as BodyInit,
            headers: { 'Content-Type': 'application/octet-stream' },
          }),
        )).id
        return unwrap(api.POST('/api/v1/batches/edits', {
          body: { title: wanted.title, song_ids: wanted.songIds, changes: wanted.changes, cover },
        }))
      },
      onSettled,
    }),
    forget: useMutation({ mutationFn: (id: number) => unwrap<unknown>(api.DELETE('/api/v1/batches/{batch_id}', path(id))), onSettled }),
    removeSongs: useMutation({
      mutationFn: (wanted: { title: string; songIds: string[] }) =>
        unwrap(api.POST('/api/v1/batches/removals', { body: { title: wanted.title, song_ids: wanted.songIds } })),
      onSettled,
    }),
    sync: useMutation({ mutationFn: () => unwrap(api.POST('/api/v1/batches/sync')), onSettled }),
    copy: useMutation({
      mutationFn: (wanted: { title: string; songIds: string[] }) =>
        unwrap(api.POST('/api/v1/batches/copies', { body: { title: wanted.title, song_ids: wanted.songIds } })),
      onSettled,
    }),
    sendWaiting: useMutation({ ...TELL, mutationFn: () => unwrap(api.POST('/api/v1/batches/waiting/continue')), onSettled }),
    seenLostSongs: useMutation({ ...TELL, mutationFn: () => unwrap(api.POST('/api/v1/device/lost-songs/seen')), onSettled }),
    eject: useMutation({ mutationFn: () => unwrap(api.POST('/api/v1/device/eject')), onSettled }),
  }
}

export function useBackups() {
  const { api } = useConnection()
  const status = useStatus().data
  const working = status?.jobs.filter((job) => job.kind === 'backup' || job.kind === 'restore').map((job) => job.id).join()
  return useKept('backups', useQuery({
    queryKey: ['backups', working, status?.ipod?.connected],
    // A quick one can start and end between two looks at the status.
    refetchInterval: (query) => (['waiting', 'running'].includes(query.state.data?.last_result?.status ?? '') ? 700 : false),
    ...KEEP,
    queryFn: () => unwrap(api.GET('/api/v1/backups')),
  }))
}

export function useBackupActions() {
  const { api } = useConnection()
  const client = useQueryClient()
  const onSettled = async () => {
    await client.invalidateQueries({ queryKey: ['status'] })
    await client.invalidateQueries({ queryKey: ['backups'] })
  }
  return {
    chooseFolder: useMutation({ mutationFn: (path: string) => unwrap(api.PUT('/api/v1/backups/folder', { body: { path } })), onSettled }),
    backUp: useMutation({ mutationFn: () => unwrap(api.POST('/api/v1/backups')), onSettled }),
    restore: useMutation({
      mutationFn: (id: string) => unwrap(api.POST('/api/v1/backups/{backup_id}/restore', { params: { path: { backup_id: id } } })),
      onSettled,
    }),
    recover: useMutation({
      mutationFn: (keep_current: boolean) => unwrap(api.POST('/api/v1/device/recover', { body: { keep_current } })),
      onSettled,
    }),
  }
}

export function usePlaylists() {
  const { api } = useConnection()
  const status = useStatus().data
  const at = changesRevision(status)
  return useKept('playlists', useQuery({
    queryKey: ['playlists', at, status?.ipod?.last_read],
    enabled: at !== null,
    ...KEEP,
    queryFn: async () => (await unwrap(api.GET('/api/v1/playlists'))).playlists,
  }))
}

/** Newer playlist files are UTF-8, and iTunes also writes UTF-16. Older ones use Windows' own letters. */
async function textOf(file: File): Promise<string> {
  const bytes = new Uint8Array(await file.arrayBuffer())
  if (bytes[0] === 0xff && bytes[1] === 0xfe) return new TextDecoder('utf-16le').decode(bytes)
  if (bytes[0] === 0xfe && bytes[1] === 0xff) return new TextDecoder('utf-16be').decode(bytes)
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes)
  } catch {
    return new TextDecoder('windows-1252').decode(bytes)
  }
}

/** Saving a playlist is approving it, so these apply at once. Changes can undo them. */
export function usePlaylistActions() {
  const { api } = useConnection()
  const client = useQueryClient()
  const onSettled = async () => {
    await client.invalidateQueries({ queryKey: ['status'] })
    await client.invalidateQueries({ queryKey: ['playlists'] })
  }
  const path = (playlist_id: string) => ({ params: { path: { playlist_id } } })
  return {
    save: useMutation({
      mutationFn: (draft: { id: string | null; name: string; songIds: string[] }) =>
        unwrap(api.POST('/api/v1/playlists', { body: { id: draft.id, name: draft.name, song_ids: draft.songIds } })),
      onSettled,
    }),
    remove: useMutation({ mutationFn: (id: string) => unwrap(api.DELETE('/api/v1/playlists/{playlist_id}', path(id))), onSettled }),
    /** Finds a playlist file's songs in the library. Nothing is saved. */
    read: useMutation({ mutationFn: async (file: File) => unwrap(api.POST('/api/v1/playlists/read', { body: { filename: file.name, text: await textOf(file) } })) }),
    exportTo: useMutation({
      mutationFn: ({ id, folder }: { id: string; folder: string }) =>
        unwrap(api.POST('/api/v1/playlists/{playlist_id}/export', { ...path(id), body: { folder } })),
    }),
    answer: useMutation({
      mutationFn: ({ id, uri, songId }: { id: string; uri: string; songId: string | null }) =>
        unwrap(api.POST('/api/v1/playlists/{playlist_id}/answers', { ...path(id), body: { uri, song_id: songId } })),
      onSettled,
    }),
  }
}

export function useDuplicateActions() {
  const { api } = useConnection()
  const client = useQueryClient()
  return {
    propose: useMutation({
      mutationFn: (groups: { keep: string; remove: string[] }[]) =>
        unwrap(api.POST('/api/v1/batches/duplicates', { body: { groups } })),
      onSettled: () => client.invalidateQueries({ queryKey: ['status'] }),
    }),
    keepApart: useMutation({
      ...TELL,
      mutationFn: (songIds: string[]) => unwrap(api.POST('/api/v1/duplicates/dismissed', { body: { song_ids: songIds } })),
      onSettled: () => client.invalidateQueries({ queryKey: ['duplicates'] }),
    }),
  }
}

export function useIntake() {
  const { api } = useConnection()
  const status = useStatus().data
  const working = status?.jobs.some((job) => job.kind === 'intake')
  return useKept('intake', useQuery({
    queryKey: ['intake', working, status?.library?.online],
    enabled: status !== undefined,
    ...KEEP,
    queryFn: () => unwrap(api.GET('/api/v1/intake')),
  }))
}

export function useIntakeActions() {
  const { api } = useConnection()
  const client = useQueryClient()
  const onSettled = async () => {
    await client.invalidateQueries({ queryKey: ['status'] })
    await client.invalidateQueries({ queryKey: ['intake'] })
  }
  return {
    check: useMutation({ ...TELL, mutationFn: () => unwrap(api.POST('/api/v1/intake/check')), onSettled }),
    chooseFolder: useMutation({ mutationFn: (path: string) => unwrap(api.PUT('/api/v1/intake/folder', { body: { path } })), onSettled }),
    add: useMutation({ mutationFn: (sources: string[]) => unwrap(api.POST('/api/v1/intake/batch', { body: { sources } })), onSettled }),
    setAside: useMutation({ mutationFn: (sources: string[]) => unwrap(api.POST('/api/v1/intake/set-aside', { body: { sources } })), onSettled }),
  }
}

export function useVideos() {
  const { api } = useConnection()
  const status = useStatus().data
  const working = status?.jobs.some((job) => job.kind === 'videos')
  return useKept('videos', useQuery({
    // The iPod's videos decide which ones are already there.
    queryKey: ['videos', working, revision(status)],
    enabled: status !== undefined,
    ...KEEP,
    queryFn: () => unwrap(api.GET('/api/v1/videos')),
  }))
}

export function useVideoActions() {
  const { api } = useConnection()
  const client = useQueryClient()
  const onSettled = async () => {
    await client.invalidateQueries({ queryKey: ['status'] })
    await client.invalidateQueries({ queryKey: ['videos'] })
  }
  return {
    check: useMutation({ ...TELL, mutationFn: () => unwrap(api.POST('/api/v1/videos/check')), onSettled }),
    addFolder: useMutation({ mutationFn: (path: string) => unwrap(api.POST('/api/v1/videos/folders', { body: { path } })), onSettled }),
    removeFolder: useMutation({ mutationFn: (path: string) => unwrap(api.POST('/api/v1/videos/folders/remove', { body: { path } })), onSettled }),
    describe: useMutation({
      mutationFn: ({ id, details }: { id: number; details: VideoDetails }) => unwrap(api.PUT('/api/v1/videos/{video_id}', { params: { path: { video_id: id } }, body: details })),
      onSettled,
    }),
    send: useMutation({ mutationFn: (body: { ids: number[]; quality: 'screen' | 'tv' }) => unwrap(api.POST('/api/v1/videos/batch', { body })), onSettled }),
  }
}

export function useSplitAlbums() {
  const { api } = useConnection()
  const at = revision(useStatus().data)
  return useKept('split-albums', useQuery({
    queryKey: ['split-albums', at],
    enabled: at !== null,
    ...KEEP,
    queryFn: async () => (await unwrap(api.GET('/api/v1/cleanup/albums'))).albums,
  }))
}

export function useFoundOnline() {
  const { api } = useConnection()
  const job = useStatus().data?.jobs.find((item) => item.kind === 'lookup')
  return useKept('found-online', useQuery({
    queryKey: ['found-online', job?.id, job?.done],
    ...KEEP,
    queryFn: () => unwrap(api.GET('/api/v1/cleanup/found')),
  }))
}

export function useStyle() {
  const { api } = useConnection()
  return useQuery({ queryKey: ['tag-style'], queryFn: async () => (await unwrap(api.GET('/api/v1/cleanup/style'))) as StyleChoice })
}

export function useOnline() {
  const { api } = useConnection()
  return useQuery({ queryKey: ['online'], queryFn: async () => (await unwrap(api.GET('/api/v1/cleanup/online'))) as OnlineChoice })
}

export function useCleanupActions() {
  const { api } = useConnection()
  const client = useQueryClient()
  const refresh = (...keys: string[]) => () => Promise.all(keys.map((key) => client.invalidateQueries({ queryKey: [key] })))
  return {
    setStyle: useMutation({ mutationFn: (style: StyleChoice) => unwrap(api.PUT('/api/v1/cleanup/style', { body: style })), onSettled: refresh('tag-style') }),
    previewStyle: useMutation({ mutationFn: (style: StyleChoice) => unwrap(api.POST('/api/v1/cleanup/style/preview', { body: style })) }),
    tidy: useMutation({
      mutationFn: () => unwrap(api.POST('/api/v1/cleanup/tidy')),
      onSuccess: ({ batch_id }) => review(batch_id),
      onSettled: refresh('status'),
    }),
    chooseAlbumArtist: useMutation({
      mutationFn: ({ songIds, albumArtist }: { songIds: string[]; albumArtist: string }) =>
        unwrap(api.POST('/api/v1/cleanup/albums', { body: { song_ids: songIds, album_artist: albumArtist } })),
      onSettled: refresh('status'),
    }),
    setOnline: useMutation({ mutationFn: (online: OnlineChoice) => unwrap(api.PUT('/api/v1/cleanup/online', { body: online })), onSettled: refresh('online') }),
    lookUp: useMutation({
      mutationFn: (songIds: string[]) => unwrap(api.POST('/api/v1/cleanup/lookup', { body: { song_ids: songIds } })),
      onSettled: refresh('status', 'found-online'),
    }),
    useFound: useMutation({
      mutationFn: (choices: Record<string, string[]>) => unwrap(api.POST('/api/v1/cleanup/found', { body: { choices } })),
      onSettled: refresh('status', 'found-online'),
    }),
  }
}

export function useClaudeConnection() {
  const { api } = useConnection()
  return useQuery({ queryKey: ['claude'], queryFn: () => unwrap(api.GET('/api/v1/claude')) })
}

export function useActions() {
  const { api } = useConnection()
  const client = useQueryClient()
  const onSuccess = () => client.invalidateQueries({ queryKey: ['status'] })
  return {
    chooseLibrary: useMutation({
      mutationFn: (path: string) => unwrap(api.PUT('/api/v1/library', { body: { path } })),
      onSuccess,
    }),
    scan: useMutation({ ...TELL, mutationFn: () => unwrap(api.POST('/api/v1/scans/library')), onSuccess }),
    readIPod: useMutation({ ...TELL, mutationFn: () => unwrap(api.POST('/api/v1/scans/ipod')), onSuccess }),
    cancel: useMutation({
      ...TELL,
      mutationFn: (job: number) =>
        unwrap(api.POST('/api/v1/jobs/{job_id}/cancel', { params: { path: { job_id: job } } })),
      onSuccess,
    }),
    replaceClaudeToken: useMutation({
      ...TELL,
      mutationFn: () => unwrap(api.POST('/api/v1/claude/token')),
      onSuccess: (data) => client.setQueryData(['claude'], data),
    }),
  }
}
