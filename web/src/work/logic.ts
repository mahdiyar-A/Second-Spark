import type { Answer, BoardView, Checked, Cite, Part, PartKind, Spot, Taken, TestPoint } from '../api/types'
import type { Lit } from '../board/lit'
import { supplyPart } from '../board/power'
import { readSpot } from '../workshop/spots'

export type Side = 'front' | 'back'

/* Two faces of one board */

/** One side of the board as you would hold it. From the back everything is mirrored. Parts that sit on the far side stay only if their pins come through. */
export function face(board: BoardView, side: Side): { view: BoardView; bare: ReadonlySet<string> } {
  const far = (p: Part) => (p.side === 'back') !== (side === 'back')
  const parts = board.parts.flatMap((p) => {
    if (!far(p)) return [p]
    const pads = p.pads.filter((q) => q.side === 'both')
    return pads.length ? [{ ...p, pads }] : []
  })
  const bare = new Set(parts.filter(far).map((p) => p.ref))
  if (side === 'front') return { view: parts.length === board.parts.length && !bare.size ? board : { ...board, parts }, bare }
  const x = (v: number) => board.width - v
  const other = { front: 'back', back: 'front', both: 'both', inner: 'inner' } as const
  return {
    bare,
    view: {
      ...board,
      outline: board.outline.map((line) => line.map(([a, b]) => [x(a), b] as [number, number])),
      vias: board.vias.map(([a, b, d]) => [x(a), b, d]),
      tracks: board.tracks.map((t) => ({ ...t, x1: x(t.x1), x2: x(t.x2), side: other[t.side] })),
      parts: parts.map((p) => ({
        ...p, x: x(p.x), side: other[p.side], bbox: [x(p.bbox[2]), p.bbox[1], x(p.bbox[0]), p.bbox[3]] as Part['bbox'],
        pads: p.pads.map((q) => ({ ...q, x: x(q.x), angle: -q.angle, side: other[q.side] })),
      })),
    },
  }
}

export const hasBack = (board: BoardView) => board.parts.some((p) => p.side === 'back')
export const sideOf = (board: BoardView, ref: string): Side => (board.parts.find((p) => p.ref === ref)?.side === 'back' ? 'back' : 'front')
export const mirror = <T extends { x: number }>(board: BoardView, side: Side, points: T[]): T[] => (side === 'front' ? points : points.map((p) => ({ ...p, x: board.width - p.x })))
export const redOf = (spot: Spot): TestPoint | undefined => spot.points.find((p) => p.lead === 'red') ?? spot.points[0]

/* What to measure, and in which order */

/** Rails to ground with the power off come first: they are safe, and they tell whether it is safe to switch on. */
export function startOrder(spots: Spot[], board: BoardView): Spot[] {
  const role = new Map(board.nets.map((q) => [q.name, q.role]))
  const input = new Set(supplyPart(board)?.pads.map((p) => p.net))
  const rank = (s: Spot) => {
    const rail = s.net && !s.part && role.get(s.net) === 'power' && !s.id.includes('@')
    const first = s.net && input.has(s.net) ? 0 : 1
    if (rail && s.type === 'resistance') return first
    if (rail && s.type === 'voltage') return 2 + first
    if (s.part && !s.powered) return s.weighs ? 4 : 8
    if (s.weighs) return s.powered ? 6 : 5
    return s.powered ? 9 : 8
  }
  return spots.map((s, i) => ({ s, i, r: rank(s) })).sort((a, b) => a.r - b.r || a.i - b.i).map((q) => q.s)
}

const railOhms = (s: Spot, board: BoardView) => s.type === 'resistance' && !s.part && board.nets.some((q) => q.name === s.net && q.role === 'power')

/** A rail that is almost joined to ground must not be powered, so nothing that needs power is asked for. */
export const unsafe = (spots: Spot[], board: BoardView, taken: Taken[]) =>
  spots.find((s) => railOhms(s, board) && taken.some((t) => t.id === s.id && t.value !== null && t.value < 10)) ?? null

