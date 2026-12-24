import { useId, useLayoutEffect, useRef, useState, type FormEvent, type RefObject } from 'react'
import type { BoardView, Spot } from '../api/types'
import { setHover } from '../board/hover'
import { light } from '../board/lit'
import { percent } from '../case/reducer'
import { Digits, useShown } from '../meter/Lcd'
import lcdCss from '../meter/Meter.module.css'
import { Figure } from '../suspects/Figure'
import { Close, Plain, Screw } from '../ui/bits'
import { redOf, readTyped, sayValue, type Focus } from './logic'
import css from './Measure.module.css'
import { Tell } from './Tell'
import type { Bench } from './useWork'

const DIAL: Record<string, string> = { voltage: 'V', resistance: 'Ω', continuity: 'beep', diode: 'diode' }
const STAMP = { ok: 'Fine', low: 'Too low', high: 'Too high' }

interface Props {
  board: BoardView; bench: Bench; spot: Spot | null; first: boolean; picked: boolean; short: Spot | null
  /** Set when the pad to touch is on the side that faces the mat. */
  under: boolean
  field: RefObject<HTMLInputElement | null>
  onKeep: (id: string, value: number | null) => void
  onSpot: (id: string | null) => void
  onTyping: (id: string | null) => void
  onFlip: () => void; onClose: () => void; close: boolean
  onFocus: (at: Focus) => void
  onSearch: () => void; busy: boolean
  /** Set while the work card hangs beside the board, which then holds the next action. */
  mending: boolean
  onMend: (part: string) => void
}

/** Where to put the probes now, a meter to type into, and the slip that says what is off. */
export function Measure(props: Props) {
  const { board, bench, spot, onSearch, busy, onFocus, onMend, mending } = props
  const { work, checked } = bench
  const suspects = checked?.suspects ?? []
  const typing = useRef(false) // the field had the keys when the last spot was put away
  const ready = work.symptoms.length > 0 || (checked?.off ?? 0) > 0
  return (
    <div className={css.column}>
      <Complaint board={board} bench={bench} />
      {spot ? <Now key={spot.id} {...props} spot={spot} quiet={ready} had={typing} />
        : <section className={css.now} aria-label="What to measure"><div className={css.slip}><h2>{bench.spots.length ? 'Every spot has a reading.' : 'Working out what each spot should read.'}</h2></div></section>}
      <Readings {...props} />
      {ready && (
        <section className={css.verdict} aria-label="What it could be">
          {suspects.length > 0 && (
            <>
              <h2>Suspects so far</h2>
              <ol>
                {suspects.map((q) => (
                  <li key={q.part ?? '?'} style={{ '--p': q.p } as React.CSSProperties}>
                    <button disabled={!q.part} aria-label={`${q.part ?? 'Something else'}, ${percent(q.p)}, ${q.word}. ${q.label}`} title={q.label}
                      onClick={() => { if (q.part) onFocus({ kind: 'part', id: q.part }) }}
                      onPointerEnter={() => setHover({ part: q.part, net: null })} onPointerLeave={() => setHover({ part: null })} onFocus={() => setHover({ part: q.part, net: null })} onBlur={() => setHover({ part: null })}>
                      <span className={css.stand}><Figure kind={q.kind} value={q.value} name={q.part ?? '?'} /><i /></span>
                      <b>{q.part ?? 'Other'}</b><small>{percent(q.p)}</small>
                    </button>
                  </li>
                ))}
              </ol>
            </>
          )}
          {!mending && suspects[0]?.part && suspects[0].p >= 0.4 && <button className={css.fix} onClick={() => onMend(suspects[0].part!)}>How do I fix {suspects[0].part}?</button>}
          {!mending && <button className={css.main} onClick={onSearch} disabled={busy}>{busy ? 'Setting it up' : 'Find the fault step by step'}</button>}
        </section>
      )}
    </div>
  )
}

function Complaint({ board, bench }: { board: BoardView; bench: Bench }) {
  const { tick } = bench
  const ticked = bench.work.symptoms
  const [open, setOpen] = useState(false)
  const id = useId()
  return (
    <section className={css.complaint} data-open={open || undefined}>
      <button aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
        <b>What is wrong with it?</b>
        <span>{ticked.length ? board.symptoms.filter((q) => ticked.includes(q.id)).map((q) => q.label).join('. ') : 'Say it or tick it'}</span>
        <svg viewBox="0 0 12 8" aria-hidden="true"><path d="M1 1.500l5 5 5-5" /></svg>
      </button>
      <div id={id} className={css.sheet} hidden={!open}>
        <Tell board={board} bench={bench} onDone={() => setOpen(false)} />
        <ul>
          {board.symptoms.map((q) => <li key={q.id}><label><input type="checkbox" checked={ticked.includes(q.id)} onChange={() => tick(q.id)} />{q.label}</label></li>)}
        </ul>
      </div>
    </section>
  )
}

