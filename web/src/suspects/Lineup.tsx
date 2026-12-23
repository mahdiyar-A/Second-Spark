import { useLayoutEffect, useRef, type CSSProperties } from 'react'
import type { Suspect } from '../api/types'
import { setHover } from '../board/hover'
import { useGame } from '../case/game'
import { keyOf, percent } from '../case/reducer'
import { still, useMedia } from '../ui/motion'
import { Screw } from '../ui/bits'
import { Figure, LEGS } from './Figure'
import css from './Lineup.module.css'

const TICKS = [0, 25, 50, 75, 100]

/** Suspects stand on their own legs against a height chart. Taller means more likely. */
export function Lineup() {
  const { s, dispatch } = useGame()
  const file = s.file!
  const narrow = useMedia('(max-width: 960px)')
  const places = narrow ? 7 : 6
  const up = file.suspects.filter((q) => q.word !== 'cleared')
  const standing = up.slice(0, places)
  const seated = [...up.slice(places), ...file.suspects.filter((q) => q.word === 'cleared')]
  const box = useSeatMoves(seated.map((q) => keyOf(q.part)).join())
  const open = (q: Suspect) => dispatch({ type: 'suspect', key: s.suspect === keyOf(q.part) ? null : keyOf(q.part) })
  const cleared = file.suspects.filter((q) => q.word === 'cleared').length
  const hover = (q: Suspect | null) => setHover({ part: q?.part ?? null })

  return (
    <section ref={box} className={css.wall} aria-label="Suspects, most likely first" data-tip-anchor="lineup" style={{ '--n': places } as CSSProperties}>
      <svg className={css.screws} aria-hidden="true"><Screw x={13} y={13} r={5} out={!!s.suspect} /></svg>
      <h2>Suspects <span>taller means more likely</span></h2>
      <div className={css.chart}>
        {TICKS.map((t) => <i key={t} className={css.tick} style={{ '--at': t / 100 } as CSSProperties}><b>{t}</b></i>)}
        <ol className={css.row}>
          {[...standing].sort((a, b) => keyOf(a.part).localeCompare(keyOf(b.part))).map((q) => {
            const key = keyOf(q.part)
            const rank = standing.indexOf(q)
            const name = q.part ?? 'Other, something not on this list'
            return (
              <li key={key} className={css.place} style={{ '--rank': rank, '--p': q.p } as CSSProperties} data-top={rank === 0 || undefined}>
                <button
                  data-suspect={key} data-seat="up" data-open={s.suspect === key || undefined}
                  aria-expanded={s.suspect === key}
                  aria-label={`${rank + 1}. ${name}${q.part ? `, ${q.kind}` : ''}. ${percent(q.p)}, ${q.word}. ${q.job}`}
                  onClick={() => open(q)} onPointerEnter={() => hover(q)} onPointerLeave={() => hover(null)} onFocus={() => hover(q)} onBlur={() => hover(null)}
                >
                  <span className={css.shaft}>
                    <span className={css.body}>
                      <strong>{percent(q.p).replace('under ', '<').replace('over ', '>')}</strong>
                      <Figure kind={q.kind} value={q.value} name={key} />
                      <svg className={css.legs} viewBox="0 0 44 100" preserveAspectRatio="none" aria-hidden="true">
                        {LEGS[q.part ? q.kind : 'unknown'].map((x) => (
                          <g key={x}><path d={`M${x} 0V100`} stroke="#6f7c81" strokeWidth="3.6" /><path d={`M${x - 0.6} 0V100`} stroke="#dfe5e6" strokeWidth="1.5" /></g>
                        ))}
                        {!q.part && <path d="M22 0V100" stroke="#6b4d6e" strokeWidth="24" />}
                      </svg>
                    </span>
                  </span>
                  <span className={css.plate} data-long={!q.part || q.part.length > 4 || undefined}><kbd>{rank + 1}</kbd>{q.part ?? 'Other'}</span>
                  <em>{q.word}</em>
                </button>
              </li>
            )
          })}
        </ol>
        <div className={css.floor} />
      </div>
      <div className={css.bench}>
        <p>{seated.length === 0 ? 'Nobody has been cleared yet.' : cleared ? `${cleared} cleared, sitting down` : 'Waiting behind them'}</p>
        <ul>
          {seated.map((q) => {
            const key = keyOf(q.part)
            const out = q.word === 'cleared'
            return (
              <li key={key}>
                <button data-suspect={key} data-seat="down" data-out={out || undefined} data-open={s.suspect === key || undefined} onClick={() => open(q)}
                  aria-label={`${q.part ?? 'Other, something not on this list'}: ${percent(q.p)}, ${q.word}`}
                  onPointerEnter={() => hover(q)} onPointerLeave={() => hover(null)} onFocus={() => hover(q)} onBlur={() => hover(null)}>
                  <Figure kind={q.kind} value={q.value} name={key} ghost={out} /><span>{q.part ?? 'Other'}</span>
                </button>
              </li>
            )
          })}
        </ul>
      </div>
    </section>
  )
}

/** Slides a suspect between the chart and the bench when it is cleared or called back. */
function useSeatMoves(seats: string) {
  const ref = useRef<HTMLElement>(null)
  const before = useRef(new Map<string, { x: number; y: number; seat: string }>())
  useLayoutEffect(() => {
    const now = new Map<string, { x: number; y: number; seat: string }>()
    ref.current?.querySelectorAll<HTMLElement>('[data-suspect]').forEach((el) => {
      const r = el.getBoundingClientRect()
      const [key, seat] = [el.dataset.suspect!, el.dataset.seat!]
      now.set(key, { x: r.x, y: r.y, seat })
      const old = before.current.get(key)
      if (old && seat === 'down' && (old.x !== r.x || old.y !== r.y) && !still())
        el.animate([{ transform: `translate(${old.x - r.x}px, ${old.y - r.y}px)`, opacity: 0.4 }, { transform: 'none', opacity: 1 }], { duration: 620, easing: 'cubic-bezier(.3,.8,.3,1)' })
    })
    before.current = now
  }, [seats])
  return ref
}
