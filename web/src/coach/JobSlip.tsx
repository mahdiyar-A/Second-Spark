import { useEffect, useState, type FormEvent } from 'react'
import { api } from '../api/client'
import type { Parsed, Test, Value } from '../api/types'
import { useGame } from '../case/game'
import { nextMove } from '../case/next'
import { readEntry } from '../meter/entry'
import { Key, Plain, Tape } from '../ui/bits'
import { CoachNote } from './CoachNote'
import css from './JobSlip.module.css'

/** The one brightest thing on the bench: what to do now, why, and the button that does it. */
export function JobSlip() {
  const { s, dispatch, primary, undo } = useGame()
  const file = s.file!
  const move = nextMove(s)
  const others = file.tests.length - 1
  const practice = file.mode === 'practice'
  return (
    <section className={css.slip} data-kind={move.kind} data-tip-anchor="job" aria-label="What to do next">
      <Tape at="left" /><Tape at="right" />
      <div className={css.main}>
        <p className={css.flag}>{move.kind === 'keep' ? 'Reading' : move.kind === 'wait' ? 'Busy' : 'Next'}</p>
        <div className={css.words}>
          <h2 key={move.title}>{move.title}</h2>
          {move.kind === 'cover' && file.safety.warnings[0]
            ? <p className={css.warn}>{file.safety.warnings[0]}</p>
            : move.detail && <p><Plain text={move.detail} /></p>}
          {(move.kind === 'probe' || move.kind === 'enter') && move.test?.why && <p className={css.why}><b>Why this one:</b> {move.test.why}</p>}
        </div>
        <div className={css.act}>
          {move.button && <button className={css.push} onClick={primary}>{move.button}<Key>Enter</Key></button>}
          {move.kind === 'keep' && <button className={css.plain} onClick={() => void undo()}>Throw it away</button>}
          {(move.kind === 'probe' || move.kind === 'enter' || move.kind === 'cover') && others > 0 && (
            <button className={css.plain} onClick={() => dispatch({ type: 'panel', panel: 'tests' })}>{others === 1 ? '1 other test' : `${others} other tests`}</button>
          )}
          {move.kind === 'enter' && (
            <>
              <button className={css.plain} onClick={() => dispatch({ type: 'panel', panel: 'theory' })}>Test my theory</button>
              <button className={css.plain} onClick={() => dispatch({ type: 'panel', panel: 'ask' })}>Ask the coach</button>
            </>
          )}
        </div>
      </div>
      {move.kind === 'enter' && move.test && <Entry key={move.test.id} test={move.test} />}
      {!(move.kind === 'enter' && !practice) && <CoachNote />}
    </section>
  )
}

/** Repair mode: the person reads their own meter and says what it shows. */
function Entry({ test }: { test: Test }) {
  const { s, log, dispatch } = useGame()
  const [text, setText] = useState('')
  const [problem, setProblem] = useState('')
  const [heard, setHeard] = useState<Extract<Parsed, { ok: true }> | null>(null)
  const [asking, setAsking] = useState(false)
  useEffect(() => dispatch({ type: 'guide', test }), [test, dispatch])
  const send = (id: string, value: Value) => void log(id, value)
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const typed = readEntry(text, test.unit)
    if (typed !== undefined) return send(test.id, typed)
    if (!text.trim()) return setProblem(`Type the number on your meter, for example ${test.unit === 'V' ? '3.28' : '4.7k'}. Type OL if it shows OL.`)
    setAsking(true)
    setProblem('')
    try {
      // Words alone may not say which test they are about, so the one on the slip is the second guess.
      let got = await api.parse(s.file!.id, text)
      if (!got.ok) got = await api.parse(s.file!.id, `${test.label} ${text}`)
      if (got.ok) setHeard(got)
      else setProblem(got.problem)
    } catch {
      setProblem('That could not be read. Type just the number.')
    }
    setAsking(false)
  }
  if (heard) {
    return (
      <div className={css.entry} role="group" aria-label="Check what was understood">
        <p>Read as <b>{heard.label}: {heard.display}</b>. Is that right?</p>
        <button className={css.push} autoFocus onClick={() => send(heard.test_id, heard.value)}>Yes, keep it</button>
        <button className={css.plain} onClick={() => setHeard(null)}>No, change it</button>
      </div>
    )
  }
  if (test.input === 'choice') {
    return (
      <div className={css.entry} role="group" aria-label="What did you see?">
        <p>What did you see?</p>
        {test.choices.map((c) => <button key={c.value} className={css.choice} onClick={() => send(test.id, c.value)}>{c.label}</button>)}
      </div>
    )
  }
  return (
    <form className={css.entry} onSubmit={(e) => void submit(e)}>
      <label htmlFor="reading">Your meter shows</label>
      <span className={css.field}>
        <input id="reading" data-main-input value={text} onChange={(e) => setText(e.target.value)} autoComplete="off" placeholder={test.unit === 'V' ? '3.28' : '4.7k'} aria-describedby="reading-help" />
        <i>{test.unit}</i>
      </span>
      <button className={css.push} disabled={asking}>{asking ? 'Reading it' : 'Keep this reading'}</button>
      <button type="button" className={css.choice} onClick={() => send(test.id, null)}>It shows OL</button>
      <p id="reading-help" role={problem ? 'alert' : undefined} data-bad={problem ? true : undefined}>{problem || `Healthy is ${test.healthy}. Your own words work too.`}</p>
    </form>
  )
}
