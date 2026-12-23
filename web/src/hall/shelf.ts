import type { OwnBoard, PartKind, ShelfBoard } from '../api/types'

/** A board as it lies in the drawer: one from the library, or one the person kept. */
export type Lot = ShelfBoard & { mine?: boolean }
export type By = 'kind' | 'maker'
export interface Section { name: string; lots: Lot[] }

export const YOURS = 'Yours'
const ONE_EACH = 'One board each'

const plain = (text: string) => text.toLowerCase().normalize('NFKD').replace(/[^a-z0-9.]+/g, ' ').trim()

/** How well a board answers what was typed. Every word has to be somewhere on it; 0 means it does not fit. */
export function fit(lot: Lot, typed: string): number {
  const words = plain(typed).split(' ').filter(Boolean)
  if (!words.length) return 1
  const name = plain(lot.name)
  const all = plain(`${lot.name} ${lot.maker} ${lot.chip} ${lot.kind} ${lot.mine ? 'yours own' : ''}`)
  const tight = all.replaceAll(' ', '') // "usbc" finds "USB-C"
  if (!words.every((w) => all.includes(w) || tight.includes(w))) return 0
  const [whole, chip] = [words.join(' '), plain(lot.chip)]
  return name === whole ? 6 : name.startsWith(whole) ? 5 : chip && chip.startsWith(whole) ? 4 : name.includes(whole) ? 3 : 2
}

export function search(lots: Lot[], typed: string): Lot[] {
  if (!plain(typed)) return lots
  return lots.map((lot) => ({ lot, at: fit(lot, typed) })).filter((f) => f.at > 0).sort((a, b) => b.at - a.at).map((f) => f.lot)
}

/** The drawer's divisions: the person's own first, then by kind or by maker. Makers with a single board share one. */
export function divide(lots: Lot[], by: By): Section[] {
  const groups = new Map<string, Lot[]>()
  for (const lot of lots) {
    const name = lot.mine ? YOURS : by === 'kind' ? many(lot.kind || 'Other board') : lot.maker || 'Maker unknown'
    groups.set(name, [...(groups.get(name) ?? []), lot])
  }
  const mine = groups.get(YOURS)
  groups.delete(YOURS)
  let rest = [...groups].map(([name, list]) => ({ name, lots: list }))
  if (by === 'maker') {
    const single = rest.filter((g) => g.lots.length === 1)
    if (single.length > 1) rest = [...rest.filter((g) => g.lots.length > 1), { name: ONE_EACH, lots: single.flatMap((g) => g.lots) }]
  }
  const last = (g: Section) => Number(g.name === ONE_EACH || /^other/i.test(g.name))
  rest.sort((a, b) => last(a) - last(b) || b.lots.length - a.lots.length || a.name.localeCompare(b.name))
  return mine ? [{ name: YOURS, lots: mine }, ...rest] : rest
}

const many = (kind: string) => (/(board|supply|controller|driver|module|sensor|charger|keyboard|programmer|adapter|light|radio|amplifier|converter)$/i.test(kind) ? (/y$/i.test(kind) ? `${kind.slice(0, -1)}ies` : `${kind}s`) : kind)

/** Most boards lie at one scale. A very large one is drawn at half of it, and says so. */
export const half = (lot: Pick<Lot, 'width' | 'height'>) => lot.width > 104 || lot.height > 72

/** The board to move to from box `at`, or -1 to stay. Up and down keep to the same column. */
export function step(boxes: { x: number; y: number; w: number; h: number }[], at: number, key: string): number {
  if (key === 'ArrowRight') return at + 1 < boxes.length ? at + 1 : -1
  if (key === 'ArrowLeft') return at - 1
  if (key === 'Home') return 0
  if (key === 'End') return boxes.length - 1
  const here = boxes[at]
  if (!here || (key !== 'ArrowDown' && key !== 'ArrowUp')) return -1
  const foot = (b: typeof here) => b.y + b.h // boards in one row stand on the same line
  const way = key === 'ArrowDown' ? 1 : -1
  const ahead = boxes.map((b, i) => ({ i, gap: (foot(b) - foot(here)) * way, off: Math.abs(b.x + b.w / 2 - here.x - here.w / 2) })).filter((b) => b.gap > 8)
  if (!ahead.length) return -1
  const row = Math.min(...ahead.map((b) => b.gap))
  return ahead.filter((b) => b.gap < row + 8).sort((a, b) => a.off - b.off)[0].i
}

/** A board from this browser, told in the same words as one from the library. */
export function ownLot({ card, view, pack }: OwnBoard): Lot {
  const { plan } = pack
  return {
    id: card.id, name: card.name, maker: 'You', kind: 'Your board', chip: '', blurb: '', mask: card.mask, parts: card.parts, nets: card.nets,
    width: view.width, height: view.height, volts: plan.volts, rails: [...new Set(plan.regulators.map((r) => r.volts))].sort((a, b) => a - b),
    licence: '', url: '', checked: 'auto', suspects: 0, mine: true,
    art: { outline: view.outline, parts: view.parts.filter((p) => p.side !== 'back').map((p) => [...p.bbox, p.kind] as Lot['art']['parts'][number]) },
  }
}

export type Paint = 'metal' | 'chip' | 'tan' | 'dark' | 'light'
const PAINT: Record<PartKind, Paint> = {
  connector: 'metal', switch: 'metal', crystal: 'metal', chip: 'chip', regulator: 'chip', diode: 'chip', capacitor: 'tan',
  resistor: 'dark', ferrite: 'dark', fuse: 'light', led: 'light', other: 'dark',
}

/** One path for each colour, so a hundred boards stay cheap to draw. */
export function partPaths(parts: Lot['art']['parts']): [Paint, string][] {
  const paths = new Map<Paint, string>()
  const r = (v: number) => Math.round(v * 10) / 10
  // Large parts first, so that small ones on top of an outline stay visible.
  for (const [x0, y0, x1, y1, kind] of [...parts].sort((a, b) => (b[2] - b[0]) * (b[3] - b[1]) - (a[2] - a[0]) * (a[3] - a[1])))
    paths.set(PAINT[kind], `${paths.get(PAINT[kind]) ?? ''}M${r(x0)} ${r(y0)}H${r(x1)}V${r(y1)}H${r(x0)}z`)
  return (['metal', 'chip', 'tan', 'dark', 'light'] as const).flatMap((p) => (paths.has(p) ? [[p, paths.get(p)!] as [Paint, string]] : []))
}
