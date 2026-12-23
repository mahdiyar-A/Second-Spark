import { useState } from 'react'
import { useGame } from '../case/game'
import css from './JobSlip.module.css'

/** The coach's strip. It always says who wrote it, and shows anything the checker struck out. */
export function CoachNote() {
  const { s, dispatch } = useGame()
  const coach = s.coach ?? s.file!.coach
  const { why } = s.file!.next[0] ?? { why: '' }
  const by = coach.source === 'rule-based' ? 'written by fixed rules' : `written by ${coach.source}, then checked`
  // The rule-based note can repeat the reason printed just above it; saying it twice helps nobody.
  const text = coach.text === why ? 'I only speak from your readings. Anything they do not back up is struck out before you see it as advice.' : coach.text
  const [open, setOpen] = useState('')
  return (
    <div className={css.coach} data-open={open === text || undefined}>
      <span className={css.label}>Coach</span>
      <p className={css.said}>{text} <small>{by}</small></p>
      <button className={`${css.plain} ${css.more}`} onClick={() => setOpen(text)}>Read it all</button>
      <span className={css.asks}>
        {!s.file!.closed_at && <button className={css.plain} onClick={() => dispatch({ type: 'panel', panel: 'theory' })}>Test my theory</button>}
        <button className={css.plain} onClick={() => dispatch({ type: 'panel', panel: 'ask' })}>Ask</button>
        <button className={css.plain} onClick={() => dispatch({ type: 'panel', panel: 'fool' })}>Test its checker</button>
      </span>
      {coach.blocked.map((b) => (
        <p key={b.text} className={css.struck}><s>{b.text}</s> <em>Rejected</em> {b.reasons.join(' ')}</p>
      ))}
    </div>
  )
}
