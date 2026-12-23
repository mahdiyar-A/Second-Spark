import { useGame } from './game'
import css from './Ticket.module.css'

/** The customer's job ticket, still on its string. */
export function Ticket() {
  const { s, dispatch } = useGame()
  const file = s.file!
  return (
    <section className={css.ticket} aria-label="Job ticket" data-worn={file.clues.length > 0 || undefined}>
      <i className={css.eye} aria-hidden="true" />
      <p className={css.no}><b>{file.number}</b><span>{s.board?.name}</span></p>
      <p className={css.say}>{file.complaint}</p>
      {s.brief && !file.clues.length && <p className={css.brief}>{s.brief}</p>}
      {file.simulated && !file.closed_at && (
        <button className={css.ask} onClick={() => dispatch({ type: 'panel', panel: 'owner' })} aria-pressed={s.panel === 'owner'}>
          <svg viewBox="0 0 22 20" aria-hidden="true"><path d="M3 3h16v10.500H10L5.500 17.500V13.500H3z" /><path d="M7 7h8M7 10h5" /></svg><span>Ask them something</span>
        </button>
      )}
    </section>
  )
}