function Now({ bench, spot, first, picked, short, under, field, onKeep, onSpot, onTyping, onFlip, onClose, close, quiet, had }: Props & { spot: Spot; quiet: boolean; had: RefObject<boolean> }) {
  const old = bench.work.readings.find((r) => r.id === spot.id)
  const [text, setText] = useState(old ? sayValue(old.value, spot.unit).replace(/ (?=[^ ]*$)/, '').replace(/[ΩV]$/, '') : '')
  const [tried, setTried] = useState(false)
  const read = readTyped(text, spot)
  const value = read && 'value' in read ? read.value : undefined
  const problem = tried ? (read ? ('problem' in read ? read.problem : '') : 'Type what your meter shows first.') : ''
  const shown = useShown(value === undefined ? null : sayValue(value, spot.unit), false, false)
  const help = useId()
  useLayoutEffect(() => {
    const input = field.current
    if (had.current) input?.focus({ preventScroll: true })
    return () => { had.current = document.activeElement === input }
  }, [field, had])
  const send = (e: FormEvent) => {
    e.preventDefault()
    if (value === undefined) return setTried(true)
    onKeep(spot.id, value)
  }
  return (
    <section className={css.now} aria-label="What to measure">
      <div className={css.slip} data-powered={spot.powered || undefined}>
        <p className={css.dymo}>{old ? 'Measure again' : picked ? 'You picked' : first ? 'Start here' : 'Next'}</p>
        <h2>{spot.label}</h2>
        {short && spot.powered
          ? <p className={css.stop}>Keep the power off. {short.label.replace(/^.*?: /, '')} is almost joined to ground, so switching on could do harm.</p>
          : <p><Plain text={spot.how} /></p>}
        <p className={css.good}>A healthy board reads <b>{spot.healthy}</b>.{!spot.sure && ' A chip can move this one.'}</p>
        <div className={css.links}>
          {under ? <button onClick={onFlip}>That pad is on the other side. Turn the board over</button>
            : redOf(spot) && <button aria-pressed={close} onClick={onClose}>{close ? 'Show the whole board' : 'Show me up close'}</button>}
          {picked && <button onClick={() => onSpot(null)}>Back to the next spot</button>}
        </div>
      </div>
      <form className={css.meter} onSubmit={send} data-tip-anchor="meter">
        <svg className={css.lcd} viewBox="0 0 250 92" aria-hidden="true">
          <rect width="250" height="92" rx="8" fill="#0d1417" /><rect x="5" y="5" width="240" height="82" rx="4" fill="#b6c5a2" />
          <g className={css.modes}>{Object.entries(DIAL).map(([type, word], i) => <text key={type} x={14 + [0, 28, 56, 98][i]} y="20" data-on={type === spot.type || undefined}>{word}</text>)}</g>
          <g className={lcdCss.lcd}>
            <g transform="translate(40 29) scale(0.88)"><Digits digits={shown.digits} minus={false} /></g>
            <text x="236" y="76" textAnchor="end" className={lcdCss.unit}>{shown.unit || spot.unit}</text>
          </g>
          <path d="M9 9h92l-34 74H9z" fill="#fff" opacity="0.09" />
        </svg>
        <div className={css.type}>
          <label><span>My meter shows</span>
            <input ref={field} value={text} onChange={(e) => { setText(e.target.value); setTried(false); onTyping(e.target.value ? spot.id : null) }} inputMode="text" autoComplete="off" autoCapitalize="off" spellCheck={false} maxLength={14}
              placeholder={spot.unit === 'V' ? '3.28' : '4.7k or OL'} aria-invalid={!!problem || undefined} aria-describedby={problem ? help : undefined} />
          </label>
          <button data-quiet={quiet || undefined}>Keep it</button>
        </div>
        <svg className={css.jacks} viewBox="0 0 300 34" aria-hidden="true">
          <Screw x={14} y={17} r={5} /><text x="32" y="21">max 60 V, low voltage only</text>
          {([['black', 228, '#12171a', 'COM'], ['red', 284, '#c2321f', 'VΩ']] as const).map(([lead, x, tone, name]) => (
            <g key={lead} data-lead={lead} transform={`translate(${x} 17)`}>
              <circle r="13" fill={tone} stroke="#0a0e10" strokeWidth="1.600" /><circle r="7.500" fill="#080b0d" /><circle r="5" fill={tone} data-jack={lead} />
              <text x="-17" y="4" textAnchor="end">{name}</text>
            </g>
          ))}
        </svg>
        {problem && <p id={help} role="alert" className={css.problem}>{problem}</p>}
      </form>
    </section>
  )
}

function Readings({ board, bench, spot, onSpot }: Props) {
  const { work, checked, spots, forget } = bench
  const rows = work.readings.flatMap((r) => { const s = spots.find((q) => q.id === r.id); return s ? [{ ...r, spot: s, row: checked?.rows.find((q) => q.id === r.id) }] : [] })
  return (
    <section className={css.readings} aria-label="My readings">
      <h2>My readings</h2>
      {rows.length === 0 ? <p className={css.none}>Nothing measured yet. What you type is held against a healthy {board.name}.</p> : (
        <ol key={rows.length}>
          {rows.map((r, i) => ({ ...r, i })).reverse().map(({ id, value, spot: s, row, i }) => (
            <li key={id} data-state={row?.state} data-now={spot?.id === id || undefined}
              onPointerEnter={() => light({ parts: s.part ? [s.part] : [], nets: s.net ? [s.net] : [] })} onPointerLeave={() => light(null)}>
              <button className={css.row} onClick={() => onSpot(id)} aria-label={`${s.label}, ${sayValue(value, s.unit)}, ${row ? STAMP[row.state] : 'checking'}. Healthy is ${s.healthy}. Measure it again`}>
                <i>{i + 1}</i><span>{s.label}<small>healthy: {s.healthy}</small></span><b>{sayValue(value, s.unit)}</b>
                {row && <em>{STAMP[row.state]}</em>}
              </button>
              <Close onClick={() => forget(id)} label={`Take back ${s.label}`} />
              {row && row.state !== 'ok' && <p>{row.note}</p>}
            </li>
          ))}
        </ol>
      )}
      <p className={rows.length ? css.sum : 'sr'} data-off={checked?.off || undefined} role="status" aria-live="polite">{checked?.headline}</p>
    </section>
  )
}
