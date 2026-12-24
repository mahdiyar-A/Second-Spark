import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import type { BoardView, Cite, MendAfter, MendPlan, TestPoint } from '../api/types'
import { writtenBy } from '../partner/talk'
import { Figure } from '../suspects/Figure'
import { Close, Key } from '../ui/bits'
import { still } from '../ui/motion'
import { sound } from '../ui/sound'
import { Stamped } from '../work/Ask'
import { readTyped, sayValue } from '../work/logic'
import css from './Guide.module.css'
import { healthyNow, stepNow, TOOLS } from './mendLogic'
import { Tool } from './Tool'
import type { Mend } from './useMend'

export type Leaf = 'before' | 'swap' | 'prove'

interface Props {
  board: BoardView; mend: Mend; part: string; number?: string
  leaf: Leaf; setLeaf: (leaf: Leaf) => void
  onFly: (cite: Cite) => void
  /** Pads the card speaks about, to be lit on the board. */
  onPoints: (points: TestPoint[]) => void
  onClose?: () => void
  /** The bench takes the readings after the repair. In a guided case the sheet beside the card does it. */
  onReading?: (id: string, value: number | null) => void
  onEnd?: (works: boolean) => void
  children?: React.ReactNode
  /** A close look at the part, where the board itself is covered. */
  picture?: React.ReactNode
  /** Set when something beside the card holds the next action. */
  quiet?: boolean
}

/** A shop work card on a clipboard: why this part, what to order, how to swap it, and how to prove it. */
export function Guide({ board, mend, part, number, leaf, setLeaf, onFly, onPoints, onClose, onReading, onEnd, children, picture, quiet }: Props) {
  const { plan, live, help, job } = mend
  const kind = board.parts.find((p) => p.ref === part)
  const step = plan && stepNow(plan, job.done)
  const next = plan?.after.find((a) => !job.again.some((r) => r.id === a.id)) ?? null
  const points = !plan ? NONE : leaf === 'before' ? plan.before.points : leaf === 'prove' ? next?.points ?? NONE : help?.help?.points.length ? help.help.points : step?.points ?? NONE
  const page = useRef<HTMLDivElement>(null)
  useEffect(() => { onPoints(points) }, [points, onPoints])
  useEffect(() => () => onPoints(NONE), [onPoints])
  useEffect(() => { page.current?.scrollTo({ top: 0 }) }, [leaf])
  const leaves: [Leaf, string][] = [['before', 'Before'], ['swap', plan?.steps.some((s) => s.id === 'reflow') ? 'Resolder' : 'Swap'], ...(onReading ? [['prove', 'Prove it'] as [Leaf, string]] : [])]
  return (
    <section className={css.board} aria-label={`How to fix ${part}`}>
      <svg className={css.clip} viewBox="0 0 120 34" aria-hidden="true"><path d="M8 34V20q0-6 6-6h28q4-13 18-13t18 13h28q6 0 6 6v14z" fill="url(#steel)" stroke="#5b676c" /><circle cx="60" cy="11" r="4.500" fill="#3b2d1c" stroke="#5b676c" /><path d="M12 28h96" stroke="#fff" opacity="0.6" /><path d="M12 31h96" stroke="#4a565b" opacity="0.5" /></svg>
      <div className={css.card}>
        <p className={css.no}><span>Work card</span><b>{number ?? part}</b></p>
        {onClose && <Close onClick={onClose} label="Put the work card away" />}
        <header>
          {kind && <Figure kind={kind.kind} value={kind.value} name={part} />}
          <div><h2 tabIndex={-1}>{plan?.title ?? `Working out how to fix ${part}`}</h2>{plan && <p>{plan.sure.word === 'not shown yet' ? 'No reading points here yet' : <>{plan.sure.word.charAt(0).toUpperCase() + plan.sure.word.slice(1)}, {plan.sure.percent}%</>}</p>}</div>
        </header>
        {plan?.power_off && <p className={css.off}>{plan.power_off}</p>}
        <div className={css.leaves} role="group" aria-label="Pages of the work card">{leaves.map(([id, name]) => <button key={id} aria-pressed={leaf === id} onClick={() => setLeaf(id)}>{name}</button>)}</div>
        <div ref={page} className={css.page}>
          {!plan && !mend.problem && <p className={css.wait}>Looking at its pads, its neighbours and your readings</p>}
          {picture}
          {plan && leaf === 'before' && <Before {...{ board, mend, plan, onFly }} />}
          {plan && leaf === 'swap' && <Swap {...{ board, mend, plan, onFly }} />}
          {plan && leaf === 'prove' && onReading && <Prove {...{ board, mend, plan, onFly, onReading }} live={live ?? plan} />}
          {mend.problem && <p className={css.problem} role="alert">{mend.problem}</p>}
          {children}
          {plan && <small className={css.by}>{cap(writtenBy(plan.source))}</small>}
        </div>
        {plan && live && (
          <footer>
            {leaf !== 'before' && <p className={css.now} data-state={live.now.state} role="status" aria-live="polite"><Stamped board={board} text={leaf === 'prove' && live.now.state === 'go' ? 'Take each reading once more. Only the meter can say if it is mended.' : live.now.text} cites={live.cites} onFly={onFly} /></p>}
            <div className={css.acts}>
              {leaf === 'before' && <button className={css.main} data-quiet={quiet || undefined} onClick={() => setLeaf('swap')}>{job.done.length ? 'Go on with the steps' : 'Start the repair'}</button>}
              {leaf === 'swap' && (step
                ? <button className={css.main} data-quiet={quiet || undefined} onClick={() => { sound.stamp(); mend.tick(step.id, true) }}>Done, next step</button>
                : onReading ? <button className={css.main} onClick={() => setLeaf('prove')}>Now prove it</button> : <p className={css.go}>Now measure again on the sheet.</p>)}
              {leaf === 'prove' && onEnd && <><button className={css.main} data-quiet={live.now.state !== 'good' || !!next || undefined} onClick={() => onEnd(true)}>It works now</button><button className={css.side} onClick={() => onEnd(false)}>Still wrong</button></>}
            </div>
          </footer>
        )}
      </div>
    </section>
  )
}

