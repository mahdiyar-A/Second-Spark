import { memo, useMemo, type ReactNode } from 'react'
import type { BoardView, Mask, Pad, Track } from '../api/types'
import { bodyBox, centre, chipFrame, joinOutline, lookOf, n, padHalf, passiveFrame, placeLabels, straight } from './geometry'
import { PartArt } from './PartArt'
import { strokeText } from './strokes'

export const TRACK: Record<Mask, { front: string; edge: string; back: string }> = {
  green: { front: '#2a8a6c', edge: '#0a4636', back: '#0c4e3c' },
  blue: { front: '#3b77bd', edge: '#123561', back: '#174278' },
  black: { front: '#475157', edge: '#14181a', back: '#1c2124' },
}
const SILK = '#edf0ea'

export function PadShape({ pad, fill, grow = 0, ...rest }: { pad: Pad; fill: string; grow?: number; stroke?: string; strokeWidth?: number; opacity?: number }) {
  const w = pad.w + grow * 2
  const h = pad.h + grow * 2
  const r = pad.shape === 'circle' || pad.shape === 'oval' ? Math.min(w, h) / 2 : pad.shape === 'rect' ? 0 : Math.min(w, h) * 0.25
  return (
    <rect x={n(-w / 2)} y={n(-h / 2)} width={n(w)} height={n(h)} rx={n(r)} fill={fill} {...rest}
      transform={`translate(${n(pad.x)} ${n(pad.y)})${pad.angle ? ` rotate(${-pad.angle})` : ''}`} />
  )
}

/** One path for each width of copper, so a board with thousands of tracks stays quick to draw. */
export function strokes(tracks: Track[]): [number, string][] {
  const by = new Map<number, string>()
  for (const t of tracks) by.set(t.w, `${by.get(t.w) ?? ''}M${n(t.x1)} ${n(t.y1)}L${n(t.x2)} ${n(t.y2)}`)
  return [...by]
}

/** Everything flat: laminate, mask, copper, pads and printing. */
export const BoardBase = memo(function BoardBase({ board }: { board: BoardView }) {
  const outline = useMemo(() => joinOutline(board.outline), [board])
  const silk = useMemo(() => silkscreen(board), [board])
  const paint = TRACK[board.mask]
  const [front, back] = useMemo(() => (['front', 'back'] as const).map((side) => strokes(board.tracks.filter((t) => t.side === side))), [board])
  return (
    <g>
      <path d={outline} transform="translate(0.18 0.42)" fill="#5d5636" fillRule="evenodd" />
      <path d={outline} transform="translate(0.09 0.22)" fill="#a89a63" fillRule="evenodd" />
      <path d={outline} fill={`url(#mask-${board.mask})`} fillRule="evenodd" />
      <path d={outline} fill="none" stroke="#fff" strokeWidth="0.1" opacity="0.28" />
      <g strokeLinecap="round" fill="none">
        {back.map(([w, d]) => <path key={w} d={d} stroke={paint.back} strokeWidth={w + 0.1} />)}
        {front.map(([w, d]) => <path key={w} d={d} stroke={paint.edge} strokeWidth={w + 0.16} />)}
        {front.map(([w, d]) => <path key={w} d={d} stroke={paint.front} strokeWidth={w} />)}
      </g>
      {board.vias.map(([x, y, d], i) => (
        <g key={i}>
          <circle cx={n(x)} cy={n(y)} r={d / 2} fill={paint.front} stroke={paint.edge} strokeWidth="0.06" />
          <circle cx={n(x)} cy={n(y)} r={d * 0.24} fill="#0b0f10" />
          <path d={`M${n(x - d * 0.3)} ${n(y - d * 0.12)}a${d * 0.33} ${d * 0.33} 0 0 1 ${d * 0.24} ${-d * 0.2}`} stroke="#fff" strokeWidth="0.05" opacity="0.5" fill="none" />
        </g>
      ))}
      {board.parts.map((part) => (
        <g key={part.ref}>
          {part.pads.map((pad, i) => (
            <g key={i}>
              <PadShape pad={pad} fill={paint.edge} grow={0.07} />
              <PadShape pad={pad} fill="url(#hasl)" />
              {pad.side === 'both' && <circle cx={n(pad.x)} cy={n(pad.y)} r={n(Math.min(pad.w, pad.h) * 0.3)} fill="#0b0f10" />}
            </g>
          ))}
        </g>
      ))}
      <path d={silk} fill="none" stroke={SILK} strokeWidth="0.13" strokeLinecap="round" strokeLinejoin="round" />
    </g>
  )
})

/** `bare` parts sit on the other side: only their pins come through. */
type Bare = ReadonlySet<string>

