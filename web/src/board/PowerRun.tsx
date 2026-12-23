import { useEffect, useMemo, useRef } from 'react'
import type { BoardView } from '../api/types'
import { still } from '../ui/motion'
import { sound } from '../ui/sound'
import { bodyBox, passiveFrame } from './geometry'
import { ledTint } from './PartArt'
import { planPower } from './power'
import css from './PowerRun.module.css'

const LEAD_IN = 1100
const RUN = 3600
const HOLD = 2400

/** The second spark: current walks out from the supply along the board's own tracks and each part wakes as it is reached. */
export function PowerRun({ board, onDone }: { board: BoardView; onDone: () => void }) {
  const plan = useMemo(() => planPower(board), [board])
  const done = useRef(onDone)
  useEffect(() => { done.current = onDone })
  const quick = still()
  const at = (mm: number) => (quick ? 0 : LEAD_IN + (mm / plan.length) * RUN)
  const leds = board.parts.filter((p) => p.kind === 'led')
  const lit = new Set(plan.wakes.map((w) => w.ref))

  useEffect(() => {
    const timers = quick ? [] : plan.wakes.map((w, i) => setTimeout(() => sound.wake(i), LEAD_IN + (w.at / plan.length) * RUN))
    timers.push(setTimeout(() => done.current(), quick ? 1200 : LEAD_IN + RUN + HOLD))
    return () => timers.forEach(clearTimeout)
  }, [plan, quick])

  // A board with no LED of its own gets a clip-on lamp at the last connector the current reaches.
  const last = [...plan.wakes].reverse().map((w) => board.parts.find((p) => p.ref === w.ref)!).find((p) => p.kind === 'connector')
  const pin = last?.pads.find((p) => board.nets.find((q) => q.name === p.net)?.role === 'power' && p.net !== plan.wakes[0]?.ref && /3/.test(p.net ?? '')) ?? last?.pads[0]

  return (
    <g className={css.run}>
      <g fill="none" strokeLinecap="round">
        {plan.flows.map((f, i) => {
          const time = { animationDelay: `${at(f.at)}ms`, animationDuration: `${quick ? 1 : Math.max(40, (f.length / plan.length) * RUN)}ms` }
          return (
            <g key={i}>
              <path d={f.d} pathLength="1" className={css.halo} strokeWidth={f.w * 2.6} style={time} />
              <path d={f.d} pathLength="1" className={css.core} strokeWidth={f.w * 0.8} style={time} />
            </g>
          )
        })}
      </g>
      {plan.wakes.map((w) => {
        const part = board.parts.find((p) => p.ref === w.ref)!
        const b = bodyBox(part, board)
        return (
          <rect key={w.ref} x={b.x - 0.25} y={b.y - 0.25} width={b.w + 0.5} height={b.h + 0.5} rx="0.35" className={css.wake} style={{ animationDelay: `${at(w.at)}ms` }} />
        )
      })}
      {leds.filter((p) => lit.has(p.ref)).map((p) => {
        const f = passiveFrame(p)
        return <Glow key={p.ref} x={f.cx} y={f.cy} r={13} tint={ledTint(p.value)} delay={at(plan.length)} />
      })}
      {leds.length === 0 && pin && (
        <g className={css.lampIn}>
          <path d={`M${pin.x} ${pin.y}v2.2`} stroke="#c3cbcd" strokeWidth="0.35" />
          <path d={`M${pin.x - 0.55} ${pin.y + 2}h1.1v1.5h-1.1z`} fill="#c2321f" />
          <circle cx={pin.x} cy={pin.y + 4.5} r="1.25" fill="#fff3d6" stroke="#94692a" strokeWidth="0.14" />
          <path d={`M${pin.x - 0.4} ${pin.y + 4.8}l0.25 -0.7 0.15 0.5 0.15 -0.5 0.25 0.7`} stroke="#b06a10" strokeWidth="0.12" fill="none" />
          <Glow x={pin.x} y={pin.y + 4.5} r={13} tint="warm" delay={at(plan.length)} />
        </g>
      )}
    </g>
  )
}

const Glow = ({ x, y, r, tint, delay }: { x: number; y: number; r: number; tint: string; delay: number }) => (
  <circle cx={x} cy={y} r={r} fill={`url(#glow-${tint})`} className={css.glow} style={{ animationDelay: `${delay}ms` }} />
)
