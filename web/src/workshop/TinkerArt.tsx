import { memo, useMemo } from 'react'
import type { BoardView, Broken, Part, TestPoint } from '../api/types'
import { PadShape } from '../board/BoardArt'
import { bodyBox, n, passiveFrame } from '../board/geometry'
import { ledTint } from '../board/PartArt'
import { Pin } from '../board/Pin'
import { Screw } from '../ui/bits'
import { needle, sayAmps, sayVolts, TONE_WORD, toneOf, type Flag, type Tone } from './tinkerLogic'
import css from './Tinker.module.css'

const LINE: Record<Tone, string> = { steady: '#ffe3a0', low: '#ff9d3f', gone: '#ff4b2e', high: '#ff7df0' }

/** The copper of every line that carries voltage, coloured by what the fault did to it. */
export const LiveLines = memo(function LiveLines({ board, nets, broken }: { board: BoardView; nets: Broken['nets']; broken: boolean }) {
  const lines = nets.filter((q) => Math.max(q.before, q.after) > 0.3)
  return (
    <g strokeLinecap="round" fill="none">
      {lines.map((q) => {
        const tone = broken ? toneOf(q.before, q.after) : 'steady'
        return (
          <g key={`${q.net}${tone}`} className={css.line} data-tone={tone}>
            {board.tracks.filter((t) => t.net === q.net).map((t, i) => (
              <path key={i} d={`M${n(t.x1)} ${n(t.y1)}L${n(t.x2)} ${n(t.y2)}`} stroke={LINE[tone]} strokeWidth={t.w * (tone === 'steady' ? 0.62 : 0.9)}
                opacity={(t.side === 'back' ? 0.55 : 1) * (tone === 'steady' ? 0.8 : 1)} strokeDasharray={tone === 'gone' ? '0.5 0.75' : undefined} />
            ))}
            {tone !== 'steady' && board.parts.flatMap((p) => p.pads.filter((x) => x.net === q.net).map((x, i) => <PadShape key={p.ref + i} pad={x} fill={LINE[tone]} grow={0.04} opacity={0.75} />))}
          </g>
        )
      })}
    </g>
  )
})

const ledSpot = (part: Part, board: BoardView) => {
  if (part.pads.length === 2) { const f = passiveFrame(part); return [f.cx, f.cy] }
  const b = bodyBox(part, board)
  return [b.x + b.w / 2, b.y + b.h / 2]
}

/** Lights, the part that warms up, and where the meter would touch for the reading being looked at. */
export function Signs({ board, lit, hot, points }: { board: BoardView; lit: string[]; hot: string | null; points: TestPoint[] }) {
  const warm = useMemo(() => {
    const part = board.parts.find((p) => p.ref === hot)
    return part ? bodyBox(part, board) : null
  }, [board, hot])
  return (
    <>
      {lit.map((ref) => {
        const part = board.parts.find((p) => p.ref === ref)
        if (!part) return null
        const [x, y] = ledSpot(part, board)
        return <circle key={ref} cx={x} cy={y} r="6.5" fill={`url(#glow-${ledTint(part.value)})`} className={css.glow} />
      })}
      {warm && (
        <g className={css.hot}>
          <ellipse cx={warm.x + warm.w / 2} cy={warm.y + warm.h / 2} rx={warm.w / 2 + 2.4} ry={warm.h / 2 + 2.4} fill="url(#glow-red)" />
          {[-0.75, 0, 0.75].map((dx, i) => (
            <path key={dx} className={css.wisp} style={{ animationDelay: `${i * -0.7}s` }} fill="none" stroke="#f3f5f2" strokeWidth="0.26" strokeLinecap="round"
              d={`M${warm.x + warm.w / 2 + dx} ${warm.y - 0.2}c-0.7 -0.9 0.7 -1.300 0 -2.200s0.500 -1.200 0 -1.900`} />
          ))}
        </g>
      )}
      {points.map((p) => (
        <g key={p.lead}>
          <circle cx={p.x} cy={p.y} r="0.95" fill="none" stroke="#fff" strokeWidth="0.5" />
          <circle cx={p.x} cy={p.y} r="0.95" fill="none" stroke={p.lead === 'red' ? '#c2321f' : '#1c2226'} strokeWidth="0.3" />
        </g>
      ))}
    </>
  )
}

/** Small paper flags on pins, one per line, with the volts written on. */
export function VoltFlags({ flags, broken }: { flags: Flag[]; broken: boolean }) {
  return (
    <section aria-label="Volts on each line"><ul className={css.flags}>
      {flags.map((f) => {
        const tone = broken ? toneOf(f.before, f.after) : 'steady'
        return (
          <li key={f.net}>
            <Pin x={f.x} y={f.y}>
              <div className={css.flag} data-left={f.left || undefined} data-below={f.below || undefined} data-tone={tone}>
                <i aria-hidden="true" />
                <div>
                  <b><Roll now={sayVolts(broken ? f.after : f.before)} was={sayVolts(f.before)} />{tone !== 'steady' && <em>{TONE_WORD[tone]}</em>}</b>
                  <span title={f.label}>{f.label}</span>
                </div>
              </div>
            </Pin>
          </li>
        )
      })}
    </ul></section>
  )
}

/** A value that rolls over like a counter wheel when it changes. */
export function Roll({ now, was }: { now: string; was: string }) {
  const turned = now !== was
  return (
    <span className={css.roll} key={now}>
      {turned && <span className={css.old} aria-hidden="true">{was}</span>}
      <span className={turned ? css.fresh : undefined}>{now}</span>
    </span>
  )
}

