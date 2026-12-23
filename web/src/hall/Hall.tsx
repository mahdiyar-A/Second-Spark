import { useState, type ReactNode } from 'react'
import type { Desk } from '../case/reducer'
import { useGame } from '../case/game'
import { RepairForm } from '../intake/RepairForm'
import { Tray } from '../intake/Intake'
import { Compare } from '../workshop/Compare'
import { Own } from '../workshop/Own'
import css from './Hall.module.css'

const COUNT = ['No', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten']

const DESKS: { id: Desk; label: string; art: ReactNode }[] = [
  { id: 'practice', label: 'Solve a case', art: <><path d="M7 6h26v29H7z" fill="#c5d0d4" /><path d="M7 11h26" stroke="#c2321f" strokeWidth="2.6" /><path d="M12 17h16v13H12z" fill="#1b4a86" /><path d="M15 21h5v5h-5zM23 20h3M23 24h3" /></> },
  { id: 'break', label: 'Break a board', art: <><path d="M5 9h30v22H5z" fill="#0e5a45" /><path d="M21 8l-4 7 6 4-5 6 3 7" stroke="#f4f6f2" strokeWidth="2.6" /><path d="M9 14h5v6H9zM27 20h5v6h-5z" fill="#262c30" /></> },
  { id: 'repair', label: 'Fix a real board', art: <><path d="M35 5L21 19" stroke="#dfe6e7" strokeWidth="3.4" /><path d="M22 14l5 5-9 11-7-7z" fill="#c2321f" /><path d="M12 26c-6 1-2 8-8 9" strokeWidth="2.4" /></> },
  { id: 'own', label: 'Bring your own board', art: <><path d="M9 4h15l8 8v24H9z" fill="#f4f6f2" /><path d="M24 4v8h8" /><path d="M14 18h6v6h-6zM20 21h7v9M17 24v6" stroke="#1b4a86" /></> },
  { id: 'compare', label: 'Compare two boards', art: <><path d="M3 9h15v22H3z" fill="#1b4a86" /><path d="M22 9h15v22H22z" fill="#1b4a86" /><path d="M7 20l3 3 5-7" stroke="#8ff0b8" strokeWidth="2.6" /><path d="M26 16l7 8M33 16l-7 8" stroke="#ff9a85" strokeWidth="2.6" /></> },
]

/** Where every visit starts: one job on the mat, and a drawer for each kind of job along its edge. */
export function Hall() {
  const { s, dispatch } = useGame()
  const [mine, setMine] = useState<string | null>(null) // the own board to start the repair form with
  const count = s.boards.length - s.own.length
  const words: Record<Desk, [string, string]> = {
    practice: [`${COUNT[count] ?? count} boards came in dead.`, 'Open a bag, take a few readings, find the part that failed. Real designs, simulated faults.'],
    break: ['Break a board on purpose.', 'Pick a healthy one, damage a part, and watch the readings change. It is simulated, so nothing gets hurt.'],
    repair: ['What is on your bench?', 'Say which board you have and what it does. You will be told where to put the probes, one step at a time.'],
    own: ['Bring your own board.', 'Hand in its design file once. Then you can practise on it, break it, or fix the real one.'],
    compare: ['One works, one does not.', 'Read the same spot on both boards. Where they differ, the fault is close. No design file needed.'],
  }
  const [title, line] = words[s.desk]
  const go = (desk: Desk) => { setMine(null); dispatch({ type: 'desk', desk }) }
  return (
    <main className={css.scene} data-opening={s.opening || undefined}>
      <div className={css.top} key={s.desk} data-top>
        <header className={css.head}><h1>{title}</h1><p>{line}</p></header>
        <div className={css.work}>
          {(s.desk === 'practice' || s.desk === 'break') && <Tray desk={s.desk} />}
          {s.desk === 'repair' && <RepairForm first={mine} />}
          {s.desk === 'own' && <Own onFix={(id) => { setMine(id); dispatch({ type: 'desk', desk: 'repair' }) }} />}
          {s.desk === 'compare' && <Compare />}
        </div>
      </div>
      <nav className={css.drawers} aria-label="What do you want to do?">
        {DESKS.map((d) => (
          <button key={d.id} className={css.drawer} aria-current={s.desk === d.id ? 'page' : undefined} disabled={s.opening} onClick={() => go(d.id)}>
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
