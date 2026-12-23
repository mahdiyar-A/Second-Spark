import { useEffect, useRef } from 'react'
import type { BoardView } from '../api/types'
import { camera } from '../board/camera'
import { centre, type Point } from '../board/geometry'
import { useGame } from '../case/game'
import { moverOf } from '../case/reducer'
import { still } from '../ui/motion'
import { pathOf, route45 } from './route'
import css from './Trace.module.css'

/** One run of copper from the clue, through the part on the board, to the suspect it moved. */
export function Trace({ board }: { board: BoardView }) {
  const { s } = useGame()
  const file = s.file!
  const clue = s.clue ?? strongest()
  const key = s.suspect ?? (clue ? moverOf(file, clue) : null)
  const active = !!clue && !!key && !s.ending && s.step === 'ready'
  const lines = useRef<(SVGPathElement | null)[]>([])
  const vias = useRef<(SVGGElement | null)[]>([])

  function strongest() {
    const q = file.suspects.find((x) => (x.part ?? '?') === s.suspect)
    return q?.evidence.reduce((a, e) => (!a || Math.abs(e.bits) > Math.abs(a.bits) ? e : a), q.evidence[0])?.clue_id ?? null
  }

  useEffect(() => {
    if (!active) return
    const part = board.parts.find((p) => p.ref === key)
    const draw = () => {
      const a = document.querySelector(`[data-clue="${clue}"]`)?.getBoundingClientRect()
      const b = document.querySelector(`[data-suspect="${CSS.escape(key)}"] svg`)?.getBoundingClientRect()
      const stops: Point[] = []
      if (a?.width) stops.push([a.x + a.width / 2, a.y + 6])
      if (part) stops.push(camera.toScreen(...centre(part)))
      // It ends on the suspect itself. The one that grew stands above its neighbours, so the way in is clear.
      if (b?.width) stops.push([b.x + b.width * (b.height > 30 ? 0.78 : 0.5), b.y + b.height / 2])
      const points: Point[] = []
      stops.slice(1).forEach((p, i) => points.push(...route45(stops[i], p, i ? 'h' : 'v')))
      const d = points.length ? pathOf(points) : ''
      lines.current.forEach((el) => el?.setAttribute('d', d))
      vias.current.forEach((el, i) => {
        el?.setAttribute('transform', stops[i] ? `translate(${stops[i][0]} ${stops[i][1]})` : 'translate(-99 -99)')
      })
    }
    const off = camera.subscribe(draw)
    window.addEventListener('resize', draw)
    // Suspects are still walking to their new places, so follow them until they stop.
    let frame = 0
    const until = performance.now() + (still() ? 60 : 1300)
    const follow = () => { draw(); if (performance.now() < until) frame = requestAnimationFrame(follow) }
    follow()
    return () => { off(); cancelAnimationFrame(frame); window.removeEventListener('resize', draw) }
  }, [active, clue, key, board, file, s.tray])

  if (!active) return null
  return (
    <svg className={css.trace} aria-hidden="true" key={`${clue}${key}`}>
      <path ref={(el) => { lines.current[0] = el }} className={css.shade} />
      <path ref={(el) => { lines.current[1] = el }} className={css.edge} pathLength="1" />
      <path ref={(el) => { lines.current[2] = el }} className={css.copper} pathLength="1" />
      <path ref={(el) => { lines.current[3] = el }} className={css.shine} pathLength="1" />
      <path ref={(el) => { lines.current[4] = el }} className={css.pulse} pathLength="1" />
      {[0, 1, 2].map((i) => (
        <g key={i} ref={(el) => { vias.current[i] = el }}>
          <g className={css.via} style={{ animationDelay: `${i * 330}ms` }}><circle r="9.5" fill="#6d3c14" /><circle r="8.5" fill="#d88a4c" /><path d="M-6 -2a6.3 6.3 0 0 1 5 -4.4" stroke="#ffd9b0" strokeWidth="1.8" fill="none" strokeLinecap="round" /><circle r="3.8" fill="#14212a" /></g>
        </g>
      ))}
    </svg>
  )
}
