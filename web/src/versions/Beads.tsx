import { useState } from 'react'
import { useGame } from '../case/game'
import { percent } from '../case/reducer'
import css from './Beads.module.css'
import { glimpse, layout, type Cell, type Step } from './tree'
import { useSteps, useThread } from './versions'

const GAP = 25
const DROP = 27

/** The thread the beads hang on. Each branch leaves its step in a loose curve. */
export function threadPath(cells: Cell[], gap: number, drop: number, r: number): string {
  const at = new Map(cells.map((c) => [c.step.id, c]))
  return cells.map((c) => {
    const from = c.step.parent ? at.get(c.step.parent) : undefined
    const [x, y] = [c.col * gap + r, c.row * drop + r]
    if (!from) return c.col > 0 ? `M${x - gap * 0.7} ${y}H${x}` : ''
    const [a, b] = [from.col * gap + r, from.row * drop + r]
    return b === y ? `M${a} ${b}Q${(a + x) / 2} ${b + 3} ${x} ${y}` : `M${a} ${b}C${a + gap * 0.2} ${y} ${a + gap * 0.3} ${y} ${x} ${y}`
  }).join('')
}

/** A soap bubble. Its tint tells what kind of step it was. */
export function Bubble({ step, lit }: { step: Step; lit: boolean }) {
  return <i className={css.bubble} data-kind={step.kind} data-lit={lit || undefined} aria-hidden="true" />
}

/** Saved steps in the corner of the mat: a short piece of thread with the newest beads on it. */
export function Beads() {
  const { s, dispatch } = useGame()
  const thread = useThread()
  const { goTo } = useSteps()
  const [over, setOver] = useState<string | null>(null)
  if (!thread || !s.file) return null
  const cells = glimpse(layout(thread).cells, thread.current, 6, 2)
  const [cols, rows] = [Math.max(...cells.map((c) => c.col)) + 1, Math.max(...cells.map((c) => c.row)) + 1]
  const told = cells.find((c) => c.step.id === over)
  return (
    <div className={css.pane}><div className={css.corner} role="group" aria-label="Saved steps">
      <div className={css.string} style={{ width: cols * GAP, height: rows * DROP }}>
        <svg aria-hidden="true" width={cols * GAP} height={rows * DROP}><path d={threadPath(cells, GAP, DROP, 12)} /></svg>
        {cells.map(({ step, col, row }) => {
          const here = step.id === thread.current
          return (
            <button key={step.id} className={css.bead} style={{ left: col * GAP, top: row * DROP }} aria-current={here || undefined}
              aria-label={`${here ? 'You are here' : 'Go back to'}: ${step.name ? `${step.name}, ` : ''}${step.label}. ${step.top} ${percent(step.p)}.`}
              onPointerEnter={() => setOver(step.id)} onPointerLeave={() => setOver(null)} onFocus={() => setOver(step.id)} onBlur={() => setOver(null)}
              onClick={() => { if (!here) void goTo(step) }}>
              <Bubble step={step} lit={here} />
            </button>
          )
        })}
        {told && (
          <p className={css.tag} aria-hidden="true">
            {told.step.name && <b>{told.step.name}</b>}
            <span>{told.step.label}</span>
            <small>{told.step.top} {percent(told.step.p)}{told.step.id === thread.current ? ', you are here' : ', press to go back'}</small>
          </p>
        )}
      </div>
      <button className={css.open} onClick={() => dispatch({ type: 'panel', panel: 'versions' })} aria-pressed={s.panel === 'versions'}>Versions</button>
    </div></div>
  )
}
