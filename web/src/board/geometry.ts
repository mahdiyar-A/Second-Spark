import type { BoardView, Pad, Part } from '../api/types'

export interface Box { x: number; y: number; w: number; h: number }
export type Point = [number, number]
export type Edge = 'top' | 'right' | 'bottom' | 'left'

/** Half extents of a turned pad along the board axes. */
export function padHalf(p: Pad): Point {
  const t = (p.angle * Math.PI) / 180
  const c = Math.abs(Math.cos(t))
  const s = Math.abs(Math.sin(t))
  return [(p.w * c + p.h * s) / 2, (p.w * s + p.h * c) / 2]
}

export const n = (v: number) => Math.round(v * 1000) / 1000

/** Joins loose outline pieces end to end into closed loops. */
export function joinOutline(pieces: Point[][]): string {
  const near = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1]) < 0.02
  const left = pieces.map((p) => [...p])
  const loops: Point[][] = []
  while (left.length) {
    const loop = left.shift()!
    for (let grown = true; grown && !near(loop[0], loop[loop.length - 1]); ) {
      grown = false
      const end = loop[loop.length - 1]
      const i = left.findIndex((p) => near(p[0], end) || near(p[p.length - 1], end))
      if (i >= 0) {
        const [piece] = left.splice(i, 1)
        if (!near(piece[0], end)) piece.reverse()
        loop.push(...piece.slice(1))
        grown = true
      }
    }
    loops.push(loop)
  }
  return loops.map((l) => `M${l.map(([x, y]) => `${n(x)} ${n(y)}`).join('L')}Z`).join('')
}

export function centre(part: Part): Point {
  const [x1, y1, x2, y2] = part.bbox
  return [(x1 + x2) / 2, (y1 + y2) / 2]
}

/** The board edge a connector opens towards. */
export function nearestEdge(part: Part, board: Pick<BoardView, 'width' | 'height'>): Edge {
  const [x1, y1, x2, y2] = part.bbox
  const gaps: [Edge, number][] = [['top', y1], ['right', board.width - x2], ['bottom', board.height - y2], ['left', x1]]
  return gaps.reduce((a, b) => (b[1] < a[1] ? b : a))[0]
}

export type Look = 'passive' | 'chip' | 'header' | 'usb' | 'tact' | 'slide' | 'crystal' | 'box'

export function lookOf(part: Part): Look {
  switch (part.kind) {
    case 'resistor': case 'capacitor': case 'led': case 'ferrite': case 'diode': case 'fuse':
      return part.pads.length === 2 ? 'passive' : 'box'
    case 'chip': case 'regulator':
      return part.pads.length > 2 ? 'chip' : 'box'
    case 'crystal':
      return 'crystal'
    case 'switch':
      return part.pads.length <= 4 ? 'tact' : 'slide'
    case 'connector':
      return /usb/i.test(part.value + part.ref) ? 'usb' : 'header'
    default:
      return 'box'
  }
}

export interface Lead { x1: number; y1: number; x2: number; y2: number; w: number }

/** Which way each pad's lead runs: outwards along its long side, by majority for small packages with a tab. */
export function chipFrame(part: Part): { body: Box; leads: Lead[] } {
  const [cx, cy] = centre(part)
  // The cooling pad under the middle of a chip, often cut into squares, has no lead of its own.
  const under = (p: Pad) => Math.abs(p.x - cx) < (part.bbox[2] - part.bbox[0]) * 0.28 && Math.abs(p.y - cy) < (part.bbox[3] - part.bbox[1]) * 0.28
  const legs = part.pads.length > 6 ? part.pads.filter((p) => !under(p)) : part.pads
  const across = legs.filter((p) => padHalf(p)[0] >= padHalf(p)[1]).length
  const quad = legs.length > 16 && across > 0 && across < legs.length
  const sideOf = (p: Pad): Edge => {
    const [hx, hy] = padHalf(p)
    const horizontal = quad ? hx >= hy : across * 2 >= legs.length
    return horizontal ? (p.x < cx ? 'left' : 'right') : p.y < cy ? 'top' : 'bottom'
  }
  let [x1, y1, x2, y2] = part.bbox
  const [bx1, by1, bx2, by2] = part.bbox
  const inner = { left: bx1, right: bx2, top: by1, bottom: by2 }
  let horizontal = false
  let vertical = false
  for (const p of legs) {
    const [hx, hy] = padHalf(p)
    const side = sideOf(p)
    if (side === 'left') { inner.left = Math.max(inner.left, p.x + hx * 0.2); horizontal = true }
    if (side === 'right') { inner.right = Math.min(inner.right, p.x - hx * 0.2); horizontal = true }
    if (side === 'top') { inner.top = Math.max(inner.top, p.y + hy * 0.2); vertical = true }
    if (side === 'bottom') { inner.bottom = Math.min(inner.bottom, p.y - hy * 0.2); vertical = true }
  }
  if (horizontal) { x1 = inner.left; x2 = inner.right }
  if (vertical) { y1 = inner.top; y2 = inner.bottom }
  const body = { x: x1, y: y1, w: x2 - x1, h: y2 - y1 }
  const leads = legs.map((p) => {
    const [hx, hy] = padHalf(p)
    switch (sideOf(p)) {
      case 'left': return { x1: body.x, y1: p.y, x2: p.x - hx * 0.45, y2: p.y, w: hy * 1.5 }
      case 'right': return { x1: body.x + body.w, y1: p.y, x2: p.x + hx * 0.45, y2: p.y, w: hy * 1.5 }
      case 'top': return { x1: p.x, y1: body.y, x2: p.x, y2: p.y - hy * 0.45, w: hx * 1.5 }
      default: return { x1: p.x, y1: body.y + body.h, x2: p.x, y2: p.y + hy * 0.45, w: hx * 1.5 }
    }
  })
  return { body, leads }
}

