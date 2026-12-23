import { useLayoutEffect, useRef } from 'react'
import type { Clue } from '../api/types'
import { useGame } from '../case/game'
import { moverOf } from '../case/reducer'
import { still } from '../ui/motion'
import css from './Slips.module.css'

const LABELS: Record<string, string> = { yes: 'Yes', no: 'No', none: 'None', gone: 'No short', still: 'Still short' }
export const clueReading = (c: Pick<Clue, 'display'>) => LABELS[c.display] ?? c.display

/** Printed slips along the mat's edge, in the order they were taken. The newest lies on top. */
export function Slips() {
  const { s, dispatch, undo } = useGame()
  const file = s.file!
  const row = useRef<HTMLOListElement>(null)
  const count = useRef(file.clues.length)
  useLayoutEffect(() => {
    const grew = file.clues.length > count.current
    count.current = file.clues.length
    const last = row.current?.lastElementChild as HTMLElement | null
    if (!grew || !last || still()) return
    row.current!.scrollLeft = row.current!.scrollWidth
    const to = last.getBoundingClientRect()
    const slot = document.querySelector('[data-tip-anchor="meter"]')?.getBoundingClientRect()
    const from = slot?.width ? { x: slot.x - 170, y: slot.y + slot.height * 0.5 } : { x: innerWidth, y: to.y - 200 }
    last.animate(
      [{ transform: `translate(${from.x - to.x}px, ${from.y - to.y}px) rotate(5deg)` }, { transform: 'rotate(var(--lean))' }],
      { duration: 620, easing: 'cubic-bezier(.4,.1,.2,1)' },
    )
  }, [file.clues.length])
  const trace = (c: Clue) => dispatch({ type: 'clue', id: s.clue === c.id ? null : c.id })
  return (
    <section className={css.edge} aria-label="Clues" data-tip-anchor="clues">
      {file.clues.length === 0 ? <p className={css.none}>Readings you keep are taped here, in order.</p> : (
        <>
          <ol ref={row}>
            {file.clues.map((c, i) => {
              const mover = moverOf(file, c.id)
              return (
                <li key={c.id} data-clue={c.id} style={{ '--lean': `${[-1.6, 0.9, -0.5, 1.7][i % 4]}deg` } as React.CSSProperties}>
                  <button onClick={() => trace(c)} aria-pressed={s.clue === c.id}
                    aria-label={`Clue ${i + 1}. ${c.label}: ${clueReading(c)}. ${c.ok ? 'Healthy' : `Not healthy, should be ${c.healthy}`}. ${mover ? `Moved ${mover === '?' ? 'the unlisted cause' : mover} most.` : ''}`}>
                    <i className={css.tape} />
                    <small>{String(i + 1).padStart(2, '0')} {c.label}</small>
                    <strong>{clueReading(c)}</strong>
                    <span data-ok={c.ok || undefined}>{c.ok ? <svg viewBox="0 0 12 12"><path d="M2 6.5l3 3 5-7" /></svg> : <svg viewBox="0 0 12 12"><path d="M6 1.5v5.5M6 9.6v.6" /></svg>}{c.ok ? 'healthy' : 'not healthy'}</span>
                  </button>
                </li>
              )
            })}
          </ol>
          {!file.closed_at && <button className={css.undo} onClick={() => void undo()} title="Peel off the last reading (U)">Undo last</button>}
        </>
      )}
    </section>
  )
}

/** The slip hanging out of the meter while a reading waits to be kept. */
export function FreshSlip() {
  const { s, primary } = useGame()
  if (s.step !== 'read' || !s.reading) return null
  const test = s.file!.tests.find((t) => t.id === s.reading!.test_id)
  return (
    <button className={css.fresh} onClick={primary} aria-label="Tear off the slip and keep this clue" tabIndex={-1}>
      <span><small>{test?.label}</small><strong>{clueReading(s.reading)}</strong><em>healthy: {test?.healthy.toLowerCase().startsWith('n') ? test.healthy.toLowerCase() : test?.healthy}</em></span>
    </button>
  )
}

