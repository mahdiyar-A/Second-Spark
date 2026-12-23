import type { CSSProperties } from 'react'
import type { BoardView } from '../api/types'
import { BoardPicture } from '../board/BoardArt'
import { Tape } from '../ui/bits'
import css from './Own.module.css'

export const SUPPLY = '#ff7a3d'
export const INKS = ['#39d0c3', '#ffd23f', '#d79bff', '#8fd14f']
const MARGIN = 1.6

interface Props { view: BoardView; part: string; net: string; volts: string; rows: { key: number; ref: string; out: string; volts: string }[] }

/** The board as read from the file, with the guess drawn on it in marker. */
export function OwnMap({ view, part, net, volts, rows }: Props) {
  const lines = [{ net, ink: SUPPLY }, ...rows.map((r, i) => ({ net: r.out, ink: INKS[i % INKS.length] }))]
  const marks = [{ key: 'in', ref: part, ink: SUPPLY, text: `${volts} V in` }, ...rows.map((r, i) => ({ key: text(r.key), ref: r.ref, ink: INKS[i % INKS.length], text: `makes ${r.volts} V` }))]
  const size = Math.max(view.width, view.height) / 24
  const taken: [number, number, number][] = [] // labels placed so far, so that no two cover each other
  const place = (top: number, bottom: number, left: number, wide: number) => {
    const tries = [top - size * 1.5, bottom + size * 0.15, top - size * 3, bottom + size * 1.65, top + size * 0.3]
    const free = (y: number) => y > -MARGIN && y + size * 1.4 < view.height + MARGIN && taken.every(([x, at, w]) => Math.abs(y - at) >= size * 1.4 || left > x + w || left + wide < x)
    const y = tries.find(free) ?? tries[4]
    taken.push([left, y, wide])
    return y
  }
  const box = `${-MARGIN} ${-MARGIN} ${view.width + 2 * MARGIN} ${view.height + 2 * MARGIN}`
  return (
    <figure className={css.map}>
      <Tape at="left" />
      <div className={css.art} style={{ '--ratio': (view.width + 2 * MARGIN) / (view.height + 2 * MARGIN) } as CSSProperties}>
        <BoardPicture board={view} title={`Drawing of the board. Power comes in at ${part}.`} />
        <svg viewBox={box} aria-hidden="true">
          {lines.map(({ net: name, ink }, i) => (
            <g key={i} stroke={ink} fill="none" strokeLinecap="round" opacity="0.9">
              {view.tracks.map((t, k) => t.net === name && <path key={k} d={`M${t.x1} ${t.y1}L${t.x2} ${t.y2}`} strokeWidth={Math.max(t.w * 0.7, size * 0.16)} />)}
              {view.parts.flatMap((p) => p.pads.map((d, k) => d.net === name && <circle key={p.ref + k} cx={d.x} cy={d.y} r={size * 0.22} fill={ink} stroke="none" />))}
            </g>
          ))}
          {marks.map(({ key, ref, ink, text: words }) => {
            const at = view.parts.find((p) => p.ref === ref)
            if (!at) return null
            const [x0, y0, x1, y1] = at.bbox
            const g = size * 0.35
            const wide = words.length * size * 0.5 + size * 0.7
            const x = Math.min(Math.max((x0 + x1) / 2 - wide / 2, -MARGIN + 0.2), view.width + MARGIN - wide - 0.2)
            const y = place(y0 - g, y1 + g, x, wide)
            return (
              <g key={key}>
                <rect x={x0 - g} y={y0 - g} width={x1 - x0 + 2 * g} height={y1 - y0 + 2 * g} rx={size * 0.5} fill="none" stroke="#0b1317" strokeWidth={size * 0.32} opacity="0.55" />
                <rect x={x0 - g} y={y0 - g} width={x1 - x0 + 2 * g} height={y1 - y0 + 2 * g} rx={size * 0.5} fill="none" stroke={ink} strokeWidth={size * 0.18} />
                <rect x={x} y={y} width={wide} height={size * 1.35} rx={size * 0.12} fill={ink} />
                <text x={x + wide / 2} y={y + size * 0.99} textAnchor="middle" fontSize={size} fontWeight="700" fontFamily="var(--text)" fill="#14212a">{words}</text>
              </g>
            )
          })}
        </svg>
      </div>
    </figure>
  )
}

const text = (n: number) => String(n)
