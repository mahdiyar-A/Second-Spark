import { useEffect, useRef } from 'react'
import { useGame } from './game'
import { Close, Key, Plain } from '../ui/bits'
import { BoardPicture } from '../board/BoardArt'
import { clueReading } from '../clues/Slips'
import css from './CaseFile.module.css'

/** One printable sheet with the whole case on it. */
export function CaseFile() {
  const { s, dispatch, leave } = useGame()
  const box = useRef<HTMLElement>(null)
  const file = s.file!
  const board = s.board!
  const end = file.outcome!
  useEffect(() => { box.current?.focus({ preventScroll: true }) }, [])
  const truth = end.truth
  const headline = end.correct
    ? `${truth?.label ?? file.verdict.label}. You found it.`
    : truth && !end.accepted && truth.part && truth.part === file.verdict.part ? `The readings were right. ${truth.label}.`
    : truth ? (end.accepted ? `It was not ${file.verdict.part}. ${truth.label}.` : `${truth.label}.`)
      : end.accepted ? `${file.verdict.label}.` : 'Closed without a verdict.'
  const known = truth && file.suspects.find((q) => q.part === truth.part)
  const passed = Boolean(truth?.part && !end.accepted && truth.part === file.verdict.part)
  const unknowable = Boolean(truth && !known && !end.accepted)
  const stamp = end.correct ? 'Solved' : end.accepted && !file.simulated ? 'Confirmed' : passed ? 'Not signed' : unknowable ? 'Left open' : 'Not solved'
  const told = !end.correct && truth ? known?.evidence.length === 0 || known === undefined : false
  const better = !end.correct && truth ? file.next[0] ?? file.tests[0] : undefined
  const plan = end.planner_tests
  const pace = plan === null ? null : end.tests_used < plan ? `${plan - end.tests_used} fewer than the bench planner needed.` : end.tests_used === plan ? 'The same number the bench planner needed.' : `The bench planner did it in ${plan}.`
  const coach = s.coach && s.coach.text !== end.lesson ? s.coach : null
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
            <ol>{file.clues.map((c) => <li key={c.id} data-bad={!c.ok || undefined}><span>{c.label}</span><b>{clueReading(c)}</b><i>{c.ok ? 'healthy' : `healthy: ${c.healthy}`}</i></li>)}</ol>
            {!file.clues.length && <p>None were taken.</p>}
          </div>
        </div>
        <section className={css.lesson}>
          <h3>What this one teaches</h3>
          <p><Plain text={end.lesson} /></p>
          {coach && <p>{coach.text} <small>({coach.source === 'rule-based' ? 'written by fixed rules' : `written by ${coach.source}, then checked`})</small></p>}
          {unknowable && <p>No meter reading on this bench can show this fault. Leaving the case open was the right call.</p>}
          {told && !unknowable && <p>None of the readings above touched {truth?.part ?? 'the real cause'} directly.</p>}
          {better && !unknowable && !passed && <p>The next useful test would have been: <b>{better.label}</b></p>}
        </section>
        <footer>
          <button className={css.main} onClick={leave}>Next case<Key>Enter</Key></button>
          <button className={css.plain} onClick={() => print()}>Print this sheet</button>
          <button className={css.plain} onClick={() => dispatch({ type: 'ending', ending: null })}>Look at the bench again</button>
        </footer>
        <p className={css.credit}>Board design: {board.source.author}, {board.source.licence}. <a href={board.source.url} target="_blank" rel="noreferrer">Source files</a>. {board.source.built}</p>
      </article>
    </div>
  )
}
