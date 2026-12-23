import type { BoardView, Breakable, Broken, Pad } from '../api/types'
import type { Rect } from '../board/camera'
import { bodyBox } from '../board/geometry'

export type Tone = 'steady' | 'low' | 'gone' | 'high'
export type NetVolts = Broken['nets'][number]

/** How a line reacted: about the same, sagging, lost, or pushed above what it should be. */
export function toneOf(before: number, after: number): Tone {
  const room = Math.max(0.05 * Math.abs(before), 0.08)
  if (after > before + room) return 'high'
  if (after >= before - room) return 'steady'
  return after < before * 0.5 ? 'gone' : 'low'
}

export const TONE_WORD: Record<Tone, string> = { steady: 'steady', low: 'sagging', gone: 'lost', high: 'too high' }

/** Lines worth a flag: the live power lines always, then the signals that moved most and have a proper name. */
export function flagged(board: BoardView, nets: NetVolts[], most: number): NetVolts[] {
  const power = (q: NetVolts) => board.nets.find((x) => x.name === q.net)?.role === 'power'
  const moved = (q: NetVolts) => Math.abs(q.after - q.before)
  const live = nets.filter((q) => Math.max(q.before, q.after) > 0.3)
  const named = live.filter((q) => !power(q) && moved(q) > 0.3 && !/^Net-|[~{}]/.test(q.label))
  const rank = (a: NetVolts, b: NetVolts) => moved(b) - moved(a)
  return [...live.filter(power).sort(rank), ...named.sort(rank)].slice(0, most)
}

export interface Flag extends NetVolts { x: number; y: number; left: boolean; below: boolean }
export const FLAG = { w: 134, h: 44, pole: 20 }

/** Gives each flag a pad of its own line where it hides as little as possible. `k` is pixels per millimetre with the board centred in `area`. */
export function placeFlags(board: BoardView, nets: NetVolts[], area: Rect, k: number, keepClear: string | null): Flag[] {
  const taken: Rect[] = []
  const room = { x: -area.w / 2 / k + board.width / 2, y: -area.h / 2 / k + board.height / 2, w: area.w / k, h: area.h / k }
  const [w, h, pole] = [FLAG.w / k, FLAG.h / k, FLAG.pole / k]
  const bodies = board.parts.map((p) => ({ box: grown(bodyBox(p, board)), cost: p.ref === keepClear ? 60 : p.kind === 'led' ? 12 : 1 }))
  return nets.flatMap((q) => {
    const pads = board.parts.flatMap((p) => p.pads.filter((pad) => pad.net === q.net))
    let best: { flag: Flag; box: Rect } | null = null
    let least = Infinity
    for (const pad of pads as Pad[])
      for (const left of [false, true])
        for (const below of [false, true]) {
          const box = { x: left ? pad.x - w : pad.x, y: below ? pad.y + pole : pad.y - pole - h, w, h }
          const out = Math.max(0, room.x - box.x) + Math.max(0, box.x + w - room.x - room.w) + Math.max(0, room.y - box.y) + Math.max(0, box.y + h - room.y - room.h)
          const cost = out * 400 + taken.reduce((sum, t) => sum + overlap(t, box) * 90, 0)
            + bodies.reduce((sum, b) => sum + overlap(b.box, box) * b.cost, 0) + (below ? 0.6 : 0)
          if (cost < least) {
            least = cost
            best = { flag: { ...q, x: pad.x, y: pad.y, left, below }, box }
          }
        }
    if (!best) return []
    taken.push((best as { box: Rect }).box)
    return [(best as { flag: Flag }).flag]
  })
}

/** Room for the name printed beside a part. */
const grown = (b: Rect) => ({ x: b.x - 0.7, y: b.y - 1.3, w: b.w + 1.4, h: b.h + 2 })

const overlap = (a: Rect, b: Rect) =>
  Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) * Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y))

/** Lights that burn while the board is healthy: enough volts across their two ends. */
export function litWhenHealthy(board: BoardView, nets: NetVolts[]): Set<string> {
  const volts = new Map(nets.map((q) => [q.net, q.before]))
  return new Set(board.parts.filter((p) => {
    if (p.kind !== 'led' || p.pads.length < 2) return false
    const [a, b] = p.pads.map((q) => volts.get(q.net ?? '') ?? 0)
    return Math.abs(a - b) > 1.2
  }).map((p) => p.ref))
}

/** The fault label without the part's name in front: "Shorted inside". */
export function faultWords(label: string, ref: string): string {
  const rest = label.startsWith(`${ref} `) ? label.slice(ref.length + 1) : label
  const plain = rest.replace(/^(is|has) /, '')
  return plain.charAt(0).toUpperCase() + plain.slice(1)
}

/** Angle of the current needle, on a dial that gives small currents more room. */
export const needle = (amps: number) => -48 + 96 * Math.sqrt(Math.min(1.6, Math.max(0, amps)) / 1.6)

export const sayAmps = (a: number) => (a >= 1 ? `${a.toFixed(1)} A` : a > 0 && a < 0.001 ? 'under 1 mA' : `${Math.round(a * 1000)} mA`)

export const sayVolts = (v: number) => `${(Math.abs(v) < 0.005 ? 0 : v).toFixed(2)} V`

/** A fault to try, never the same one twice in a row. */
export function surprise(list: Breakable[], last: string | null, random = Math.random()): { part: string; mode: string } | null {
  const all = list.flatMap((b) => b.modes.map((m) => ({ part: b.part, mode: m.mode })))
  const fresh = all.length > 1 ? all.filter((f) => `${f.part}/${f.mode}` !== last) : all
  return fresh[Math.min(fresh.length - 1, Math.floor(random * fresh.length))] ?? null
}

/** Links can hold a thousand characters, so only the two ends are shown. */
export function shortLink(link: string, most = 44): string {
  const bare = link.replace(/^https?:\/\//, '')
  return bare.length <= most ? bare : `${bare.slice(0, most - 12)}…${bare.slice(-8)}`
}
