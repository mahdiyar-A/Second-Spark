import type { MendAfter, MendPlan, MendStep, Taken, ToolId } from '../api/types'

export const TOOLS: { id: ToolId; name: string }[] = [
  { id: 'iron', name: 'Iron' }, { id: 'hot_air', name: 'Hot air' }, { id: 'tweezers', name: 'Tweezers' },
  { id: 'braid', name: 'Braid' }, { id: 'multimeter', name: 'Meter' }, { id: 'bench_supply', name: 'Bench supply' },
]
const known = (q: unknown): q is ToolId => TOOLS.some((t) => t.id === q)

/** A repair under way: the readings from before it, the steps ticked, and the readings taken after it. */
export interface Job { before: Taken[]; done: string[]; again: Taken[] }

const KEY = 'second-spark.mend.'
const get = (key: string): unknown => { try { return JSON.parse(localStorage.getItem(KEY + key) ?? 'null') } catch { return null } }
const put = (key: string, value: unknown) => { try { if (value === null) localStorage.removeItem(KEY + key); else localStorage.setItem(KEY + key, JSON.stringify(value)) } catch { /* the guide works without it */ } }

export function loadJob(board: string, part: string, readings: Taken[]): Job {
  const old = get(`${board}.${part}`) as Partial<Job> | null
  return old && Array.isArray(old.before) && Array.isArray(old.done) && Array.isArray(old.again) && (old.done.length || old.again.length)
    ? { before: old.before, done: old.done, again: old.again } : { before: readings, done: [], again: [] }
}
export const saveJob = (board: string, part: string, job: Job) => put(`${board}.${part}`, job.done.length || job.again.length ? job : null)
export const dropJob = (board: string, part: string) => put(`${board}.${part}`, null)

/** Null means nobody has said what they have, and then the plan takes the usual tools for granted. */
export const storedTools = (): ToolId[] | null => { const q = get('tools'); return Array.isArray(q) ? q.filter(known) : null }
export const keepTools = (tools: ToolId[] | null) => put('tools', tools)
export const toggleTool = (old: ToolId[] | null, id: ToolId): ToolId[] => (old?.includes(id) ? old.filter((q) => q !== id) : [...(old ?? []), id])
export const toolsToSend = (tools: ToolId[] | null): (ToolId | 'none')[] | undefined => (tools === null ? undefined : tools.length ? tools : ['none'])

/** The step in hand: the first that is not ticked. */
export const stepNow = (plan: Pick<MendPlan, 'steps'>, done: string[]): MendStep | null => plan.steps.find((s) => !done.includes(s.id)) ?? null

const range = /^(?:(less|more) than )?([\d.]+)(?: ?([kM]?)(?:Ω|V))?(?: to ([\d.]+) ?([kM]?)(?:Ω|V))?/
const size = (n: string, k?: string) => Number(n) * (k === 'M' ? 1e6 : k === 'k' ? 1e3 : 1)
/** Whether a new reading sits in the healthy range as it is written on the card. Null when that cannot be told. */
export function healthyNow(row: Pick<MendAfter, 'healthy'>, value: number | null): boolean | null {
  const m = range.exec(row.healthy)
  if (!m) return null
  if (value === null) return /\bOL\b/.test(row.healthy)
  const a = size(m[2], m[3] || (m[4] ? m[5] : ''))
  if (m[1]) return m[1] === 'less' ? value <= a : value >= a
  return m[4] ? value >= a * 0.995 && value <= size(m[4], m[5]) * 1.005 : null
}

export interface Mended { part: string; title: string; done: string[]; rows: { label: string; healthy: string; before: string; after: string }[]; works: boolean; at: string }
