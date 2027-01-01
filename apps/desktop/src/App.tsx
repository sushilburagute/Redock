import { useEffect, useState } from 'react'
import { connect, type Connection } from './api/client'
import { ConnectionContext, useStatus } from './api/queries'
import { Dock } from './components/Dock'
import { Player } from './components/Player'
import { TopBar } from './components/TopBar'
import { ChangesPage } from './features/changes/ChangesPage'
import { ClaudePage } from './features/claude/ClaudePage'
import { DuplicatesPage } from './features/duplicates/DuplicatesPage'
import { IntakePage } from './features/intake/IntakePage'
import { IPodPage } from './features/ipod/IPodPage'
import { LibraryPage } from './features/library/LibraryPage'
import { PlaylistsPage } from './features/playlists/PlaylistsPage'
import { SettingsPage } from './features/settings/SettingsPage'
import { SetupPage } from './features/setup/SetupPage'
import { TagsPage } from './features/tags/TagsPage'
import { useRoute, type Route } from './lib/route'

const PAGES: Record<Route, () => React.ReactNode> = {
  library: LibraryPage,
  add: IntakePage,
  ipod: IPodPage,
  playlists: PlaylistsPage,
  changes: ChangesPage,
  duplicates: DuplicatesPage,
  tags: TagsPage,
  claude: ClaudePage,
  settings: SettingsPage,
}

const START_PROBLEMS: Record<string, string> = {
  already_running: 'Redock is already running. Switch to its window, or close it first.',
  port_in_use: 'Another program is using the address Redock needs (port 47600). Close that program, then open Redock again.',
  not_in_app: 'This page only works inside the Redock app.',
}

export function App() {
  const [connection, setConnection] = useState<Connection | null>(null)
  const [problem, setProblem] = useState<string | null>(null)

  useEffect(() => {
    connect().then(setConnection, (error: unknown) => {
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
  if (status.error && !status.data) return <Notice title="Redock can’t start">{status.error.message}</Notice>
  if (!status.data) return <Notice title="Starting Redock" />
  if (!status.data.library) {
    return <div className="flex h-full flex-col pt-3"><SetupPage /><Dock /></div>
  }
  const Current = PAGES[route]
  return (
    <div className="flex h-full flex-col">
      <TopBar />
      {status.error && <p role="alert" className="mx-3 mb-2 rounded-md bg-face px-4 py-2 text-hold">{status.error.message}</p>}
      <Player><Current /></Player>
      <div className="h-3 shrink-0" />
      <Dock />
    </div>
  )
}

function Notice({ title, children }: { title: string; children?: string }) {
  return (
    <main className="m-3 flex h-[calc(100%-1.5rem)] flex-col justify-center rounded-lg bg-face px-[10%]">
      <h1 className="wide text-2xl font-semibold" role={children ? 'alert' : 'status'}>{title}</h1>
      {children && <p className="mt-2 max-w-[60ch] text-ink-soft">{children}</p>}
    </main>
  )
}
