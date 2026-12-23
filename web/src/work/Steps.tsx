import { useEffect, useRef, useState } from 'react'
import { Bubble, threadPath } from '../versions/Beads'
import beads from '../versions/Beads.module.css'
import { glimpse, layout, type Step } from '../versions/tree'
import sheet from '../versions/Versions.module.css'
import { Close, Tape } from '../ui/bits'
import { workAt } from './saved'
import css from './Steps.module.css'
import type { Bench } from './useWork'

const GAP = 25
const DROP = 27
const some = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`
const count = (step: Step) => some(workAt(step).readings.length, 'reading')

/** The last few steps, as beads on a short thread. */
export function Beads({ bench, open, onOpen }: { bench: Bench; open: boolean; onOpen: () => void }) {
  const { thread, goTo } = bench
  const [over, setOver] = useState<string | null>(null)
  if (!thread) return null
  const cells = glimpse(layout(thread).cells, thread.current, 5, 2)
  const [cols, rows] = [Math.max(...cells.map((c) => c.col)) + 1, Math.max(...cells.map((c) => c.row)) + 1]
  const told = cells.find((c) => c.step.id === over)?.step
  return (
    <div className={css.corner} role="group" aria-label="Saved steps">
      <div className={beads.string} style={{ width: cols * GAP, height: rows * DROP }}>
        <svg aria-hidden="true" width={cols * GAP} height={rows * DROP}><path d={threadPath(cells, GAP, DROP, 12)} /></svg>
        {cells.map(({ step, col, row }) => {
          const here = step.id === thread.current
          return (
            <button key={step.id} className={beads.bead} style={{ left: col * GAP, top: row * DROP }} aria-current={here || undefined} aria-label={`${here ? 'You are here' : 'Go back to'}: ${step.name ? `${step.name}, ` : ''}${step.label}`}
              onPointerEnter={() => setOver(step.id)} onPointerLeave={() => setOver(null)} onFocus={() => setOver(step.id)} onBlur={() => setOver(null)} onClick={() => { if (!here) goTo(step) }}>
              <Bubble step={step} lit={here} />
            </button>
          )
        })}
        {told && <p className={`${beads.tag} ${css.told}`} aria-hidden="true">{told.name && <b>{told.name}</b>}<span>{told.label}</span><small>{count(told)}{told.id === thread.current ? ', you are here' : ', press to go back'}</small></p>}
      </div>
      <button className={beads.open} onClick={onOpen} aria-pressed={open}>Versions</button>
    </div>
  )
}

/** The whole thread, with what can be done to one step. */
export function StepsSheet({ bench, onClose }: { bench: Bench; onClose: () => void }) {
  const { thread, goTo, branch, call, save } = bench
  const box = useRef<HTMLElement>(null)
  const [pick, setPick] = useState(thread?.current ?? '')
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null
    box.current?.focus({ preventScroll: true })
    return () => { if (before?.isConnected) before.focus({ preventScroll: true }) }
  }, [])
  if (!thread) return null
  const { cells, rows, cols } = layout(thread)
  const step = thread.steps.find((q) => q.id === pick) ?? thread.steps.find((q) => q.id === thread.current)!
  const here = step.id === thread.current
  const [gap, drop, r] = [44, 58, 17]
  const kept = workAt(step)
  return (
    <section ref={box} className={css.sheet} role="dialog" aria-label="Versions" tabIndex={-1}>
      <Tape at="top" />
      <Close onClick={onClose} label="Put the versions away" />
      <h2>Versions</h2>
      <p>Every reading, note and symptom you keep is a bead. Go back to any of them. What you change from there starts a branch, and nothing is lost.</p>
      <div className={`${sheet.map} ${css.map}`}>
        <div style={{ width: cols * gap + 24, height: rows * drop + 6 }}>
          <svg aria-hidden="true"><path d={threadPath(cells, gap, drop, r)} transform="translate(0 18)" /></svg>
          {cells.map(({ step: q, col, row }) => (
            <span key={q.id}>
              {q.name && <span className={sheet.name} data-on={q.id === step.id || undefined} style={{ left: col * gap, top: row * drop - 4 }}>{q.name}</span>}
              <button className={sheet.bead} style={{ left: col * gap, top: row * drop + 18 }} data-picked={q.id === step.id || undefined} aria-pressed={q.id === step.id}
                aria-label={`${q.name ? `${q.name}, ` : ''}${q.label}, ${count(q)}${q.id === thread.current ? ', you are here' : ''}`} onClick={() => setPick(q.id)}><Bubble step={q} lit={q.id === thread.current} /></button>
            </span>
          ))}
        </div>
      </div>
      <div className={sheet.slip}>
        <div className={sheet.told}><h3>{step.label}</h3><p>{[count(step), some(kept.symptoms.length, 'symptom'), some(kept.notes.length, 'note'), some(kept.questions.length, 'question')].join(', ')}. <small>{new Date(step.at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}</small></p></div>
        {here && <span className={sheet.here}>You are here</span>}
        <div className={sheet.acts}>
          {!here && <button className={sheet.main} onClick={() => goTo(step)}>Make this the current one</button>}
          <button className={sheet.side} onClick={() => { branch(step); setPick('') }}>Duplicate as a branch</button>
          <button className={sheet.side} onClick={() => save(step)}>Export this one</button>
        </div>
        <label className={sheet.rename}>Name<input key={step.id} defaultValue={step.name ?? ''} maxLength={40} placeholder="Before the new regulator" onBlur={(e) => { if (e.target.value.trim() && e.target.value !== step.name) call(step, e.target.value) }} onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur() }} /></label>
      </div>
      <p className={css.fine}>Kept in this browser only.</p>
    </section>
  )
}