/** The one spot to measure now. The fault finder chooses once it has something to go on, but never power before the first look for a short. */
export function nextSpot(order: Spot[], board: BoardView, taken: Taken[], checked: Checked | null): Spot | null {
  const done = new Set(taken.map((t) => t.id))
  const short = unsafe(order, board, taken)
  const left = order.filter((s) => !done.has(s.id) && !(short && s.powered))
  const wanted = left.find((s) => s.id === checked?.next?.id)
  const looked = order.some((s) => railOhms(s, board) && done.has(s.id)) || !order.some((s) => railOhms(s, board))
  return wanted && (looked || !wanted.powered) ? wanted : left[0] ?? null
}

/* Typing and showing a reading */

const KIND = { voltage: 'volts', resistance: 'ohms', continuity: 'ohms', diode: 'diode', visual: 'ohms', heat: 'ohms', lift: 'ohms' } as const

/** Also takes the way values are written on a drawing: 3v3 and 4k7. */
export const readTyped = (text: string, spot: Pick<Spot, 'type'>) =>
  readSpot(text.trim().replace(/^(\d+)([vkmr])(\d+)$/i, (_, a: string, u: string, b: string) => `${a}.${b}${/r/i.test(u) ? '' : u}`), KIND[spot.type])

export function sayValue(value: number | null, unit: string): string {
  if (value === null) return 'OL'
  if (unit === 'V') return `${value.toFixed(2)} V`
  const three = (v: number) => (v >= 100 ? v.toFixed(0) : v >= 10 ? v.toFixed(1) : v.toFixed(2))
  return value >= 999_500 ? `${three(value / 1e6)} MΩ` : value >= 999.5 ? `${three(value / 1e3)} kΩ` : value < 10 ? `${value.toFixed(1)} Ω` : `${three(value)} Ω`
}

/** "about 3.28 V" where a chip can move it. */
export const healthyValue = (s: Spot) => (s.sure || s.value === null ? s.display : `about ${s.display}`)

/* Getting around the board */

export type Focus = { kind: 'part' | 'net'; id: string }

export interface LineRow { net: string; label: string; role: 'power' | 'ground' | 'signal'; pads: string[]; volts: Spot | null; ohms: Spot | null; others: string[] }

/** The lines a part is on, power first, with what else is on each. */
export function linesOf(board: BoardView, spots: Spot[], ref: string): LineRow[] {
  const pads = new Map<string, string[]>()
  for (const q of board.parts.find((p) => p.ref === ref)?.pads ?? []) if (q.net) pads.set(q.net, [...(pads.get(q.net) ?? []), q.number])
  const rank = { power: 0, signal: 1, ground: 2 }
  return [...pads].map(([net, own]) => ({ ...lineOf(board, spots, net), pads: own }))
    .map((row) => ({ ...row, others: row.others.filter((q) => q !== ref) }))
    .sort((a, b) => rank[a.role] - rank[b.role])
}

export function lineOf(board: BoardView, spots: Spot[], net: string): LineRow {
  const found = board.nets.find((q) => q.name === net)
  const at = (type: Spot['type']) => spots.find((s) => s.net === net && !s.part && s.type === type && !s.id.includes('@')) ?? null
  return {
    net, label: found?.label ?? net, role: found?.role ?? 'signal', pads: [], volts: at('voltage'), ohms: at('resistance'),
    others: board.parts.filter((p) => p.pads.some((q) => q.net === net)).map((p) => p.ref),
  }
}

/** Where "Type my reading" goes for a part or a line. */
export function spotFor(board: BoardView, spots: Spot[], at: Focus, taken: Taken[]): Spot | null {
  const own = at.kind === 'part' ? spots.filter((s) => s.part === at.id) : spots.filter((s) => s.net === at.id)
  const near = at.kind === 'part' ? linesOf(board, spots, at.id).filter((q) => q.role !== 'ground').flatMap((q) => [q.volts, q.ohms]).filter((s) => s !== null) : []
  const all = [...own, ...near]
  return all.find((s) => !taken.some((t) => t.id === s.id)) ?? all[0] ?? null
}

/** What lights up for a chosen part or line. */
export function litFor(board: BoardView, at: Focus | null): Lit | null {
  if (!at) return null
  if (at.kind === 'net') return { parts: [], nets: [at.id] }
  const ground = new Set(board.nets.filter((q) => q.role === 'ground').map((q) => q.name))
  return { parts: [at.id], nets: board.parts.find((p) => p.ref === at.id)?.pads.map((q) => q.net).filter((q): q is string => !!q && !ground.has(q)) ?? [] }
}

/* The card box */