/** Two-pad parts, drawn lying along x from pad 1 to pad 2. */
export function passiveFrame(part: Part) {
  const [a, b] = part.pads
  const angle = (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI
  const alongX = Math.abs(b.x - a.x) >= Math.abs(b.y - a.y)
  const [hx, hy] = padHalf(a)
  const along = (alongX ? hx : hy) * 2
  const cross = (alongX ? hy : hx) * 2
  const length = Math.hypot(b.x - a.x, b.y - a.y) + along * 0.25
  return { cx: (a.x + b.x) / 2, cy: (a.y + b.y) / 2, angle, length, width: Math.min(cross * 0.86, length * 0.62) }
}

/** The solid body as a box, used for shadows, hit areas and label placement. */
export function bodyBox(part: Part, board: Pick<BoardView, 'width' | 'height'>): Box {
  const [x1, y1, x2, y2] = part.bbox
  switch (lookOf(part)) {
    case 'passive': {
      const f = passiveFrame(part)
      const flat = Math.abs(Math.sin((f.angle * Math.PI) / 180)) < 0.7
      const [w, h] = flat ? [f.length, f.width] : [f.width, f.length]
      return { x: f.cx - w / 2, y: f.cy - h / 2, w, h }
    }
    case 'chip':
      return chipFrame(part).body
    case 'header': {
      const m = 0.42
      return { x: x1 - m, y: y1 - m, w: x2 - x1 + 2 * m, h: y2 - y1 + 2 * m }
    }
    case 'usb': {
      const lip = 0.7
      switch (nearestEdge(part, board)) {
        case 'top': return { x: x1 + 0.35, y: -lip, w: x2 - x1 - 0.7, h: y2 - 0.9 + lip }
        case 'bottom': return { x: x1 + 0.35, y: y1 + 0.9, w: x2 - x1 - 0.7, h: board.height + lip - y1 - 0.9 }
        case 'left': return { x: -lip, y: y1 + 0.35, w: x2 - 0.9 + lip, h: y2 - y1 - 0.7 }
        default: return { x: x1 + 0.9, y: y1 + 0.35, w: board.width + lip - x1 - 0.9, h: y2 - y1 - 0.7 }
      }
    }
    case 'tact': {
      const tall = y2 - y1 > x2 - x1
      const [cx, cy] = centre(part)
      const long = (tall ? y2 - y1 : x2 - x1) * 0.68
      const short = Math.max(tall ? x2 - x1 : y2 - y1, long * 0.56)
      const [w, h] = tall ? [short, long] : [long, short]
      return { x: cx - w / 2, y: cy - h / 2, w, h }
    }
    case 'slide': {
      const tall = y2 - y1 > x2 - x1
      return tall
        ? { x: x1 + (x2 - x1) * 0.2, y: y1 + 0.75, w: (x2 - x1) * 0.62, h: y2 - y1 - 1.5 }
        : { x: x1 + 0.75, y: y1 + (y2 - y1) * 0.2, w: x2 - x1 - 1.5, h: (y2 - y1) * 0.62 }
    }
    default: {
      const inset = Math.min(x2 - x1, y2 - y1) * 0.12
      return { x: x1 + inset, y: y1 + inset, w: x2 - x1 - 2 * inset, h: y2 - y1 - 2 * inset }
    }
  }
}

/** What is printed on the part: a three-digit code on resistors, as on the real thing. */
export function marking(kind: Part['kind'], value: string): string {
  if (kind !== 'resistor') return value
  const m = /^(\d+)([.kKMRΩ]?)(\d*)\s*([kKMRΩ]?)/.exec(value.trim())
  if (!m) return value
  const unit = m[2] === '.' || m[2] === '' ? m[4] : m[2]
  const ohms = Number(`${m[1]}.${m[3] || 0}`) * (/[kK]/.test(unit) ? 1e3 : unit === 'M' ? 1e6 : 1)
  if (ohms === 0) return '0'
  if (ohms < 10) return `${Math.floor(ohms)}R${Math.round((ohms % 1) * 10)}`
  const zeros = Math.floor(Math.log10(ohms)) - 1
  return `${Math.round(ohms / 10 ** zeros)}${zeros}`
}

/** Finds a clear place beside each part for its printed reference. */
export function placeLabels(board: BoardView): Map<string, { x: number; y: number; size: number }> {
  const taken: Box[] = board.parts.flatMap((p) => {
    const b = bodyBox(p, board)
    const [x1, y1, x2, y2] = p.bbox
    const m = lookOf(p) === 'passive' ? 0.24 : 0.3 // room for the printed outline
    return [
      { x: b.x - m, y: b.y - m, w: b.w + 2 * m, h: b.h + 2 * m },
      { x: x1 - m / 2, y: y1 - m, w: x2 - x1 + m, h: y2 - y1 + 2 * m },
    ]
  })
  const hits = (a: Box) => taken.some((b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h)
  const out = new Map<string, { x: number; y: number; size: number }>()
  const order = [...board.parts].sort((a, b) => b.pads.length - a.pads.length)
  for (const part of order) {
    const body = bodyBox(part, board)
    const [x1, y1, x2, y2] = [
      Math.min(part.bbox[0], body.x), Math.min(part.bbox[1], body.y),
      Math.max(part.bbox[2], body.x + body.w), Math.max(part.bbox[3], body.y + body.h),
    ]
    const cx = (x1 + x2) / 2
    const cy = (y1 + y2) / 2
    search: for (const size of [1.1, 0.85, 0.65]) {
      const w = part.ref.length * size * 0.82
      const g = 0.52
      for (const along of [0, -0.5, 0.5]) {
        const dx = along * (x2 - x1 - w)
        const dy = along * (y2 - y1 - size)
        const spots: Point[] = [
          [cx + dx, y1 - g - size / 2], [cx + dx, y2 + g + size / 2], [x2 + g + w / 2, cy + dy], [x1 - g - w / 2, cy + dy],
        ]
        for (const [x, y] of spots) {
          const box = { x: x - w / 2, y: y - size / 2, w, h: size }
          const inside = box.x > 0.4 && box.y > 0.4 && box.x + w < board.width - 0.4 && box.y + size < board.height - 0.4
          if (inside && !hits(box)) {
            taken.push(box)
            out.set(part.ref, { x, y, size })
            break search
          }
        }
      }
    }
  }
  return out
}

export interface PadRef { part: string; pad: string }

export function findPad(board: BoardView, ref: PadRef): Pad | undefined {
  return board.parts.find((p) => p.ref === ref.part)?.pads.find((q) => q.number === ref.pad)
}

export function nearestPad(board: BoardView, x: number, y: number, within: number): (PadRef & { net: string | null }) | null {
  let best: (PadRef & { net: string | null }) | null = null
  let reach = within
  for (const part of board.parts)
    for (const pad of part.pads) {
      const [hx, hy] = padHalf(pad)
      const d = Math.hypot(Math.max(0, Math.abs(x - pad.x) - hx), Math.max(0, Math.abs(y - pad.y) - hy))
      if (d < reach) {
        reach = d
        best = { part: part.ref, pad: pad.number, net: pad.net }
      }
    }
  return best
}

/** Next part in a direction from the given one, for arrow keys. */
export function neighbour(board: BoardView, from: string | null, dir: Edge): string {
  const here = board.parts.find((p) => p.ref === from)
  if (!here) return board.parts[0].ref
  const [x, y] = centre(here)
  const [ux, uy] = { top: [0, -1], right: [1, 0], bottom: [0, 1], left: [-1, 0] }[dir]
  let best = here.ref
  let cost = Infinity
  for (const part of board.parts) {
    const [px, py] = centre(part)
    const along = (px - x) * ux + (py - y) * uy
    const off = Math.abs((px - x) * uy) + Math.abs((py - y) * ux)
    if (part.ref !== here.ref && along > 0.05 && along + off * 2 < cost) {
      cost = along + off * 2
      best = part.ref
    }
  }
  return best
}
