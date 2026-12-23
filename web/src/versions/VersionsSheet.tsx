import { useEffect, useRef, useState, type ChangeEvent } from 'react'
import { useGame } from '../case/game'
import { percent } from '../case/reducer'
import { Sheet } from '../ui/Sheet'
import { Bubble, threadPath } from './Beads'
import { FIRST, layout, type Step } from './tree'
import { useSteps, useThread } from './versions'
import css from './Versions.module.css'

const GAP = 52
const DROP = 62
const TOP = 24 // room for the branch name over each row

const clock = (at: string) => new Date(at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })

/** Every saved step of this case, with its branches, and what can be done with one of them. */
export function VersionsSheet() {
  const { dispatch } = useGame()
  const thread = useThread()
  const { goTo, branch, call, save, bring } = useSteps()
  const [picked, setPicked] = useState<string | null>(null)
  const [problem, setProblem] = useState('')
  const pick = useRef<HTMLInputElement>(null)
  const map = useRef<HTMLDivElement>(null)
  const current = thread?.current
  useEffect(() => {
    map.current?.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest', inline: 'center' })
  }, [current])
  const read = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setProblem(file.size > 6_000_000 ? 'That file is too large to be a saved version.' : await bring(await file.text()))
  }
  const door = (
    <>
      <input ref={pick} type="file" accept=".json,application/json" hidden onChange={(e) => void read(e)} />
      <button className={css.plain} onClick={() => pick.current?.click()}>Bring in a saved version</button>
      {problem && <p className={css.bad} role="alert">{problem}</p>}
    </>
  )
  if (!thread) return <Sheet title="Versions" kind="versions"><p>No step is saved yet. The first one is made as soon as the case opens.</p>{door}</Sheet>

  const { cells, rows, cols } = layout(thread)
  const chosen = thread.steps.find((q) => q.id === picked) ?? thread.steps.find((q) => q.id === current)!
  const here = chosen.id === current
  const heads = new Map<number, Step>()
  for (const c of cells) if (!heads.has(c.row)) heads.set(c.row, c.step)
  const row = cells.find((c) => c.step === chosen)!.row
  const head = heads.get(row)!
  const back = (step: Step) => { dispatch({ type: 'panel', panel: null }); void goTo(step) }
  return (
    <Sheet title="Versions" kind="versions">
      <p className={css.lead}>Every step is saved for you. Pick a bubble to go back to it. Your next change from there starts a branch, and nothing is lost.</p>
      <div className={css.map} ref={map}>
        <div style={{ width: cols * GAP + 90, height: rows * DROP + 14 }}>
          <svg aria-hidden="true"><g transform={`translate(0 ${TOP})`}><path d={threadPath(cells, GAP, DROP, 17)} /></g></svg>
          {[...heads].map(([n, step]) => <span key={n} className={css.name} data-on={n === row || undefined} style={{ left: cells.find((c) => c.step === step)!.col * GAP, top: n * DROP }}>{step.name ?? FIRST}</span>)}
          {cells.map(({ step, col, row: y }) => (
            <button key={step.id} className={css.bead} style={{ left: col * GAP, top: y * DROP + TOP }} data-picked={step === chosen || undefined}
              aria-pressed={step === chosen} aria-current={step.id === current || undefined} aria-label={`${step.name ? `${step.name}, ` : ''}${step.label}${step.id === current ? ', you are here' : ''}`}
              onClick={() => setPicked(step.id)} onDoubleClick={() => { if (step.id !== current) back(step) }}>
              <Bubble step={step} lit={step.id === current} />
            </button>
          ))}
        </div>
      </div>
      <section className={css.slip} aria-label="The chosen step" aria-live="polite">
        <div className={css.told}>
          <h3>{chosen.label}</h3>
          <p>{chosen.clues} {chosen.clues === 1 ? 'reading' : 'readings'}, {chosen.top} leads with {percent(chosen.p)}. <small>Saved at {clock(chosen.at)}</small></p>
        </div>
        {here && <span className={css.here}>You are here</span>}
        <div className={css.acts}>
          {here
            ? <button className={css.main} onClick={() => dispatch({ type: 'panel', panel: null })}>Carry on from here</button>
            : <button className={css.main} onClick={() => back(chosen)}>Go back here and make it current</button>}
          <button className={css.side} onClick={() => void branch(chosen).then(() => { setPicked(null) })}>Duplicate</button>
          <button className={css.side} onClick={() => void save(chosen)}>Export</button>
        </div>
        <label className={css.rename}>Name of this branch
          <input key={head.id + (head.name ?? '')} defaultValue={head.name ?? FIRST} maxLength={40}
            onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur() }} onBlur={(e) => { if (e.target.value.trim() !== (head.name ?? FIRST)) call(head, e.target.value) }} />
        </label>
      </section>
      <div className={css.foot}>{door}<small>Kept in this browser. Export one to keep it as a file.</small></div>
    </Sheet>
  )
}
