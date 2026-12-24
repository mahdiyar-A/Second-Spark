import type { ReactNode } from 'react'
import type { Desk } from '../case/reducer'
import { useGame } from '../case/game'
import { Compare } from '../workshop/Compare'
import { Own } from '../workshop/Own'
import { Demos } from './Demos'
import css from './Hall.module.css'
import { Library } from './Library'

const DESKS: { id: Desk; label: string; title: string; line: string; art: ReactNode }[] = [
  {
    id: 'library', label: 'Find your board', title: 'Your board stopped working. Find out why.',
    line: 'Pick the board you have. See what every spot on it should read, type in what your meter shows, and find where they differ.',
    art: <><path d="M4 7h22v26H4z" fill="#0e5a45" /><path d="M9 12h8v8H9zM9 25h5M18 25h4" stroke="#edf0ea" /><circle cx="26" cy="24" r="8" fill="#dcebee" /><path d="M32 30l6 6" strokeWidth="3.6" /></>,
  },
  {
    id: 'own', label: 'Upload a board', title: 'Not in the drawer? Bring your own board.',
    line: 'With its design file, or with only the board in your hand. The bench works out what each spot should read.',
    art: <><path d="M9 4h15l8 8v24H9z" fill="#f4f6f2" /><path d="M24 4v8h8" /><path d="M14 18h6v6h-6zM20 21h7v9M17 24v6" stroke="#1b4a86" /></>,
  },
  {
    id: 'compare', label: 'Compare two boards', title: 'One works, one does not.',
    line: 'Read the same spot on both boards. Where they differ, the fault is close. No design file needed.',
    art: <><path d="M3 9h15v22H3z" fill="#1b4a86" /><path d="M22 9h15v22H22z" fill="#1b4a86" /><path d="M7 20l3 3 5-7" stroke="#8ff0b8" strokeWidth="2.6" /><path d="M26 16l7 8M33 16l-7 8" stroke="#ff9a85" strokeWidth="2.6" /></>,
  },
  {
    id: 'demos', label: 'Demos', title: 'No broken board at hand? Try a demo.',
    line: 'The boards are real designs. The fault on each is simulated, and you find it by measuring, just as you would on your own.',
    art: <><path d="M7 6h26v29H7z" fill="#c5d0d4" /><path d="M7 11h26" stroke="#c2321f" strokeWidth="2.6" /><path d="M12 17h16v13H12z" fill="#1b4a86" /><path d="M15 21h5v5h-5zM23 20h3M23 24h3" /></>,
  },
]

/** Where every visit starts: one job on the mat, and a drawer for each way in along its edge. The demos sit apart. */
export function Hall() {
  const { s, dispatch } = useGame()
  const { title, line } = DESKS.find((d) => d.id === s.desk)!
  return (
    <main className={css.scene} data-opening={s.opening || undefined}>
      <div className={css.top} key={s.desk} data-top>
        <header className={css.head}><h1>{title}</h1><p>{line}</p></header>
        <div className={css.work}>
          {s.desk === 'library' && <Library />}
          {s.desk === 'own' && <Own />}
          {s.desk === 'compare' && <Compare />}
          {s.desk === 'demos' && <Demos />}
        </div>
      </div>
      <nav className={css.drawers} aria-label="Ways to start">
        {DESKS.map((d) => (
          <button key={d.id} className={css.drawer} data-aside={d.id === 'demos' || undefined} aria-current={s.desk === d.id ? 'page' : undefined} disabled={s.opening} onClick={() => dispatch({ type: 'desk', desk: d.id })}>
            <span className={css.inside} aria-hidden="true"><i /><i /><i /></span>
            <span className={css.front}>
              <svg viewBox="0 0 40 40" aria-hidden="true"><g fill="none" stroke="#14212a" strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round">{d.art}</g></svg>
              <span className={css.dymo}>{d.label}</span>
              <i className={css.pull} aria-hidden="true" />
            </span>
          </button>
        ))}
      </nav>
    </main>
  )
}
