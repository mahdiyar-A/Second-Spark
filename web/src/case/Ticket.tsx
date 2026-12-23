import { useGame } from './game'
import css from './Ticket.module.css'

/** The customer's job ticket, still on its string. */
export function Ticket() {
  const { s } = useGame()
  const file = s.file!
  return (
    <section className={css.ticket} aria-label="Job ticket">
      <i className={css.eye} aria-hidden="true" />
      <p className={css.no}><b>{file.number}</b><span>{s.board?.name}</span></p>
      <p className={css.say}>{file.complaint}</p>
    </section>
  )
}
