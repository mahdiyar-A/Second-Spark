import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import type { Debrief } from '../api/types'
import { writtenBy } from '../partner/talk'
import { useGame } from './game'
import { Close, Key, Plain } from '../ui/bits'
import { BoardPicture } from '../board/BoardArt'
import { clueReading } from '../clues/Slips'
import css from './CaseFile.module.css'

/** How well each reading was chosen, once the case is closed. The file is complete without it. */
function useDebrief(id: string) {
  const [got, setGot] = useState<{ id: string; look: Debrief } | null>(null)
  useEffect(() => {
    let here = true
    api.debrief(id).then((look) => { if (here) setGot({ id, look }) }, () => undefined)
    return () => { here = false }
  }, [id])
  return got?.id === id ? got.look : null
}

const GRADES = { sharp: 'Told a lot', fine: 'Told some', slow: 'Told little' }

/** One printable sheet with the whole case on it. */
export function CaseFile() {
  const { s, dispatch, leave } = useGame()
  const box = useRef<HTMLElement>(null)
  const file = s.file!
  const board = s.board!
  const end = file.outcome!
  useEffect(() => { box.current?.focus({ preventScroll: true }) }, [])
  const look = useDebrief(file.id)
  const truth = end.truth
  const headline = end.correct
    ? `${truth?.label ?? file.verdict.label}. That is what your readings showed.`
    : truth && !end.accepted && truth.part && truth.part === file.verdict.part ? `The readings were right. ${truth.label}.`
    : truth ? (end.accepted ? `It was not ${file.verdict.part}. ${truth.label}.` : `${truth.label}.`)
      : end.accepted ? `${file.verdict.label}.` : 'Closed without an answer.'
  const known = truth && file.suspects.find((q) => q.part === truth.part)
  const passed = Boolean(truth?.part && !end.accepted && truth.part === file.verdict.part)
  const unknowable = Boolean(truth && !known && !end.accepted)
  const stamp = end.correct ? 'Fault found' : end.accepted && !file.simulated ? 'Confirmed' : passed ? 'Not signed' : unknowable ? 'Left open' : 'Not found'
  const told = !end.correct && truth ? known?.evidence.length === 0 || known === undefined : false
  const better = !end.correct && truth ? file.next[0] ?? file.tests[0] : undefined
  const plan = end.planner_tests
  const pace = plan === null ? null : end.tests_used < plan ? `The bench's own plan would have taken ${plan}.` : end.tests_used === plan ? 'As many as the bench\'s own plan.' : `The bench's own plan would have taken ${plan}.`
  const coach = !look && s.coach && s.coach.text !== end.lesson ? s.coach : null
  return (
    <div className={css.wrap} data-quiet={!(end.correct || unknowable) || undefined}>
      <article ref={box} className={css.sheet} tabIndex={-1} role="dialog" aria-modal="true" aria-label="Case file" data-print>
        <Close onClick={() => dispatch({ type: 'ending', ending: null })} label="Back to the bench" />
        <header>
          <div>
            <p className={css.no}><b>{file.number}</b> {board.name}{file.simulated && <span>simulated fault</span>}</p>
            <h2>{headline}</h2>
            <p className={css.said}>{file.complaint}</p>
          </div>
          <p className={css.stamp} data-ok={end.correct || unknowable || undefined}>{stamp}</p>
        </header>
        <div className={css.cols}>
          <figure><BoardPicture board={board} title={`Drawing of ${board.name}`} mark={truth?.part ?? file.verdict.part} />
            {truth?.part && <figcaption>{truth.part} at fault</figcaption>}
          </figure>
          <div>
            <h3>Readings taken: {end.tests_used}</h3>
            {pace && <p className={css.pace}>{pace}</p>}
            <ol>
              {file.clues.map((c) => {
                const step = look?.steps.find((q) => q.clue_id === c.id)
                return (
                  <li key={c.id} data-bad={!c.ok || undefined}>
                    <span>{c.label}</span><b>{clueReading(c)}</b>
                    <i>{c.ok ? 'healthy' : `healthy: ${c.healthy}`}</i>
                    {step && <em data-grade={step.grade}>{GRADES[step.grade]}</em>}
                    {step && step.grade !== 'sharp' && step.best !== step.label && <small>Better at that moment: {step.best}</small>}
                  </li>
                )
              })}
            </ol>
            {!file.clues.length && <p>None were taken.</p>}
            {file.fix && (
              <>
                <h3 className={css.swap}>{file.fix.part} was swapped, then measured again</h3>
                <table className={css.before}>
                  <thead><tr><th>Reading</th><th>Before</th><th>After</th></tr></thead>
                  <tbody>{file.fix.rows.map((r) => <tr key={r.test_id} data-bad={r.ok === false || undefined}><td>{r.label}</td><td>{clueReading({ display: r.before })}</td><td>{r.after === null ? 'not measured' : clueReading({ display: r.after })}</td></tr>)}</tbody>
                </table>
              </>
            )}
          </div>
        </div>
        <section className={css.lesson}>
          <h3>What to remember</h3>
          <p><Plain text={end.lesson} /></p>
          {coach && <p>{coach.text} <small>({writtenBy(coach.source)})</small></p>}
          {unknowable && <p>No meter reading on this bench can show this fault. Leaving the case open was the right call.</p>}
          {told && !unknowable && <p>None of the readings above touched {truth?.part ?? 'the real cause'} directly.</p>}
          {better && !unknowable && !passed && <p>The next useful reading would have been: <b>{better.label}</b></p>}
        </section>
        {look?.text && (
          <section className={css.lesson}>
            <h3>Which readings helped most</h3>
            <p>{look.text} <small>({writtenBy(look.source)})</small></p>
          </section>
        )}
        <footer>
          <button className={css.main} onClick={leave}>Back to the boards<Key>Enter</Key></button>
          <button className={css.plain} onClick={() => print()}>Print this sheet</button>
          <button className={css.plain} onClick={() => dispatch({ type: 'ending', ending: null })}>Look at the bench again</button>
        </footer>
        <p className={css.credit}>Board design: {board.source.author}, {board.source.licence}. <a href={board.source.url} target="_blank" rel="noreferrer">Source files</a>. {board.source.built}</p>
      </article>
    </div>
  )
}
