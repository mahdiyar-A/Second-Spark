import type { BoardView, CaseView, Notes, Spot, Taken } from '../api/types'
import { add, go, twin, type Kind, type Step, type Thread } from '../versions/tree'
import type { Mended } from '../repair/mendLogic'
import { sayValue, type Talk } from './logic'

export interface Stuck { part: string; text: string }
/** Everything a person put on the workbench for one board. */
export interface Work { readings: Taken[]; symptoms: string[]; notes: Stuck[]; questions: Talk[]; fixes?: Mended[] }
export interface WorkThread extends Thread { tips?: Notes }

export const EMPTY: Work = { readings: [], symptoms: [], notes: [], questions: [] }
export const keyOfWork = (board: string) => `work/${board}`
const MOST_TALKS = 16

const markOfWork = (w: Work) => JSON.stringify([
  [...w.readings].sort((a, b) => a.id.localeCompare(b.id)).map((r) => [r.id, r.value]), [...w.symptoms].sort(), w.notes.map((q) => [q.part, q.text]), ...(w.fixes?.length ? [w.fixes.map((q) => [q.part, q.at])] : []),
])

export const workAt = (step: Step | undefined): Work => ({ ...EMPTY, ...(step?.state as Partial<Work> | undefined) })
export const workOf = (t: WorkThread): Work => workAt(t.steps.find((q) => q.id === t.current))

const stepFor = (w: Work, kind: Kind, label: string, id: string, at: string) =>
  ({ id, caseId: '', kind, label, top: '', p: 0, clues: w.readings.length, at, mark: markOfWork(w), state: w })

export function begin(board: Pick<BoardView, 'id' | 'name'>, id: string, at: string): WorkThread {
  return { key: keyOfWork(board.id), board: board.id, number: board.name, complaint: '', current: id, steps: [{ ...stepFor(EMPTY, 'open', 'Board laid on the bench', id, at), parent: null }] }
}

/** A changed bench is a new step. Undoing the last change goes back to the step before it. */
export function advance(t: WorkThread, next: Work, kind: Kind, label: string, id: string, at: string): WorkThread {
  const step = stepFor(next, kind, label, id, at)
  const now = t.steps.find((q) => q.id === t.current)
  if (now?.mark === step.mark) return { ...t, steps: t.steps.map((q) => (q.id === t.current ? { ...q, state: next } : q)) }
  const back = twin(t, step.mark)
  if (back && workAt(back).questions.length === next.questions.length) return go(t, back.id) as WorkThread
  return add(t, step) as WorkThread
}

/** An answer belongs to the step it was asked on. It does not make a new one. */
export const answered = (t: WorkThread, talk: Talk): WorkThread => {
  const w = workOf(t)
  return advance(t, { ...w, questions: [...w.questions, talk].slice(-MOST_TALKS) }, 'open', '', '', '')
}

export const withReading = (w: Work, id: string, value: number | null): Work =>
  ({ ...w, readings: w.readings.some((r) => r.id === id) ? w.readings.map((r) => (r.id === id ? { id, value } : r)) : [...w.readings, { id, value }] })
export const withNote = (w: Work, part: string, text: string): Work => {
  const rest = w.notes.filter((q) => q.part !== part)
  return { ...w, notes: text.trim() ? [...rest, { part, text: text.trim().slice(0, 160) }] : rest }
}

/** Readings typed during the guided diagnosis belong to the same board, so they come back with the person. */
let carried: { board: string; readings: Taken[] } | null = null
export function carry(file: CaseView) {
  if (file.mode !== 'repair') return
  carried = { board: file.board, readings: file.clues.filter((c) => c.value === null || typeof c.value === 'number' || c.value === 'OL').map((c) => ({ id: c.test_id, value: typeof c.value === 'number' ? c.value : null })) }
}
export function unpack(board: string, w: Work, spots: Spot[]): Work | null {
  const got = carried?.board === board ? carried.readings : []
  carried = null
  const fresh = got.filter((r) => spots.some((s) => s.id === r.id) && !w.readings.some((q) => q.id === r.id && q.value === r.value))
  return fresh.length ? fresh.reduce((all, r) => withReading(all, r.id, r.value), w) : null
}

/** One step as a file that can be read without this bench. */
export function workFile(board: BoardView, spots: Spot[], step: Step) {
  const w = workAt(step)
  return {
    format: 'second-spark-workbench', version: 1, board: { id: board.id, name: board.name }, step: step.name ? `${step.name}, ${step.label}` : step.label, saved_at: step.at,
    readings: w.readings.flatMap((r) => { const s = spots.find((q) => q.id === r.id); return s ? [{ spot: s.label, reading: sayValue(r.value, s.unit), healthy: s.healthy }] : [] }),
    symptoms: w.symptoms.map((id) => board.symptoms.find((q) => q.id === id)?.label ?? id), notes: w.notes,
    questions: w.questions.map((q) => ({ question: q.q, answer: q.answer.text, sources: q.answer.cites.map((c) => ({ mark: c.n, label: c.label, ...(c.url && { url: c.url }) })) })),
  }
}
