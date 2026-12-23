import { useEffect, useRef } from 'react'
import type { Evidence } from '../api/types'
import { showReading } from '../case/next'
import { useGame } from '../case/game'
import { keyOf, percent } from '../case/reducer'
import { Close, Plain, Tape } from '../ui/bits'
import { Figure } from './Figure'
import css from './Dossier.module.css'

const strength = (bits: number) => (Math.abs(bits) >= 2.5 ? 'strongly' : Math.abs(bits) >= 0.8 ? 'clearly' : 'slightly')

export function Dossier() {
  const { s, dispatch, swap } = useGame()
  const box = useRef<HTMLElement>(null)
  const file = s.file!
  const q = file.suspects.find((x) => keyOf(x.part) === s.suspect)
  const { suspect } = s
  useEffect(() => { box.current?.focus({ preventScroll: true }) }, [suspect])
  if (!q) return null
  const order = (e: Evidence) => file.clues.findIndex((c) => c.id === e.clue_id) + 1
  const told = q.evidence.filter((e) => Math.abs(e.bits) >= 0.05)
  const guilty = told.filter((e) => e.bits > 0).sort((a, b) => b.bits - a.bits)
  const clear = told.filter((e) => e.bits < 0).sort((a, b) => a.bits - b.bits)
  const weight = told.reduce((sum, e) => sum + e.bits, 0)
  const name = q.part ?? 'Something not on this list'
  return (
    <aside ref={box} className={css.sheet} tabIndex={-1} aria-label={`The case against ${name}`}>
      <Tape at="top" />
      <Close onClick={() => dispatch({ type: 'suspect', key: null })} label="Put this sheet away" />
      <header>
        <Figure kind={q.kind} value={q.value} name={keyOf(q.part)} />
        <div><h2>{name}</h2><p>{q.value && <code>{q.value}</code>} <b>{percent(q.p)}</b>, {q.word}</p></div>
      </header>
      <p className={css.job}><Plain text={q.part ? q.job : 'The real cause may be something these tests cannot see: a cracked track, a fault that comes and goes, or the cable. It stays in the line-up so the bench never claims more than it knows.'} /></p>
      <Balance tilt={Math.max(-9, Math.min(9, weight * -2.2))} left={guilty.map(order)} right={clear.map(order)} />
      <div className={css.sides}>
        <Side title="Points at it" list={guilty} order={order} empty={file.clues.length ? 'No reading so far.' : 'No readings yet.'} />
        <Side title="Clears it" list={clear} order={order} empty={file.clues.length ? 'No reading so far.' : 'No readings yet.'} />
      </div>
      {q.modes.length > 0 && (
        <div className={css.modes}>
          <h3>How it could have failed</h3>
          <ul>{q.modes.slice(0, 4).map((m) => <li key={m.mode}><span>{m.label}</span><i style={{ width: `${Math.max(2, m.p * 100)}%` }} /><b>{percent(m.p)}</b></li>)}</ul>
        </div>
      )}
      {q.part && !file.closed_at && s.step === 'ready' && (
        <div className={css.swap}>
          <button onClick={() => void swap(q.part!)}>Swap {q.part} and see</button>
          <p>{file.simulated ? 'Free here. On a real board, a wrong swap costs you a part.' : 'A wrong swap costs you a part, so be fairly sure.'}</p>
        </div>
      )}
    </aside>
  )

  function Side({ title, list, order, empty }: { title: string; list: Evidence[]; order: (e: Evidence) => number; empty: string }) {
    return (
      <div>
        <h3>{title}</h3>
        {list.length === 0 && <p>{empty}</p>}
        <ul>
          {list.map((e) => (
            <li key={e.clue_id}>
              <button onClick={() => dispatch({ type: 'clue', id: e.clue_id })} aria-pressed={s.clue === e.clue_id} title="Trace this reading">
                <i>{order(e)}</i><span><b>{showReading(testless(e), e.display)}</b><span className={css.what}>{e.label}</span><small>{strength(e.bits)}{e.expected && `. If guilty: ${e.expected}`}</small></span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    )
  }
}

const testless = (e: Evidence) => (/^(yes|no|none|gone|still)$/.test(e.display)
  ? ({ choices: [{ value: 'yes', label: 'Yes' }, { value: 'no', label: 'No' }, { value: 'none', label: 'None of them' }, { value: 'gone', label: 'No short now' }, { value: 'still', label: 'Still shorted' }] } as Parameters<typeof showReading>[0])
  : null)

/** Two pans, one brass weight per reading, numbered like the clue slips. */
function Balance({ tilt, left, right }: { tilt: number; left: number[]; right: number[] }) {
  const pan = (x: number, list: number[]) => (
    <g style={{ transform: `rotate(${-tilt}deg)`, transformOrigin: `${x}px 24px` }} className={css.swing}>
      <path d={`M${x} 24L${x - 34} 70M${x} 24L${x + 34} 70`} stroke="#5b6b72" strokeWidth="1.2" />
      <path d={`M${x - 40} 70h80c-4 12-20 16-40 16s-36-4-40-16z`} fill="url(#gold)" stroke="#7a5520" />
      {list.slice(0, 6).map((n, i) => {
        const [col, row] = [i % 3, Math.floor(i / 3)]
        return (
          <g key={n} transform={`translate(${x - 22 + col * 22} ${69 - row * 19})`}>
            <path d="M-3 -18h6v3h-6z" fill="#94692a" /><rect x="-9.5" y="-15.5" width="19" height="15.5" rx="2" fill="url(#gold)" stroke="#7a5520" />
            <text y="-3.8" textAnchor="middle" className={css.stampNo}>{n}</text>
          </g>
        )
      })}
    </g>
  )
  return (
    <svg className={css.balance} viewBox="0 0 280 100" aria-hidden="true">
      <path d="M136 20h8l3 68h-14z" fill="url(#steel)" stroke="#5b676c" /><path d="M112 88h56v7h-56z" fill="#26333b" />
      <g style={{ transform: `rotate(${tilt}deg)`, transformOrigin: '140px 24px' }} className={css.swing}>
        <path d="M64 21h152v6H64z" fill="url(#steel)" stroke="#5b676c" />
        {pan(64, left)}{pan(216, right)}
      </g>
      <circle cx="140" cy="24" r="6.5" fill="url(#gold)" stroke="#7a5520" />
    </svg>
  )
}
