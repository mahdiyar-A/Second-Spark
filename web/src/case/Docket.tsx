import { useEffect, useRef, useState } from 'react'
import { useGame } from './game'
import { keyOf, percent } from './reducer'
import { Close, Key, Plain, Tape } from '../ui/bits'
import { Figure } from '../suspects/Figure'
import { clueReading } from '../clues/Slips'
import css from './Docket.module.css'

/** The verdict slides in as a docket: the finding, what supports it, what was ruled out, and the person's decision. */
export function Docket() {
  const { s, dispatch, decide, swap } = useGame()
  const [refusing, setRefusing] = useState(false)
  const [note, setNote] = useState('')
  const box = useRef<HTMLElement>(null)
  const file = s.file!
  const { verdict: v } = file
  const solved = v.state === 'solved'
  const who = file.suspects.find((q) => q.part === v.part)
  useEffect(() => { box.current?.focus({ preventScroll: true }) }, [])
  const support = who
    ? [...who.evidence].filter((e) => e.bits > 0.05).sort((a, b) => b.bits - a.bits).slice(0, 4).map((e) => ({ id: e.clue_id, label: e.label, display: e.display }))
    : file.clues.slice(-4)
  const out = file.suspects.filter((q) => q.word === 'cleared' && q.part)
  const back = () => dispatch({ type: 'ending', ending: null })
  return (
    <div className={css.wrap}>
      <section ref={box} className={css.docket} role="dialog" aria-modal="true" aria-label={solved ? 'Result' : 'Findings'} tabIndex={-1}
        onKeyDown={(e) => {
          if (e.key !== 'Enter' || refusing || (e.target as Element).closest('button, textarea')) return
          e.preventDefault()
          e.stopPropagation()
          void (solved ? swap(v.part!) : decide(false))
        }}>
        <Tape at="left" /><Tape at="right" />
        <Close onClick={back} label="Back to the bench" />
        <p className={css.kind}>{solved ? 'Result' : 'Findings'} <b>{file.number}</b></p>
        <header>
          {who && <Figure kind={who.kind} value={who.value} name={keyOf(who.part)} />}
          <div>
            <h2>{solved ? v.label : 'No single cause yet'}</h2>
            <p>{solved ? <><b>{percent(v.p)}</b> likely after {file.clues.length} {file.clues.length === 1 ? 'reading' : 'readings'}.</> : <Plain text={v.reason} />}</p>
          </div>
        </header>
        {solved && <p className={css.reason}><Plain text={v.reason} /> The proof is a swap: fit a new {v.part}, then take the bad readings again.</p>}
        <div className={css.cols}>
          <div>
            <h3>{solved ? 'Readings behind it' : 'What was measured'}</h3>
            <ul>{support.map((c) => <li key={c.id}><span>{c.label}</span><b>{clueReading(c)}</b></li>)}</ul>
          </div>
          <div>
            <h3>{solved ? 'Ruled out' : 'Still possible'}</h3>
            <p className={css.refs}>
              {(solved ? out.map((q) => q.part!) : v.remaining.length ? v.remaining : ['Something not on this list']).map((r) => <span key={r} data-out={solved || undefined}>{r}</span>)}
              {solved && !out.length && 'Nothing completely.'}
            </p>
          </div>
        </div>
        {refusing ? (
          <div className={css.refuse}>
            <label htmlFor="why">What do you think it is? <small>Optional. It goes in the case file.</small></label>
            <textarea id="why" autoFocus rows={2} maxLength={400} value={note} onChange={(e) => setNote(e.target.value)} />
            <button className={css.main} onClick={() => void decide(false, note.trim() || undefined)}>Disagree and close the case</button>
            <button className={css.plain} onClick={() => setRefusing(false)}>Go back</button>
          </div>
        ) : solved ? (
          <div className={css.acts}>
            <button className={css.main} onClick={() => void swap(v.part!)}>Swap {v.part} and measure again<Key>Enter</Key></button>
            <button className={css.plain} onClick={() => void decide(true)}>Confirm without a swap</button>
            <button className={css.plain} onClick={() => setRefusing(true)}>I disagree</button>
          </div>
        ) : (
          <div className={css.acts}>
            <button className={css.main} onClick={() => void decide(false)}>{file.simulated ? 'Close it and show the real fault' : 'Close it without an answer'}<Key>Enter</Key></button>
            <button className={css.plain} onClick={back}>Back to the bench</button>
          </div>
        )}
      </section>
    </div>
  )
}
