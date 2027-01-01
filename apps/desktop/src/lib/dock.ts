export const CONTACTS = 30

/**
 * How many of the 30 contacts are lit. All 30 only ever means every song matches, and
 * none only ever means no song does, so rounding can't hide the last few.
 */
export function litContacts(matched: number, total: number): number {
  if (total === 0 || matched === 0) return 0
  if (matched >= total) return CONTACTS
  return Math.min(CONTACTS - 1, Math.max(1, Math.round((matched / total) * CONTACTS)))
}
