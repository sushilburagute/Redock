import { Article, CheckCircle, Desktop, FolderOpen, Globe, Info, Moon, PaintBrush, Sun, Tag, Toolbox, WarningCircle, type Icon } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import appIcon from '../../assets/icon.svg'
import { useActions, useBackupActions, useBackups, useIntake, useIntakeActions, useStatus } from '../../api/queries'
import { Copyable } from '../../components/Copyable'
import { FolderPicker } from '../../components/FolderPicker'
import { Page } from '../../components/Page'
import { Signature } from '../../components/Signature'
import { Button } from '../../components/ui/button'
import { cn } from '../../lib/cn'
import { ago } from '../../lib/format'
import { replayIntro } from '../../lib/intro'
import { go, usePart } from '../../lib/route'
import { setTheme, useTheme, type Theme } from '../../lib/theme'
import { Logs } from './Logs'
import { OnlineServices, TagStyle } from './TagSettings'
import { system } from '../../lib/system'

const GROUPS: { title: string; parts: { id: string; label: string; icon: Icon; show: () => ReactNode }[] }[] = [
  {
    title: 'Your music',
    parts: [
      { id: 'folders', label: 'Folders', icon: FolderOpen, show: Folders },
      { id: 'tags', label: 'Tag rules', icon: Tag, show: TagStyle },
      { id: 'online', label: 'Online lookup', icon: Globe, show: OnlineServices },
    ],
  },
  {
    title: 'Redock',
    parts: [
      { id: 'appearance', label: 'Appearance', icon: PaintBrush, show: Appearance },
      { id: 'helpers', label: 'Helper programs', icon: Toolbox, show: Helpers },
      { id: 'logs', label: 'Logs', icon: Article, show: Logs },
      { id: 'about', label: 'About', icon: Info, show: About },
    ],
  },
]
const PARTS = GROUPS.flatMap((group) => group.parts)

export function SettingsPage() {
  const wanted = usePart()
  const part = PARTS.find((one) => one.id === wanted) ?? PARTS[0]
  const Current = part?.show ?? Folders
  return (
    <Page title="Settings">
      <div className="grid min-h-0 flex-1 grid-cols-[13rem_minmax(0,1fr)] grid-rows-[minmax(0,1fr)]">
        <nav aria-label="Settings" className="scroll-area border-r border-line-subtle p-1.5">
          {GROUPS.map(({ title, parts }) => (
            <section key={title} aria-label={title} className="space-y-px pb-3">
              <h2 className="px-2.5 pt-2 pb-1.5 type-eyebrow text-fg-quaternary">{title}</h2>
              {parts.map(({ id, label, icon: Icon }) => {
                const here = id === part?.id
                return (
                  <button key={id} type="button" aria-current={here ? 'page' : undefined} onClick={() => go('settings', id)} className={cn('group flex h-[30px] w-full items-center gap-2 rounded-md px-2.5 type-ui -outline-offset-2 transition-colors ease-out', here ? 'bg-surface-3 text-fg' : 'hover:bg-surface-2 hover:text-fg')}>
                    <Icon weight={here ? 'fill' : 'regular'} className={cn('shrink-0', !here && 'text-fg-tertiary group-hover:text-fg')} />{label}
                  </button>
                )
              })}
            </section>
          ))}
        </nav>
        <div className="scroll-area px-6 py-5"><Current /></div>
      </div>
    </Page>
  )
}

function Setting({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section className="border-t border-line-subtle py-5 first:border-0 first:pt-0">
      <h2 className="type-section text-fg">{title}</h2>
      {note && <p className="mt-0.5 mb-2.5 max-w-[66ch] type-body text-fg-tertiary">{note}</p>}
      {children}
    </section>
  )
}

