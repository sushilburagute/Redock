import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createContext, useContext } from 'react'
import { type Connection, type Status, unwrap } from './client'

export const ConnectionContext = createContext<Connection | null>(null)

function useConnection(): Connection {
  const connection = useContext(ConnectionContext)
  if (!connection) throw new Error('No connection')
  return connection
}

const HOUR = 3_600_000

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
  return useQuery({
    queryKey: ['songs', at],
    enabled: at !== null,
    placeholderData: keepPreviousData,
    queryFn: async () => (await unwrap(api.GET('/api/v1/tracks'))).songs,
    staleTime: Infinity,
  })
}

export function useComparison() {
  const { api } = useConnection()
  const at = revision(useStatus().data)
  return useQuery({
    queryKey: ['comparison', at],
    enabled: at !== null,
    placeholderData: keepPreviousData,
    queryFn: () => unwrap(api.GET('/api/v1/reports/ipod')),
    staleTime: Infinity,
  })
}

export function useTagProblems() {
  const { api } = useConnection()
  const at = revision(useStatus().data)
  return useQuery({
    queryKey: ['tag-problems', at],
    enabled: at !== null,
    placeholderData: keepPreviousData,
    queryFn: async () => (await unwrap(api.GET('/api/v1/reports/tag-problems'))).problems,
    staleTime: Infinity,
  })
}

export function useDuplicates() {
  const { api } = useConnection()
  const status = useStatus().data
  const at = revision(status)
  // While Redock is still listening, look again every couple of hundred songs.
  const heard = Math.ceil((status?.library?.waiting_to_be_heard ?? 0) / 200)
  return useQuery({
    queryKey: ['duplicates', at, heard],
    enabled: at !== null,
    placeholderData: keepPreviousData,
    queryFn: async () => (await unwrap(api.GET('/api/v1/reports/duplicates'))).groups,
    staleTime: Infinity,
  })
}

export type Media = (songId: string, what: 'cover/small' | 'cover/large' | 'audio') => string | undefined

/** Addresses for covers and audio. Songs that are only on the iPod have none. */
export function useMedia(): Media {
  const { api, base } = useConnection()
  const key = useQuery({
    queryKey: ['media-key'],
    queryFn: async () => (await unwrap(api.GET('/api/v1/media-key'))).query,
    staleTime: 12 * HOUR,
    refetchInterval: 12 * HOUR,
  }).data
  return (songId, what) =>
    key && songId.startsWith('m') ? `${base}/api/v1/media/${songId.slice(1)}/${what}?${key}` : undefined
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
    scan: useMutation({ mutationFn: () => unwrap(api.POST('/api/v1/scans/library')), onSuccess }),
    readIPod: useMutation({ mutationFn: () => unwrap(api.POST('/api/v1/scans/ipod')), onSuccess }),
    cancel: useMutation({
      mutationFn: (job: number) =>
        unwrap(api.POST('/api/v1/jobs/{job_id}/cancel', { params: { path: { job_id: job } } })),
      onSuccess,
    }),
    replaceClaudeToken: useMutation({
      mutationFn: () => unwrap(api.POST('/api/v1/claude/token')),
      onSuccess: (data) => client.setQueryData(['claude'], data),
    }),
  }
}
