import { WarningCircle } from '@phosphor-icons/react'
import { useEffect, useState, type ReactNode } from 'react'
import { connect, type Connection } from './api/client'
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
import { TagsPage } from './features/tags/TagsPage'
import { VideosPage } from './features/videos/VideosPage'
import { tellService } from './lib/problems'
import { useIntro } from './lib/intro'
import { useRoute, type Route } from './lib/route'
import { useSidebar } from './lib/sidebar'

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

const START_PROBLEMS: Record<string, string> = {
  already_running: 'Redock is already running. Switch to its window, or close it first.',
  port_in_use: 'Another program is using the address Redock needs (port 47600). Close that program, then open Redock again.',
  newer_data: 'A newer Redock saved your data, and this older one can’t open it. Nothing was changed. Install the newest version.',
  not_in_app: 'This page only works inside the Redock app.',
}

export function App() {
  const [connection, setConnection] = useState<Connection | null>(null)
  const [problem, setProblem] = useState<string | null>(null)

  useEffect(() => {
    connect().then((made) => { tellService(made); setConnection(made) }, (error: unknown) => {
      const reason = error instanceof Error ? error.message : String(error)
      setProblem(START_PROBLEMS[reason] ?? 'Redock’s service didn’t start. Close Redock and open it again.')
    })
  }, [])

  if (problem) return <Notice title="Redock can’t start">{problem}</Notice>
  if (!connection) return <Notice title="Starting Redock" />
  return (
    <ConnectionContext.Provider value={connection}>
      <Shell />
    </ConnectionContext.Provider>
  )
}

function Shell() {
  const status = useStatus()
  const { route } = useRoute()
  const sidebar = useSidebar()
  const newHere = Boolean(status.data && !status.data.library)
  const intro = useIntro(newHere)
  if (status.error && !status.data) return <Notice title="Redock can’t start">{status.error.message}</Notice>
  if (!status.data) return <Notice title="Starting Redock" />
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
      <div className="flex min-h-0 flex-1">
        <Sidebar open={sidebar.open} />
        <div className="flex min-w-0 flex-1 flex-col gap-1.5 pr-1.5">
          {status.error && (
            <p role="alert" className="flex items-center gap-2 rounded-lg border border-danger/30 bg-danger/8 px-4 py-2 type-body text-danger">
              <WarningCircle weight="fill" className="shrink-0" />{status.error.message}
            </p>
          )}
          <RecoveryBanner />
          <Mishap key={route}><Current /></Mishap>
        </div>
      </div>
      <StatusBar />
    </Window>
    <WorkingCard />
    <ReviewSheet />
    <Toasts />
    </SongMenuProvider>
    </PlayerProvider>
  )
}

function Window({ sidebar, children }: { sidebar?: { open: boolean; toggle: () => void }; children: ReactNode }) {
  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden">
      <TitleBar sidebar={sidebar} />
      {children}
    </div>
  )
}

function Notice({ title, children }: { title: string; children?: string }) {
  return (
    <Window>
      <main className="m-1.5 mt-0 flex min-h-0 flex-1 flex-col items-center justify-center rounded-lg border border-line bg-surface-1 px-8 text-center">
        <h1 className="type-title text-fg" role={children ? 'alert' : 'status'}>{title}</h1>
        {children && <p className="mt-1 max-w-[60ch] type-body select-text">{children}</p>}
      </main>
    </Window>
  )
}