/** Every folder Redock uses, in one place. */
function Folders() {
  const library = useStatus().data?.library
  const { chooseLibrary } = useActions()
  const intake = useIntake().data
  const inbox = useIntakeActions().chooseFolder
  const backups = useBackups().data
  const backup = useBackupActions().chooseFolder
  const now = (path: string | null | undefined, more?: string) => path && (
    <p className="mb-2.5 type-body break-all text-fg select-text">{path}{more && <span className="block type-meta text-fg-tertiary">{more}</span>}</p>
  )
  return (
    <>
      <Setting title="Music" note="Your own copy of every song. Redock reads it, and changes it only when you approve something.">
        {now(library?.path, library?.last_scan ? `Scanned ${ago(library.last_scan)}` : 'Not scanned yet')}
        <FolderPicker key={library?.path} quiet label="Choose another folder" name="Music folder" current={library?.path} busy={chooseLibrary.isPending} error={chooseLibrary.error} onChoose={(path) => chooseLibrary.mutate(path)} />
      </Setting>
      <Setting title="New music" note="Where you put downloads for “Add music” to look through.">
        {now(intake?.inbox)}
        <FolderPicker key={intake?.inbox} quiet label={intake?.inbox ? 'Change' : 'Choose'} name="Folder for new songs" current={intake?.inbox ?? undefined} busy={inbox.isPending} error={inbox.error} onChoose={(path) => inbox.mutate(path)} />
      </Setting>
      <Setting title="Backups" note="Where copies of your iPod are kept. Pick a drive with room for all of it.">
        {now(backups?.folder)}
        <FolderPicker key={backups?.folder} quiet label={backups?.folder ? 'Change' : 'Choose'} name="Folder for backups" current={backups?.folder ?? undefined} busy={backup.isPending} error={backup.error} onChoose={(path) => backup.mutate(path)} />
      </Setting>
    </>
  )
}

const THEMES: { id: Theme; label: string; icon: Icon }[] = [
  { id: 'match', label: `Match ${system.name}`, icon: Desktop },
  { id: 'dark', label: 'Dark', icon: Moon },
  { id: 'light', label: 'Light', icon: Sun },
]

function Appearance() {
  const theme = useTheme()
  return (
    <fieldset>
      <legend className="type-section text-fg">Theme</legend>
      <div className="mt-2.5 flex gap-2">
        {THEMES.map(({ id, label, icon: Icon }) => (
          <label key={id} className={cn('group flex h-[30px] items-center gap-1.5 rounded-md border px-2.5 type-ui transition-colors ease-out has-focus-visible:outline-2 has-focus-visible:outline-brand', theme === id ? 'border-brand-border bg-brand-muted text-fg' : 'border-line bg-fill hover:border-line-strong hover:bg-fill-hover hover:text-fg')}>
            <input type="radio" name="theme" value={id} checked={theme === id} onChange={() => setTheme(id)} className="sr-only" />
            <Icon weight={theme === id ? 'fill' : 'regular'} className={theme === id ? '' : 'text-fg-tertiary group-hover:text-fg'} />
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

function Helpers() {
  const tools = useStatus().data?.tools
  const helper = (name: string, use: string, there: boolean | undefined, winget: string, brew: string) => (
    <li className="flex items-start gap-2.5 border-t border-line-subtle py-3 first:border-0 first:pt-0">
      {there ? <CheckCircle weight="fill" className="mt-0.5 shrink-0 text-success" /> : <WarningCircle weight="fill" className="mt-0.5 shrink-0 text-warning" />}
      <div className="min-w-0 max-w-[34rem] flex-1">
        <span className="block type-ui text-fg">{name}, {there ? 'installed' : 'not installed'}</span><span className="type-body text-fg-tertiary">{use}</span>
        {!there && <Copyable label={`Command to install ${name}`} value={system.mac ? `brew install ${brew}` : `winget install --id ${winget} --exact`} />}
      </div>
    </li>
  )
  return (
    <Setting title="Helper programs" note="Free programs that Redock uses. To install one, paste its command into Terminal, then close Redock and open it again.">
      {system.mac && <p className="max-w-[66ch] type-body text-fg-tertiary">The commands need Homebrew. Install it first from brew.sh.</p>}
      <ul className="mt-4">
        {helper('FFmpeg', 'Draws waveforms, and converts songs and videos the iPod can’t play. Needed to add anything to the iPod.', tools?.ffmpeg, 'Gyan.FFmpeg', 'ffmpeg')}
        {helper('Chromaprint', 'Finds duplicates by how they sound, and checks new music for copies.', tools?.fpcalc, 'AcoustID.Chromaprint', 'chromaprint')}
      </ul>
    </Setting>
  )
}

function About() {
  const version = useStatus().data?.version
  return (
    <Setting title="About Redock">
      <img src={appIcon} alt="" width={64} height={64} className="mt-2 mb-3" />
      <p className="mt-1 type-body">Made by Sushil Buragute <Signature className="ml-1" /></p>
      <p className="mt-1 mb-4 max-w-[66ch] type-meta text-fg-tertiary">Redock {version}. Free software under GPL-3.0-or-later, built on the iPod engine from iOpenPod by John Gibbons. Not affiliated with Apple, Spotify or iOpenPod.</p>
      <Button variant="secondary" onClick={replayIntro}>Show the introduction</Button>
    </Setting>
  )
}