const NONE: TestPoint[] = []
const cap = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)
type Leafy = { board: BoardView; mend: Mend; plan: MendPlan; onFly: (cite: Cite) => void }

function Before({ board, mend, plan, onFly }: Leafy) {
  const { order } = plan
  return (
    <>
      <h3>Why this part</h3>
      <p><Stamped board={board} text={plan.why} cites={plan.cites} onFly={onFly} /></p>
      <div className={css.first}><h3>Check this first</h3><p><Stamped board={board} text={plan.before.text} cites={plan.cites} onFly={onFly} /></p></div>
      <Roll mend={mend} plan={plan} />
      <div className={css.bag}>
        <svg viewBox="0 0 200 10" preserveAspectRatio="none" aria-hidden="true"><path d="M0 3h200M0 7h200" stroke="#1c4a8a" strokeWidth="1.500" /></svg>
        <h3>What to order</h3>
        <dl>
          <div><dt>Part</dt><dd>{order.value}</dd></div>
          {order.package && <div><dt>Size</dt><dd>{order.package}</dd></div>}
          {order.rating && <div><dt>Rated</dt><dd>{order.rating}</dd></div>}
        </dl>
        {order.polarity && <p><b>Which way round.</b> {order.polarity}</p>}
        {order.swaps.map((q) => <p key={q}>{q}</p>)}
        {order.note && <p>{order.note}</p>}
      </div>
    </>
  )
}

/** The canvas roll. Tick what is really on the bench and the steps change to suit. */
function Roll({ mend, plan }: { mend: Mend; plan: MendPlan }) {
  const { tools, tool } = mend
  return (
    <section className={css.roll} aria-label="My tools">
      <h3>{tools === null ? 'Tick the tools you have' : 'My tools'}</h3>
      <ul>{TOOLS.map((t) => (
        <li key={t.id}><button aria-pressed={!!tools?.includes(t.id)} data-need={plan.lacking?.tools.includes(t.id) || undefined} onClick={() => { sound.touch(); tool(t.id) }}>
          <Tool name={t.name} /><span>{t.name}</span>{tools?.includes(t.id) && <svg className={css.tick} viewBox="0 0 12 12" aria-hidden="true"><path d="M2 6.500l3 3 5-7" /></svg>}
        </button></li>
      ))}</ul>
      {plan.lacking && <p role="status">{plan.lacking.text}</p>}
    </section>
  )
}

function Swap({ board, mend, plan, onFly }: Leafy) {
  const { job, tick, help, stuck } = mend
  const step = stepNow(plan, job.done)
  const list = useRef<HTMLOListElement>(null)
  useEffect(() => { if (job.done.length) list.current?.querySelector('[data-now]')?.scrollIntoView({ block: 'nearest', behavior: still() ? 'auto' : 'smooth' }) }, [job.done.length, help])
  return (
    <ol ref={list} className={css.steps}>
      {plan.steps.map((s) => {
        const done = job.done.includes(s.id)
        return (
          <li key={s.id} data-now={s === step || undefined} data-done={done || undefined}>
            <label><input type="checkbox" checked={done} onChange={(e) => tick(s.id, e.target.checked)} /><b>{s.text}</b></label>
            {s === step && (
              <>
                <p><Stamped board={board} text={s.detail} cites={plan.cites} onFly={onFly} /></p>
                {s.caution && <p className={css.caution}>{s.caution}</p>}
                {s.missing.length > 0 && <p className={css.miss}>You have no {s.missing.map((m) => TOOLS.find((t) => t.id === m)!.name.toLowerCase()).join(' or ')} ticked for this.</p>}
                {help?.help && (
                  <div className={css.help} role="status">
                    <p><Stamped board={board} text={help.help.text} cites={help.cites} onFly={onFly} /></p>
                    {help.blocked.map((b, i) => <p key={i} className={css.struck}><s>{b.text}</s> {b.reasons.join(' ')}</p>)}
                    <small>{cap(writtenBy(help.source))}</small>
                  </div>
                )}
                <Stuck again={!!help} busy={stuck} send={mend.unstick} />
              </>
            )}
          </li>
        )
      })}
    </ol>
  )
}

