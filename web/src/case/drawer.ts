import type { CaseView, ClosedCase } from '../api/types'

const KEY = 'second-spark.drawer'
const MOST = 30

const read = (): ClosedCase[] => {
  try {
    const found: unknown = JSON.parse(localStorage.getItem(KEY) ?? '[]')
    return Array.isArray(found) ? (found as ClosedCase[]) : []
  } catch {
    return []
  }
}

/** Remember a closed practice case in this browser, because some hosts keep no cases on the server. */
export function keep(file: CaseView, boardName: string): void {
  if (file.mode !== 'practice' || !file.outcome?.truth || !file.closed_at) return
  const { label, part } = file.outcome.truth
  const entry: ClosedCase = {
    id: file.id, board: file.board, board_name: boardName, mode: file.mode, simulated: true,
    label, part, tests: file.outcome.tests_used, closed_at: file.closed_at,
  }
  try {
    localStorage.setItem(KEY, JSON.stringify([entry, ...read()].slice(0, MOST)))
  } catch { /* storage is full or blocked: the drawer is only a convenience */ }
}

/** The server's cases and this browser's, newest first, each once. */
export function drawer(server: ClosedCase[], own = read()): ClosedCase[] {
  const seen = new Set<string>()
  return [...server, ...own]
    .filter((c) => !seen.has(c.id) && seen.add(c.id))
    .sort((a, b) => b.closed_at.localeCompare(a.closed_at))
}
