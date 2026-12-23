import type { CaseView } from '../api/types'

export type Kind = 'open' | 'clue' | 'swap' | 'retest' | 'closed' | 'copy' | 'back' | 'note' | 'symptom'

/** One saved moment of a case. `caseId` is a copy on the server that nothing else ever changes. */
export interface Step {
  id: string; caseId: string; parent: string | null; kind: Kind; label: string; name?: string
  top: string; p: number; clues: number; at: string
  mark: string // what was known then, to tell whether two moments are the same
  state?: unknown // the workbench keeps everything in the step itself, not on the server
}
export interface Thread { key: string; board: string; number: string; complaint: string; current: string; steps: Step[] }

export const MOST_STEPS = 40
export const FIRST = 'First try'

/** What every copy of a case shares. A copy gets its own id, and may get its own opening time. */
export const keyFor = (file: Pick<CaseView, 'number' | 'board' | 'complaint'>) => `${file.number}/${file.board}/${file.complaint}`

/** Readings, then the swap, then the ending. Two files with the same mark are the same moment. */
export const markOf = (file: Pick<CaseView, 'clues' | 'fix' | 'closed_at'>) => [
  file.clues.map((c) => `${c.test_id}=${c.value}`).join('|'),
  file.fix ? `${file.fix.part}:${file.fix.result}` : '',
  file.closed_at ? 'closed' : '',
].join('~')

const VALUES: Record<string, string> = { yes: 'Yes', no: 'No', none: 'None', gone: 'No short', still: 'Still short' }
const RESULTS = { waiting: '', works: 'it works', mixed: 'one is still off', still_bad: 'no better' }

/** What happened between the step the person was on and the case as it is now. */
export function describe(file: CaseView, from?: Step): { kind: Kind; label: string } {
  if (!from) return file.clues.length || file.fix || file.closed_at ? { kind: 'open', label: 'Picked up here' } : { kind: 'open', label: 'Case opened' }
  const [, fix, end] = from.mark.split('~')
  if (file.closed_at && !end) return { kind: 'closed', label: file.outcome?.correct ? 'Fault found' : 'Case closed' }
  if (file.fix && `${file.fix.part}:${file.fix.result}` !== fix) {
    return file.fix.result === 'waiting' ? { kind: 'swap', label: `Swapped ${file.fix.part}` } : { kind: 'retest', label: `Measured again: ${RESULTS[file.fix.result]}` }
  }
  const last = file.clues.at(-1)
  if (!last || file.clues.length <= from.clues) return { kind: 'back', label: 'Took a reading back' }
  const said = VALUES[last.display] ?? last.display
  return { kind: 'clue', label: last.label.endsWith('?') ? `${last.label} ${said}` : `${last.label}: ${said}` }
}

export const stepOf = (t: Thread, id = t.current) => t.steps.find((q) => q.id === id)

/** A stored step for this very moment: one the person came from, or one that was already tried from here. */
export function twin(t: Thread, mark: string): Step | undefined {
  const here = stepOf(t)
  for (let at = here; at; at = at.parent ? stepOf(t, at.parent) : undefined) if (at.mark === mark) return at
  return t.steps.findLast((q) => q.parent === t.current && q.mark === mark)
}

export const go = (t: Thread, id: string): Thread => (stepOf(t, id) ? { ...t, current: id } : t)

const branches = (t: Thread) => t.steps.filter((q) => q.name && q.parent).length

/** Hangs a new step on the current one, or on `under`. The second step on the same one starts a branch. */
export function add(t: Thread, step: Omit<Step, 'parent'>, under = t.current): Thread {
  const forks = t.steps.some((q) => q.parent === under)
  const name = step.name ?? (forks ? `Branch ${branches(t) + 1}` : undefined)
  return trim({ ...t, current: step.id, steps: [...t.steps, { ...step, parent: under, ...(name && { name }) }] })
}

/** A named branch that starts as a copy of `from`. */
export function duplicate(t: Thread, from: string, id: string, caseId: string, at: string): Thread {
  const old = stepOf(t, from)
  if (!old) return t
  return add(t, { ...old, id, caseId, at, kind: 'copy', label: `Copy of: ${old.label.replace(/^Copy of: /, '')}`, name: `Branch ${branches(t) + 1}` }, from)
}