const TROUBLES = ['A pad came off', 'It will not come off', 'Two pins are joined', 'I cannot find the same part', 'It still reads short']

function Stuck({ busy, send, again }: { again: boolean; busy: string | null; send: (text: string) => Promise<void> }) {
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')
  const id = useId()
  const go = (e: FormEvent) => { e.preventDefault(); if (text.trim() && !busy) void send(text.trim()).then(() => { setText(''); setOpen(false) }) }
  if (busy) return <p className={css.wait}>Working it out: <i>{busy}</i></p>
  if (!open) return <button className={css.stuck} onClick={() => setOpen(true)}>{again ? 'I am still stuck' : 'I am stuck'}</button>
  return (
    <form className={css.ask} onSubmit={go}>
      <label htmlFor={id}>What went wrong?</label>
      <textarea id={id} rows={2} maxLength={300} value={text} autoFocus placeholder="The pad on the left came off" onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) go(e) }} />
      <button className={css.side} disabled={!text.trim()}>Help me</button>
      <ul aria-label="Common troubles">{TROUBLES.map((q) => <li key={q}><button type="button" onClick={() => void send(q).then(() => setOpen(false))}>{q}</button></li>)}</ul>
    </form>
  )
}

function Prove({ board, mend, plan, live, onFly, onReading }: Leafy & { live: MendPlan; onReading: (id: string, value: number | null) => void }) {
  const { job } = mend
  const now = plan.after.find((a) => !job.again.some((r) => r.id === a.id))
  const [redo, setRedo] = useState<string | null>(null)
  const at = redo ?? now?.id
  const shorted = plan.after.some((a) => a.unit === 'Ω' && !a.part && job.again.some((r) => r.id === a.id && r.value !== null && r.value < 10))
  const keep = (id: string, value: number | null) => { sound.stamp(); mend.retake(id, value); onReading(id, value); setRedo(null) }
  return (
    <>
      <ol className={css.after}>
        {plan.after.map((a) => {
          const mine = job.again.find((r) => r.id === a.id)
          const ok = mine ? healthyNow(a, mine.value) : null
          return (
            <li key={a.id} data-now={a.id === at || undefined} data-ok={ok ?? undefined}>
              <div className={css.what}><h4>{a.label}</h4><p>Healthy: {a.healthy}</p></div>
              <dl>{a.was && <div><dt>Was</dt><dd>{a.was}</dd></div>}<div><dt>Now</dt><dd className={css.window}>{mine ? sayValue(mine.value, a.unit) : '?'}</dd></div></dl>
              {a.id === at ? shorted && a.powered ? <p className={css.off}>Keep the power off. The short is still there.</p> : <Take key={a.id} row={a} keep={keep} />
                : mine && <button className={css.link} onClick={() => setRedo(a.id)} aria-label={`Measure ${a.label} again`}>Measure again</button>}
            </li>
          )
        })}
      </ol>
      <h3>If it stays wrong</h3>
      <p><Stamped board={board} text={live.if_not.text} cites={live.cites} onFly={onFly} /></p>
    </>
  )
}

function Take({ row, keep }: { row: MendAfter; keep: (id: string, value: number | null) => void }) {
  const [text, setText] = useState('')
  const [bad, setBad] = useState('')
  const id = useId()
  const send = (e: FormEvent) => {
    e.preventDefault()
    const read = readTyped(text, row)
    if (read && 'value' in read) keep(row.id, read.value)
    else setBad(read && 'problem' in read ? read.problem : 'Type what your meter shows first.')
  }
  return (
    <form className={css.take} onSubmit={send}>
      <p>{row.how}</p>
      <label htmlFor={id}>My meter shows</label>
      <input id={id} value={text} autoComplete="off" autoFocus={innerWidth > 960} maxLength={14} placeholder={row.unit === 'V' ? '3.28' : '4.7k or OL'} aria-invalid={!!bad || undefined} onChange={(e) => { setText(e.target.value); setBad('') }} />
      <button className={css.side}>Keep it<Key>Enter</Key></button>
      {bad && <p role="alert" className={css.problem}>{bad}</p>}
    </form>
  )
}

/** Rings on the pads a step speaks about, drawn on the board itself. */
export function PadLights({ points, scale = 1 }: { points: TestPoint[]; scale?: number }) {
  return (
    <g className={css.lights}>
      {points.map((p, i) => (
        <g key={`${p.part} ${p.pad} ${i}`}>
          <circle cx={p.x} cy={p.y} r={0.9 * scale} fill="none" stroke="#14212a" strokeWidth={0.62 * scale} />
          <circle cx={p.x} cy={p.y} r={0.9 * scale} fill="none" stroke={p.lead === 'red' ? '#ffb52e' : '#7fe0ff'} strokeWidth={0.34 * scale} />
        </g>
      ))}
    </g>
  )
}