function silkscreen(board: BoardView): string {
  let d = ''
  const labels = placeLabels(board)
  for (const [ref, l] of labels) d += strokeText(ref, l.x, l.y, l.size)
  for (const part of board.parts) {
    const b = bodyBox(part, board)
    const look = lookOf(part)
    if (look === 'passive') {
      const f = passiveFrame(part)
      const [ax, ay] = [Math.cos((f.angle * Math.PI) / 180), Math.sin((f.angle * Math.PI) / 180)]
      const half = Math.max(...padHalf(part.pads[0]).map((v, i) => v * Math.abs(i ? ax : ay))) + 0.16
      for (const s of [-1, 1]) {
        const [x, y] = [f.cx - ay * s * half, f.cy + ax * s * half]
        const r = f.length * 0.16
        d += `M${n(x - ax * r)} ${n(y - ay * r)}L${n(x + ax * r)} ${n(y + ay * r)}`
      }
    } else if (look === 'chip') {
      const one = part.pads.find((p) => p.number === '1')
      const { body } = chipFrame(part)
      const c = Math.min(body.w, body.h) * 0.12
      if (part.pads.length > 16)
        for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
          const x = body.x + body.w / 2 + sx * (body.w / 2 + 0.12)
          const y = body.y + body.h / 2 + sy * (body.h / 2 + 0.12)
          d += `M${n(x - sx * c)} ${n(y)}H${n(x)}V${n(y - sy * c)}`
        }
      if (one) {
        const [hx, hy] = padHalf(one)
        const left = one.x < body.x + body.w / 2
        const x = left ? one.x - hx - 0.3 : one.x + hx + 0.3
        d += `M${n(x)} ${n(one.y)}l${left ? -0.4 : 0.4} ${-0.25}v0.5z`
        void hy
      }
    } else if (look === 'header' || look === 'crystal' || look === 'tact') {
      const m = 0.18
      const box = look === 'crystal' ? { x: part.bbox[0], y: part.bbox[1], w: part.bbox[2] - part.bbox[0], h: part.bbox[3] - part.bbox[1] } : b
      d += `M${n(box.x - m)} ${n(box.y - m)}h${n(box.w + 2 * m)}v${n(box.h + 2 * m)}h${n(-box.w - 2 * m)}z`
    }
  }
  return d
}

export const BoardShadows = memo(function BoardShadows({ board, bare }: { board: BoardView; bare?: Bare }) {
  return (
    <g fill="#04100d">
      {board.parts.map((part) => {
        if (bare?.has(part.ref) || lookOf(part) === 'lands') return null
        const b = bodyBox(part, board)
        const tilt = lookOf(part) === 'chip' ? straight(part).tilt : 0
        const h = { passive: 0.16, chip: 0.24, header: 0.55, usb: 0.55, plug: 0.6, jack: 0.9, card: 0.3, screws: 0.9, lands: 0, tact: 0.5, slide: 0.4, crystal: 0.22, box: 0.3 }[lookOf(part)]
        return (
          <g key={part.ref} transform={tilt ? `rotate(${tilt} ${b.x + b.w / 2} ${b.y + b.h / 2})` : undefined}>
            <rect x={b.x + h * 0.8} y={b.y + h * 1.3} width={b.w} height={b.h} rx="0.3" opacity="0.2" />
            <rect x={b.x + h * 0.45} y={b.y + h * 0.75} width={b.w} height={b.h} rx="0.2" opacity="0.32" />
          </g>
        )
      })}
    </g>
  )
})

export const BoardParts = memo(function BoardParts({ board, bare }: { board: BoardView; bare?: Bare }) {
  return <g>{board.parts.filter((part) => !bare?.has(part.ref)).map((part) => <PartArt key={part.ref} part={part} board={board} />)}</g>
})

/** A whole board as one picture, used in the intake tray and the case file. */
export const BoardPicture = memo(function BoardPicture({ board, className, title, mark, bare, children }: { board: BoardView; className?: string; title?: string; mark?: string | null; bare?: Bare; children?: ReactNode }) {
  const m = 1.6
  const marked = board.parts.find((p) => p.ref === mark)
  const [mx, my] = marked ? centre(marked) : [0, 0]
  const r = marked ? Math.max(marked.bbox[2] - marked.bbox[0], marked.bbox[3] - marked.bbox[1]) * 0.62 + 1 : 0
  return (
    <svg className={className} viewBox={`${-m} ${-m} ${board.width + 2 * m} ${board.height + 2 * m}`} role={title ? 'img' : undefined}
      aria-label={title} aria-hidden={title ? undefined : true}>
      <BoardBase board={board} />
      <BoardShadows board={board} bare={bare} />
      <BoardParts board={board} bare={bare} />
      {children}
      {marked && <path d={`M${mx - r} ${my + r * 0.2}C${mx - r * 1.05} ${my - r * 1.2} ${mx + r * 1.1} ${my - r * 1.15} ${mx + r} ${my}S${mx - r * 0.7} ${my + r * 1.3} ${mx - r * 0.86} ${my - r * 0.3}`} fill="none" stroke="#ff4b2e" strokeWidth="0.55" strokeLinecap="round" />}
    </svg>
  )
})
