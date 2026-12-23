import { memo, useMemo } from 'react'
import type { BoardView, Checked, Spot, Taken } from '../api/types'
import { joinOutline, centre, findPad } from '../board/geometry'
import { useHover } from '../board/hover'
import { Pin } from '../board/Pin'
import { strokes } from '../board/BoardArt'
import { healthyValue, lineOf, mirror, redOf, sayValue, type Side } from './logic'
import css from './Marks.module.css'
import type { Stuck } from './saved'

/** A small flag at every spot that was measured: green ink for fine, red for off. */
export function Flags({ board, view, side, spots, readings, checked, onSpot }: { board: BoardView; view: BoardView; side: Side; spots: Spot[]; readings: Taken[]; checked: Checked | null; onSpot: (id: string) => void }) {
  // Two readings on one pad share a pole, so the second flag hangs under the first.
  const flags = useMemo(() => {
    const poles = new Map<string, number>()
    return readings.flatMap((r, i) => {
      const spot = spots.find((s) => s.id === r.id)
      const at = spot && redOf(spot)
      if (!spot || !at || !findPad(view, { part: at.part, pad: at.pad })) return []
      const [{ x, y }] = mirror(board, side, [at])
      const key = `${x.toFixed(1)} ${y.toFixed(1)}`
      const level = poles.get(key) ?? 0
      poles.set(key, level + 1)
      return [{ id: r.id, no: i + 1, spot, x, y, level, text: sayValue(r.value, spot.unit) }]
    })
  }, [board, view, side, spots, readings])
  return flags.map((f) => {
    const state = checked?.rows.find((q) => q.id === f.id)?.state
    return (
      <Pin key={f.id} x={f.x} y={f.y} className={css.over}>
        <button className={css.flag} data-state={state} data-left={f.x > board.width * 0.72 || undefined} style={{ '--level': f.level } as React.CSSProperties} onClick={() => onSpot(f.id)}
          title={`${f.spot.label}. Healthy: ${f.spot.healthy}`} aria-label={`${f.spot.label}: ${f.text}${state ? state === 'ok' ? ', fine' : `, too ${state}` : ''}. Measure it again`}>
          <i>{f.no}</i>{f.text}
        </button>
      </Pin>
    )
  })
}

/** Notes in the person's own hand, stuck on the parts they are about. */
export function Stickers({ view, notes, onPick }: { view: BoardView; notes: Stuck[]; onPick: (part: string) => void }) {
  return notes.map((q) => {
    const part = view.parts.find((p) => p.ref === q.part)
    if (!part) return null
    const [x] = centre(part)
    return <Pin key={q.part} x={x} y={part.bbox[3]} className={css.over}><button className={css.sticker} onClick={() => onPick(q.part)} aria-label={`Note on ${q.part}: ${q.text}`}>{q.text}</button></Pin>
  })
}

/** Rings where the red and the black probe go. */
export function Rings({ board, view, side, spot }: { board: BoardView; view: BoardView; side: Side; spot: Spot }) {
  return mirror(board, side, spot.points).filter((p) => findPad(view, { part: p.part, pad: p.pad })).map((p) => (
    <Pin key={p.lead} x={p.x} y={p.y}><span className={css.ring} data-lead={p.lead} aria-hidden="true"><i /></span></Pin>
  ))
}

/** One line of print along the mat: what the pointer is on, and what it reads when all is well. */
export function Readout({ board, spots }: { board: BoardView; spots: Spot[] }) {
  const { net, part } = useHover()
  const over = part ? board.parts.find((p) => p.ref === part) : undefined
  const line = useMemo(() => (net ? lineOf(board, spots, net) : null), [board, spots, net])
  const own = over ? spots.find((s) => s.part === over.ref) : undefined
  const reads = line?.role === 'ground' ? '0 V, the side you measure from' : line?.volts ? `${healthyValue(line.volts)} when healthy` : line?.ohms ? `${healthyValue(line.ohms)} to ground when healthy` : ''
  return (
    <p className={css.readout}>
      {!over && !line && <span>Press a part or a line to look it up.</span>}
      {over && <span><b>{over.ref}</b> {over.value}</span>}
      {over && !line && <span className={css.extra}>{own ? `${own.label.replace(/ \(.*\)$/, '')}: ${healthyValue(own)}` : over.job}</span>}
      {line && <span><i data-role={line.role} />{line.label}</span>}
      {line && reads && <span>{reads}</span>}
    </p>
  )
}

/** A light that runs along the copper, one line after another, while the board is being looked through. */
export const Searching = memo(function Searching({ board }: { board: BoardView }) {
  const lines = useMemo(() => board.nets.filter((q) => q.role !== 'ground')
    .map((q) => board.tracks.filter((t) => t.net === q.name && t.side !== 'inner')).filter((t) => t.length > 1)
    .sort((a, b) => b.length - a.length).slice(0, 14)
    .map((tracks) => strokes(tracks.map((t) => ({ ...t, w: 0 })))[0][1]), [board])
  return (
    <g className={css.search}>
      <path d={joinOutline(board.outline)} fill="#06100e" opacity="0.42" fillRule="evenodd" />
      {lines.map((d, i) => (
        <g key={i} fill="none" strokeLinecap="round" style={{ animationDelay: `${(i * 0.31) % 2.2}s` }}>
          <path d={d} stroke="#ffb35c" strokeWidth="0.5" opacity="0.2" /><path d={d} pathLength="100" stroke="#ffe7b0" strokeWidth="0.42" className={css.run} style={{ animationDelay: `${(i * -0.83) % 3}s` }} />
        </g>
      ))}
    </g>
  )
})