export const rename = (t: Thread, id: string, name: string): Thread => ({
  ...t, steps: t.steps.map((q) => (q.id === id ? { ...q, name: name.trim().slice(0, 40) || q.name } : q)),
})

/** Lets go of the oldest plain steps when a case has too many. What hung on them moves up to their parent. */
export function trim(t: Thread, most = MOST_STEPS): Thread {
  let steps = t.steps
  while (steps.length > most) {
    const plain = (q: Step) => q.parent !== null && q.id !== t.current
    const old = steps.find((q) => plain(q) && !q.name) ?? steps.find(plain)
    if (!old) break
    steps = steps.filter((q) => q !== old).map((q) => (q.parent === old.id ? { ...q, parent: old.parent } : q))
  }
  return { ...t, steps }
}

export interface Cell { step: Step; col: number; row: number }
/** Every branch gets a row of its own. A step sits one column after the step it came from. */
export function layout(t: Thread): { cells: Cell[]; rows: number; cols: number } {
  const cells: Cell[] = []
  let rows = 0
  const known = new Set(t.steps.map((q) => q.id))
  const walk = (step: Step, col: number, row: number) => {
    cells.push({ step, col, row })
    // The plain follow-up stays on this row, even if a named copy was made before it.
    const next = t.steps.filter((q) => q.parent === step.id)
    const straight = next.find((q) => !q.name)
    if (straight) walk(straight, col + 1, row)
    for (const q of next) if (q !== straight) walk(q, col + 1, rows++)
  }
  for (const q of t.steps) if (!q.parent || !known.has(q.parent)) walk(q, 0, rows++)
  return { cells, rows, cols: Math.max(0, ...cells.map((c) => c.col)) + 1 }
}

/** The few beads that fit in the corner: the row the person is on, the rows changed last, and the newest columns. */
export function glimpse(all: Cell[], current: string, cols: number, rows: number): Cell[] {
  const here = all.find((c) => c.step.id === current)
  if (!here) return []
  const order = [...all].reverse().sort((a, b) => b.step.at.localeCompare(a.step.at)).map((c) => c.row)
  const shown = [...new Set([here.row, ...order])].slice(0, rows).sort((a, b) => a - b)
  const last = Math.max(...all.filter((c) => shown.includes(c.row)).map((c) => c.col))
  const start = Math.max(0, Math.min(last - cols + 1, here.col))
  return all.filter((c) => shown.includes(c.row) && c.col >= start && c.col < start + cols)
    .map((c) => ({ ...c, col: c.col - start, row: shown.indexOf(c.row) }))
}

/* A version as a file */
export interface Saved {
  format: 'second-spark-version'; version: 1; board: { id: string; name: string }; case: string; complaint: string; step: string
  saved_at: string; readings: { test: string; reading: string; healthy: string; ok: boolean }[]
  suspects: { part: string; percent: number }[]; case_id: string; own_board?: unknown
}

export function toFile(file: CaseView, boardName: string, step: Step, own: unknown): Saved {
  return {
    format: 'second-spark-version', version: 1, board: { id: file.board, name: boardName }, case: file.number, complaint: file.complaint,
    step: step.name ? `${step.name}, ${step.label}` : step.label, saved_at: step.at,
    readings: file.clues.map((c) => ({ test: c.label, reading: VALUES[c.display] ?? c.display, healthy: c.healthy, ok: c.ok })),
    suspects: file.suspects.slice(0, 5).map((q) => ({ part: q.part ?? 'something not on the list', percent: Math.round(q.p * 1000) / 10 })),
    case_id: file.id, ...(own ? { own_board: own } : {}),
  }
}

/** Reads a saved file, or says in one sentence why it cannot. */
export function fromFile(text: string): Saved | string {
  let got: Partial<Saved> | null
  try {
    got = JSON.parse(text) as Partial<Saved> | null
  } catch {
    return 'That file could not be read. Pick the .json file that Export made.'
  }
  if (got?.format !== 'second-spark-version') return 'That is not a saved version from this bench.'
  if (got.version !== 1) return 'That file was made by a newer version of this bench.'
  if (typeof got.case_id !== 'string' || !/^[\w-]{8,6000}$/.test(got.case_id) || typeof got.board?.id !== 'string') return 'That file is damaged, so the case in it cannot be opened.'
  return got as Saved
}
