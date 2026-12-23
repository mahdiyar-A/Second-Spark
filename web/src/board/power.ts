import type { BoardView, Part, Track } from '../api/types'
import { padHalf } from './geometry'

export interface Flow { d: string; length: number; at: number; w: number }
export interface Wake { ref: string; at: number }
export interface PowerPlan { flows: Flow[]; wakes: Wake[]; length: number }

type Node = { x: number; y: number }

/** The part the supply plugs into: a USB socket if there is one. */
export function supplyPart(board: BoardView): Part | undefined {
  const powered = board.parts.filter((p) => p.kind === 'connector' && p.pads.some((q) => role(board, q.net) === 'power'))
  return powered.find((p) => /usb/i.test(p.value + p.ref)) ?? powered[0]
}

const role = (board: BoardView, net: string | null) => board.nets.find((q) => q.name === net)?.role

/**
 * Walks current outwards from the supply along the board's own copper. `at` is the distance in millimetres
 * travelled before each piece of track or part is reached.
 */
export function planPower(board: BoardView): PowerPlan {
  const source = supplyPart(board)
  if (!source) return { flows: [], wakes: [], length: 0 }
  const reached = new Map<string, number>() // part -> distance
  const netAt = new Map<string, number>()
  const flows: Flow[] = []
  reached.set(source.ref, 0)
  const queue: { net: string; from: Part; at: number }[] = []
  const enter = (part: Part, at: number) => {
    for (const pad of part.pads)
      if (pad.net && role(board, pad.net) !== 'ground' && !netAt.has(pad.net)) {
        // The supply socket only drives its power pins; its data lines wait for the parts behind them.
        if (part === source && role(board, pad.net) !== 'power') continue
        netAt.set(pad.net, at)
        queue.push({ net: pad.net, from: part, at })
      }
  }
  enter(source, 0)
  while (queue.length) {
    queue.sort((a, b) => a.at - b.at)
    const { net, from, at } = queue.shift()!
    const tracks = board.tracks.filter((t) => t.net === net)
    const starts = from.pads.filter((p) => p.net === net)
    const dist = walk(tracks, board, net, starts)
    tracks.forEach((t, i) => {
      const [a, b] = dist.ends[i]
      const length = Math.hypot(t.x2 - t.x1, t.y2 - t.y1)
      const forward = a <= b
      flows.push({
        d: forward ? `M${t.x1} ${t.y1}L${t.x2} ${t.y2}` : `M${t.x2} ${t.y2}L${t.x1} ${t.y1}`,
        length, at: at + Math.min(a, b), w: t.w,
      })
    })
    for (const part of board.parts) {
      const d = dist.parts.get(part.ref)
      if (d === undefined || reached.has(part.ref)) continue
      reached.set(part.ref, at + d)
      enter(part, at + d + 1.5)
    }
  }
  const wakes = [...reached].map(([ref, at]) => ({ ref, at })).sort((a, b) => a.at - b.at)
  const length = Math.max(1, ...flows.map((f) => f.at + f.length), ...wakes.map((w) => w.at))
  return { flows: flows.sort((a, b) => a.at - b.at), wakes, length }
}

function walk(tracks: Track[], board: BoardView, net: string, starts: Node[]) {
  const nodes: Node[] = []
  const links: [number, number][][] = []
  const add = (x: number, y: number) => {
    const found = nodes.findIndex((q) => Math.hypot(q.x - x, q.y - y) < 0.05)
    if (found >= 0) return found
    nodes.push({ x, y })
    links.push([])
    return nodes.length - 1
  }
  const link = (a: number, b: number) => {
    if (a === b) return
    const d = Math.hypot(nodes[a].x - nodes[b].x, nodes[a].y - nodes[b].y)
    links[a].push([b, d])
    links[b].push([a, d])
  }
  const ends = tracks.map((t) => [add(t.x1, t.y1), add(t.x2, t.y2)] as const)
  tracks.forEach((t, i) => {
    link(...ends[i])
    // Tracks often join in the middle of another one.
    const len = Math.hypot(t.x2 - t.x1, t.y2 - t.y1) || 1
    nodes.forEach((q, j) => {
      const along = ((q.x - t.x1) * (t.x2 - t.x1) + (q.y - t.y1) * (t.y2 - t.y1)) / len
      const off = Math.abs((q.x - t.x1) * (t.y2 - t.y1) - (q.y - t.y1) * (t.x2 - t.x1)) / len
      if (along > 0 && along < len && off < t.w / 2) { link(j, ends[i][0]); link(j, ends[i][1]) }
    })
  })
  const landing: { ref: string; node: number }[] = []
  for (const part of board.parts)
    for (const pad of part.pads) {
      if (pad.net !== net) continue
      const [hx, hy] = padHalf(pad)
      const at = add(pad.x, pad.y)
      nodes.forEach((q, j) => { if (Math.abs(q.x - pad.x) <= hx + 0.05 && Math.abs(q.y - pad.y) <= hy + 0.05) link(at, j) })
      landing.push({ ref: part.ref, node: at })
    }
  const dist = nodes.map(() => Infinity)
  for (const s of starts) dist[add(s.x, s.y)] = 0
  const open = new Set(nodes.keys())
  while (open.size) {
    let at = -1
    for (const i of open) if (at < 0 || dist[i] < dist[at]) at = i
    open.delete(at)
    if (dist[at] === Infinity) break
    for (const [to, d] of links[at]) dist[to] = Math.min(dist[to], dist[at] + d)
  }
  // Copper pours are not in the drawing, so pieces they join are timed by straight distance instead.
  const straight = (q: Node) => Math.min(...starts.map((s) => Math.hypot(s.x - q.x, s.y - q.y)))
  const time = nodes.map((q, i) => (dist[i] === Infinity ? straight(q) : dist[i]))
  const parts = new Map<string, number>()
  for (const { ref, node } of landing) parts.set(ref, Math.min(parts.get(ref) ?? Infinity, time[node]))
  return { ends: ends.map(([a, b]) => [time[a], time[b]] as const), parts }
}