export interface Card { focus: Focus; name: string; value: string; about: string; kind: PartKind | null }
const GROUPS: [string, PartKind[]][] = [
  ['Chips and regulators', ['chip', 'regulator']], ['Plugs, buttons and crystals', ['connector', 'switch', 'crystal']],
  ['Diodes, lights and fuses', ['diode', 'led', 'fuse']], ['Capacitors', ['capacitor']], ['Resistors', ['resistor']], ['Coils and the rest', ['ferrite', 'other']],
]
const byName = (a: { name: string }, b: { name: string }) => a.name.localeCompare(b.name, 'en', { numeric: true })

export function cards(board: BoardView): { title: string; cards: Card[] }[] {
  const line = (role: string) => board.nets.filter((q) => q.role === role && q.pads > 0)
    .map((q) => ({ focus: { kind: 'net' as const, id: q.name }, name: q.label, value: '', about: `${q.pads} pads`, kind: null })).sort(byName)
  return [
    { title: 'Power lines', cards: [...line('power'), ...line('ground')] },
    ...GROUPS.map(([title, kinds]) => ({
      title, cards: board.parts.filter((p) => kinds.includes(p.kind)).map((p) => ({ focus: { kind: 'part' as const, id: p.ref }, name: p.ref, value: p.value, about: p.job, kind: p.kind })).sort(byName),
    })),
    { title: 'Signal lines', cards: line('signal') },
  ].filter((g) => g.cards.length)
}

/** Every word has to be found somewhere on the card. A card whose name starts with it comes first. */
export function search(groups: { title: string; cards: Card[] }[], text: string) {
  const words = text.toLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length) return groups
  const hit = (c: Card, title: string) => { const all = `${c.name} ${c.value} ${c.about} ${c.focus.id} ${title}`.toLowerCase(); return words.every((w) => all.includes(w)) }
  const top = (c: Card) => (c.name.toLowerCase() === words[0] ? 0 : c.name.toLowerCase().startsWith(words[0]) ? 1 : 2)
  return groups.map((g) => ({ ...g, cards: g.cards.filter((c) => hit(c, g.title)).sort((a, b) => top(a) - top(b)) })).filter((g) => g.cards.length)
    .sort((a, b) => Math.min(...a.cards.map(top)) - Math.min(...b.cards.map(top)))
}

/* Answers */

export type Piece = string | Cite
/** Cuts an answer at its [1] marks. A mark that points at nothing is dropped. */
export function pieces(text: string, cites: Cite[]): Piece[] {
  const out: Piece[] = []
  let at = 0
  for (const m of text.matchAll(/\s*\[(\d+(?:\s*,\s*\d+)*)\]/g)) {
    out.push(text.slice(at, m.index))
    at = m.index + m[0].length
    for (const k of m[1].split(',')) { const cite = cites.find((c) => c.n === Number(k)); if (cite) out.push(cite) }
  }
  out.push(text.slice(at))
  return out.filter((q) => q !== '')
}

export const litOf = (board: BoardView, cite: Cite): Lit | null => {
  const parts = cite.parts.filter((ref) => board.parts.some((p) => p.ref === ref))
  const nets = cite.nets.filter((name) => board.nets.some((q) => q.name === name))
  return parts.length || nets.length ? { parts, nets } : null
}

export interface Talk { q: string; part: string | null; net: string | null; answer: Answer; at: string }

/** Questions worth asking right now, about this board as it stands. */
export function ideas(board: BoardView, symptoms: string[], checked: Checked | null): string[] {
  const odd = checked?.rows.findLast((r) => r.state !== 'ok')
  const said = board.symptoms.find((q) => symptoms.includes(q.id))
  const main = board.parts.find((p) => p.kind === 'regulator') ?? board.parts.find((p) => p.kind === 'chip') ?? board.parts[0]
  return [
    odd ? `Why would “${odd.label}” read ${odd.display}?` : '',
    said ? `${said.label}. What could cause that here?` : '',
    main ? `What does ${main.ref} do, and how do I tell if it is dead?` : '',
    'How does power get from the plug to every part?',
  ].filter(Boolean).slice(0, 3)
}

export const siteOf = (url: string) => { try { return new URL(url).hostname.replace(/^www\./, '') } catch { return '' } }
/** Only ordinary web addresses become links. */
export const safeUrl = (url: string) => (/^https?:\/\//i.test(url) ? url : undefined)
