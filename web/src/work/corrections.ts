import type { BoardPlan, BoardView, Spot } from '../api/types'
import { add, type Step } from '../versions/tree'
import { keyOfWork, workOf, type WorkThread } from './saved'
import { sayValue, type Focus } from './logic'

/** One thing a person changed on a board, and the plan as it was without it. */
export interface Correction { key: string; at: Focus; what: string; was: string; now: string; undo: (plan: BoardPlan) => BoardPlan }

/** The board as its file says it is: what every correction is held against. */
export interface Printed { value: (ref: string) => string; label: (net: string) => string }

type Marks = 'values' | 'labels' | 'healthy' | 'jobs'
const without = (plan: BoardPlan, field: Marks, key: string, back?: string): BoardPlan => {
  const rest = Object.fromEntries(Object.entries(plan[field] ?? {}).filter(([k]) => k !== key))
  return { ...plan, [field]: back === undefined ? rest : { ...rest, [key]: back } }
}
export const sayRange = ([low, high]: [number, number | null], unit: string) => (high === null ? `${sayValue(low, unit)} or more` : `${sayValue(low, unit)} to ${sayValue(high, unit)}`)

/** Everything that differs between the plan as it was read and the plan as it is now. */
export function corrections(first: BoardPlan, plan: BoardPlan, printed: Printed, spots: Spot[]): Correction[] {
  const out: Correction[] = []
  const differs = (field: 'values' | 'labels' | 'jobs') => Object.entries(plan[field] ?? {}).filter(([k, v]) => first[field]?.[k] !== v)
  for (const [ref, now] of differs('values')) out.push({ key: `value ${ref}`, at: { kind: 'part', id: ref }, what: `Value of ${ref}`, was: first.values?.[ref] ?? printed.value(ref), now, undo: (p) => without(p, 'values', ref, first.values?.[ref]) })
  for (const [ref, now] of differs('jobs')) out.push({ key: `job ${ref}`, at: { kind: 'part', id: ref }, what: `What ${ref} does`, was: first.jobs[ref] ?? '', now, undo: (p) => without(p, 'jobs', ref, first.jobs[ref]) })
  if (plan.volts !== first.volts) out.push({ key: 'input', at: { kind: 'part', id: plan.part }, what: 'Input voltage', was: `${first.volts} V`, now: `${plan.volts} V`, undo: (p) => ({ ...p, volts: first.volts }) })
  for (const r of plan.regulators) {
    const old = first.regulators.find((q) => q.ref === r.ref)
    if (old && old.volts !== r.volts) out.push({ key: `volts ${r.ref}`, at: { kind: 'part', id: r.ref }, what: `What ${r.ref} makes`, was: `${old.volts} V`, now: `${r.volts} V`, undo: (p) => ({ ...p, regulators: p.regulators.map((q) => (q.ref === r.ref ? { ...q, volts: old.volts } : q)) }) })
  }
  for (const [net, now] of differs('labels')) out.push({ key: `label ${net}`, at: { kind: 'net', id: net }, what: 'Name of a line', was: first.labels?.[net] ?? printed.label(net), now, undo: (p) => without(p, 'labels', net, first.labels?.[net]) })
  for (const [id, range] of Object.entries(plan.healthy ?? {})) {
    const s = spots.find((q) => q.id === id)
    out.push({ key: `healthy ${id}`, at: s?.part ? { kind: 'part', id: s.part } : { kind: 'net', id: s?.net ?? '' }, what: `Healthy, ${s?.label ?? id}`, was: 'worked out', now: sayRange(range, s?.unit ?? ''), undo: (p) => without(p, 'healthy', id) })
  }
  return out
}

/** What the slip was filled in with. Only what changed is sent. */
export interface Filled { value?: string; job?: string; volts?: number; label?: string; healthy: Record<string, [number, number | null]> }

export function withFilled(plan: BoardPlan, board: BoardView, at: Focus, f: Filled): BoardPlan {
  const next = { ...plan }
  if (at.kind === 'part') {
    const part = board.parts.find((p) => p.ref === at.id)
    if (f.value !== undefined && f.value !== part?.value) next.values = { ...plan.values, [at.id]: f.value }
    if (f.job !== undefined && f.job !== part?.job) next.jobs = { ...plan.jobs, [at.id]: f.job }
    if (f.volts !== undefined) {
      if (plan.part === at.id) next.volts = f.volts
      next.regulators = plan.regulators.map((r) => (r.ref === at.id ? { ...r, volts: f.volts! } : r))
    }
  } else if (f.label !== undefined && f.label !== board.nets.find((n) => n.name === at.id)?.label) next.labels = { ...plan.labels, [at.id]: f.label }
  if (Object.keys(f.healthy).length) next.healthy = { ...plan.healthy, ...f.healthy }
  return next
}

/** The readings and versions of one board, carried over to its corrected copy. */
export function moved(old: WorkThread, to: Pick<BoardView, 'id' | 'name'>, label: string, id: string, at: string): WorkThread {
  const work = workOf(old)
  const step: Omit<Step, 'parent'> = { id, caseId: '', kind: 'note', label, top: '', p: 0, clues: work.readings.length, at, mark: `${old.steps.find((s) => s.id === old.current)?.mark ?? ''} ${id}`, state: work }
  // The bench's own notes were made from the old values, so it writes new ones.
  return { ...add({ ...old, key: keyOfWork(to.id), board: to.id, number: to.name }, step), tips: undefined }
}
