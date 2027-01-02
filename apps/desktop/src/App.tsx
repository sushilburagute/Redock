import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { connect, STOPPED, type Connection, type Status } from './api/client'
import { ConnectionContext, useStatus } from './api/queries'
import { PlayerProvider } from './components/Player'
import { SongMenuProvider } from './components/SongMenu'
import { Toasts } from './components/Toasts'
import { Sidebar } from './components/Sidebar'
import { StatusBar } from './components/StatusBar'
import { TitleBar } from './components/TitleBar'
import { Mishap } from './components/Mishap'
import { ReviewSheet } from './features/changes/ReviewSheet'
import { WorkingCard } from './features/changes/WorkingCard'
import { ChangesPage } from './features/changes/ChangesPage'
import { ClaudePage } from './features/claude/ClaudePage'
import { DuplicatesPage } from './features/duplicates/DuplicatesPage'
import { IntakePage } from './features/intake/IntakePage'
import { IPodPage } from './features/ipod/IPodPage'
import { RecoveryBanner } from './features/recovery/RecoveryBanner'
import { Introduction } from './features/intro/Introduction'
import { CoverFlowPage } from './features/coverflow/CoverFlowPage'
import { AnalyticsPage } from './features/analytics/AnalyticsPage'
import { LibraryPage } from './features/library/LibraryPage'
import { PlaylistsPage } from './features/playlists/PlaylistsPage'
import { SettingsPage } from './features/settings/SettingsPage'
import { SetupPage } from './features/setup/SetupPage'
import { CannotStart } from './features/start/CannotStart'
import { Lost } from './features/start/Lost'
import { Starting } from './features/start/Starting'
import { TagsPage } from './features/tags/TagsPage'
import { VideosPage } from './features/videos/VideosPage'
import { UpdateCard } from './features/updates/UpdateCard'
import { songs } from './lib/format'
import { tellService } from './lib/problems'
import { useIntro } from './lib/intro'
import { useRoute, type Route } from './lib/route'
import { useSidebar } from './lib/sidebar'
import { spreadNext } from './lib/spread'
import { say } from './lib/toast'
import { useUpdate, useUpdateChecks } from './lib/updates'

const PAGES: Record<Route, () => React.ReactNode> = {
  coverflow: CoverFlowPage,
  library: LibraryPage,
  analytics: AnalyticsPage,
  add: IntakePage,
  ipod: IPodPage,
  playlists: PlaylistsPage,
  videos: VideosPage,
  changes: ChangesPage,
  duplicates: DuplicatesPage,
  tags: TagsPage,
  claude: ClaudePage,
  settings: SettingsPage,
}

/** Starting the service again, for when it couldn't start or stopped answering. */
interface Restart {
  busy: boolean
  run: () => void
}

export function App() {
  const queries = useQueryClient()
  const [connection, setConnection] = useState<Connection | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const [began, setBegan] = useState(() => Date.now())
  const [busy, setBusy] = useState(false)

  const start = useCallback(async (again: boolean) => {
    try {
      const made = await connect(again)
      tellService(made)
      setConnection(made)
      // Each start has its own keys, so covers and lists are asked for again.
      if (again) void queries.invalidateQueries()
    } catch (error) {
      setConnection(null)
      // The app gives its reason as plain words, not as an error.
      setProblem(error instanceof Error ? error.message : String(error))
    }
    setBusy(false)
  }, [queries])
  // eslint-disable-next-line react-hooks/set-state-in-effect -- only once the service has answered
  useEffect(() => void start(false), [start])

  const restart: Restart = {
    busy,
    run: () => {
      setBusy(true)
      setProblem(null)
      setBegan(Date.now())
      void start(true)
    },
  }
  useUpdateChecks(restart.run)
  // A newer Redock may be what puts this right, so it's offered here too.
  if (problem) return <Window><CannotStart reason={problem} onRetry={restart.run} /><Corner><UpdateCard /></Corner></Window>
  if (!connection) return <Window><Starting began={began} /></Window>
  return (
    <ConnectionContext.Provider value={connection}>
      <Shell began={began} restart={restart} />
    </ConnectionContext.Provider>
  )
}

/** Notices what happens for the first time with a music folder or an iPod. */
function useFirsts(status: Status | undefined) {
  const unread = useRef(false)
  const { library, ipod, match } = status ?? {}
  useEffect(() => { if (library?.last_scan === null) spreadNext() }, [library?.last_scan])
  useEffect(() => {
    if (ipod?.last_read === null) unread.current = true
    if (!ipod?.last_read || !unread.current) return
    unread.current = false
    say(match && library?.last_scan ? `${ipod.name} is ready. ${songs(match.both)} on it match your library.` : `${ipod.name} is ready.`)
  }, [ipod?.last_read, ipod?.name, library?.last_scan, match])
}

function Shell({ began, restart }: { began: number; restart: Restart }) {
  const status = useStatus()
  const { route } = useRoute()
  const sidebar = useSidebar()
  const updating = useUpdate().step === 'installing'
  const newHere = Boolean(status.data && !status.data.library)
  const intro = useIntro(newHere)
  useFirsts(status.data)
  if (status.error && !status.data && !restart.busy) return <Window><CannotStart reason={status.error.message === STOPPED ? 'not_started' : status.error.message} onRetry={restart.run} /></Window>
  if (!status.data) return <Window><Starting began={began} /></Window>
  if (intro) {
    return (
      <Window>
        <div className="flex min-h-0 flex-1 flex-col p-1.5 pt-0"><Introduction newHere={newHere} /></div>
      </Window>
    )
  }
  if (!status.data.library) {
    return (
      <Window>
        <div className="flex min-h-0 flex-1 flex-col px-1.5"><SetupPage /></div>
        <StatusBar />
      </Window>
    )
  }
  const Current = PAGES[route]
  return (
    <PlayerProvider>
    <SongMenuProvider>
    <Window sidebar={sidebar}>
      <div className="flex min-h-0 flex-1 animate-fade">
        <Sidebar open={sidebar.open} />
        <div className="flex min-w-0 flex-1 flex-col gap-1.5 pr-1.5">
          <RecoveryBanner />
          <Mishap key={route}><Current /></Mishap>
        </div>
      </div>
      <StatusBar />
    </Window>
    <Corner><WorkingCard /><UpdateCard status={status.data} /></Corner>
    {(status.error || restart.busy) && !updating && <Lost message={status.error?.message ?? 'Starting Redock again'} busy={restart.busy} onRestart={restart.run} />}
    <ReviewSheet />
    <Toasts />
    </SongMenuProvider>
    </PlayerProvider>
  )
}

/** Cards that float above every page, one over the other. */
function Corner({ children }: { children: ReactNode }) {
  return <div className="fixed right-3 bottom-11 z-30 flex w-[22rem] flex-col gap-2">{children}</div>
}

function Window({ sidebar, children }: { sidebar?: { open: boolean; toggle: () => void }; children: ReactNode }) {
  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden">
      <TitleBar sidebar={sidebar} />
      {children}
    </div>
  )
}