const MARKS = [0, 0.05, 0.1, 0.25, 0.5, 1, 1.5]

/** A panel meter for the current the board draws. A thin mark stays where the needle rests on a healthy board. */
export function Ammeter({ before, now }: { before: number; now: number }) {
  const at = (deg: number, r: number) => {
    const t = ((deg - 90) * Math.PI) / 180
    return [150 + Math.cos(t) * r, 150 + Math.sin(t) * r]
  }
  const arc = (from: number, to: number, r: number) => {
    const [a, b] = [at(from, r), at(to, r)]
    return `M${a[0]} ${a[1]}A${r} ${r} 0 0 1 ${b[0]} ${b[1]}`
  }
  return (
    <section className={css.amps} data-tip-anchor="supply" aria-label={`Current from the supply: ${sayAmps(now)}. A healthy board draws ${sayAmps(before)}.`}>
      <svg viewBox="0 0 300 172" aria-hidden="true">
        <rect x="8" y="10" width="288" height="160" rx="9" fill="#0e1a20" opacity="0.28" />
        <rect x="2" y="2" width="290" height="160" rx="8" fill="#a9b7bc" stroke="#55666e" strokeWidth="1.4" />
        <path d="M5 154V10a5 5 0 0 1 5 -5H286" fill="none" stroke="#e3eaec" strokeWidth="2" />
        <Screw x={14} y={15} r={5} /><Screw x={280} y={15} r={5} /><Screw x={14} y={149} r={5} /><Screw x={280} y={149} r={5} />
        <path d="M34 20h226v92H34z" fill="#1a2226" /><path d="M38 24h218v84H38z" fill="#f1eedd" />
        <clipPath id="amp-face"><path d="M38 24h218v84H38z" /></clipPath>
        <g clipPath="url(#amp-face)">
          <path d={arc(needle(0.5), 48, 99)} stroke="#c2321f" strokeWidth="7" fill="none" /><path d={arc(-48, 48, 95)} stroke="#14212a" strokeWidth="1.3" fill="none" />
          {MARKS.map((m) => {
            const [a, b, t] = [at(needle(m), 95), at(needle(m), 103), at(needle(m), 113)]
            return <g key={m}><path d={`M${a[0]} ${a[1]}L${b[0]} ${b[1]}`} stroke="#14212a" strokeWidth="1.5" /><text x={t[0]} y={t[1] + 3} className={css.dialNo}>{m === 0.05 || m === 0.25 ? '' : m}</text></g>
          })}
          <text x="150" y="86" className={css.dialA}>A</text>
          <path d="M150 150V58" stroke="#5d737d" strokeWidth="1.6" strokeDasharray="3 3" style={{ transform: `rotate(${needle(before)}deg)`, transformOrigin: '150px 150px' }} />
          <path d="M148.500 150L149.600 50h0.800L151.500 150z" fill="#14212a" className={css.needle} style={{ transform: `rotate(${needle(now)}deg)` }} />
          <path d="M38 24h110L60 108H38z" fill="#fff" opacity="0.28" />
        </g>
        <path d="M120 112a30 22 0 0 1 60 0z" fill="#1a2226" />
      </svg>
      <p><b>{sayAmps(now)}</b> <span>{now === before ? 'drawn from the supply' : `was ${sayAmps(before)}`}</span></p>
    </section>
  )
}

/** What each kind of damage looks like, drawn on its tag. */
export function Damage({ mode }: { mode: string }) {
  const kind = mode.split('_')[0]
  return (
    <svg viewBox="0 0 40 28" aria-hidden="true" className={css.damage}>
      {kind === 'short' ? (
        <>
          <path d="M2 19h10M28 19h10" stroke="#14212a" strokeWidth="3" strokeLinecap="round" />
          <path d="M12 19c4 -9 12 -9 16 0" stroke="#b4632a" strokeWidth="3" fill="none" strokeLinecap="round" />
          <path d="M20 8V2M13 9L9 4M27 9l4 -5" stroke="#c2321f" strokeWidth="2.4" strokeLinecap="round" />
        </>
      ) : kind === 'open' ? (
        <path d="M2 16h11l3 -5M38 16H26l-3 6M19 4l3 5 -5 5 5 5 -3 6" stroke="#14212a" strokeWidth="2.800" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      ) : kind === 'wrong' ? (
        <>
          <rect x="3" y="8" width="17" height="13" rx="1.500" fill="none" stroke="#14212a" strokeWidth="2" strokeDasharray="3 2.500" />
          <rect x="18" y="4" width="19" height="14" rx="1.500" fill="#14212a" transform="rotate(9 27 11)" /><path d="M23 9.500l9 1.500" stroke="#f1eedd" strokeWidth="2" />
        </>
      ) : kind === 'through' ? (
        <>
          <rect x="11" y="6" width="18" height="16" rx="1.500" fill="none" stroke="#14212a" strokeWidth="2.200" />
          <path d="M1 14h33M30 9l6 5 -6 5" stroke="#c2321f" strokeWidth="2.600" fill="none" strokeLinecap="round" strokeLinejoin="round" />
        </>
      ) : (
        <>
          <rect x="10" y="5" width="20" height="18" rx="1.500" fill="#14212a" /><path d="M4 10h6M4 18h6M30 10h6M30 18h6" stroke="#14212a" strokeWidth="2.200" />
          <path d="M16 10l8 8M24 10l-8 8" stroke="#ff8a5c" strokeWidth="2.400" strokeLinecap="round" />
        </>
      )}
    </svg>
  )
}
