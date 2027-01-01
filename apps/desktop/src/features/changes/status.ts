import type { BatchSummary } from '../../api/client'

type Status = BatchSummary['status']
export type ChangeTone = 'good' | 'ask' | 'warning' | 'bad' | 'quiet'

export const STATUS: Record<Status, string> = {
  proposed: 'To review',
  rejected: 'Rejected',
  applying: 'Applying',
  applied: 'Applied',
  partial: 'Partly applied',
  waiting_for_ipod: 'Waiting for iPod',
  needs_recovery: 'Interrupted',
  undoing: 'Undoing',
  undone: 'Undone',
  undo_partial: 'Partly undone',
}

export const NEEDS_YOU = new Set<Status>(['proposed', 'partial', 'waiting_for_ipod', 'needs_recovery', 'undo_partial'])
/** Those that reached the library, even if they were taken back later. */
export const MERGED = new Set<Status>(['applied', 'partial', 'waiting_for_ipod', 'needs_recovery', 'undoing', 'undone', 'undo_partial', 'applying'])

export function toneOf(status: Status): ChangeTone {
  switch (status) {
    case 'applied':
      return 'good'
    case 'proposed':
    case 'applying':
    case 'undoing':
      return 'ask'
    case 'partial':
    case 'waiting_for_ipod':
    case 'undo_partial':
      return 'warning'
    case 'needs_recovery':
      return 'bad'
    case 'rejected':
    case 'undone':
      return 'quiet'
  }
}
