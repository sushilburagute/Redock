import { Component, type ReactNode } from 'react'
import { noteProblem } from '../lib/problems'
import { go } from '../lib/route'
import { Empty, Page } from './Page'
import { Button } from './ui/button'

/** Keeps one broken page from taking the rest of the app with it. */
export class Mishap extends Component<{ children: ReactNode }, { failed: boolean }> {
  override state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  override componentDidCatch(error: Error) {
    noteProblem(error.stack ?? error.message)
  }

  override render() {
    if (!this.state.failed) return this.props.children
    return (
      <Page title="Something went wrong">
        <Empty tone="wrong" title="This page stopped working" action={<div className="flex gap-2"><Button onClick={() => this.setState({ failed: false })}>Try again</Button><Button variant="secondary" onClick={() => go('settings', 'logs')}>See the log</Button></div>}>
          Your music and iPod aren’t affected. If it keeps happening, copy the log and send it along.
        </Empty>
      </Page>
    )
  }
}
