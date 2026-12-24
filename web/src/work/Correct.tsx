import { useCallback, useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { api, ApiError } from '../api/client'
import { forgetBoard, isOwn, keepBoard, keptBoard } from '../api/packs'
import type { BoardPlan, BoardView, Doubt, Pack, Spot } from '../api/types'
import { useGame } from '../case/game'
import { Close, Tape } from '../ui/bits'
import { drop, get, put } from '../ui/keep'
import { sound } from '../ui/sound'
import { corrections, moved, withFilled, type Correction, type Filled } from './corrections'
import { readTyped, sayValue, type Focus } from './logic'
import { keyOfWork, workOf, type WorkThread } from './saved'
import css from './Correct.module.css'

const byHand = (id: string) => !isOwn(id) && !id.startsWith('lib-')
const said = (error: unknown) => (error instanceof ApiError ? error.message : 'That did not work. Try again.')

interface Given { pack: Pack; first: BoardPlan }

/** The board's own papers: the pack, and the plan before anything was corrected. */
async function papers(id: string): Promise<Given> {
  if (!isOwn(id)) { const pack = await api.pack(id); return { pack, first: pack.plan } }
  const own = await keptBoard(id)
  if (!own) throw new ApiError(404, 'This browser does not have the file of this board any more.')
  return { pack: own.pack, first: own.first ?? own.pack.plan }
}

function useCorrecting(board: BoardView) {
  const { dispatch, work } = useGame()
  return useCallback(async (given: Given, plan: BoardPlan, label: string) => {
    const built = await api.buildBoard({ board: given.pack.board, plan })
    const id = built.card.id
    if (id === board.id) return false
    const own = { pack: built.pack, view: built.view, card: built.card, first: given.first }
    await keepBoard(own)
    const old = await get<WorkThread>('versions', keyOfWork(board.id))
    if (old) await put('versions', keyOfWork(id), moved(old, built.view, label, Math.random().toString(36).slice(2, 10), new Date().toISOString()))
    dispatch({ type: 'own', boards: [own] })
    sound.print()
    await work(id)
    if (isOwn(board.id)) { await forgetBoard(board.id); dispatch({ type: 'disown', id: board.id }) }
    await drop('versions', keyOfWork(board.id))
    const taken = !!old && workOf(old).readings.length > 0
    dispatch({ type: 'notice', text: [`${label}.`, !isOwn(board.id) && 'This is your own copy of the board now.', taken && 'Your readings were kept and judged again.'].filter(Boolean).join(' ') })
    return true
  }, [board.id, dispatch, work])
}

/** The way in from a tag. */
export function CorrectIt({ board, spots, at, className }: { board: BoardView; spots: Spot[]; at: Focus; className: string }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <div><button className={className} onClick={() => setOpen(true)}>Something wrong here? Correct it</button></div>
      {open && <Slip board={board} spots={spots} start={at} onClose={() => setOpen(false)} />}
    </>
  )
}

/** A stamp by the board's name: that it is a sketch, and how much was corrected or is worth a look. */
export function Corrections({ board, spots }: { board: BoardView; spots: Spot[] }) {
  const [open, setOpen] = useState(false)
  const [doubts, setDoubts] = useState<Doubt[]>([])
  const [count, setCount] = useState(0)
  useEffect(() => {
    if (byHand(board.id)) return
    let here = true
    void api.doubts(board.id).then((got) => { if (here) setDoubts(got) }, () => undefined)
    void keptBoard(board.id).then((own) => { if (here && own?.first) setCount(corrections(own.first, own.pack.plan, { value: () => '', label: () => '' }, []).length) }, () => undefined)
    return () => { here = false }
  }, [board.id])
  const sketch = board.source.built.startsWith('This is a sketch')
  return (
    <>
      {sketch && <em className={css.sketch} title={board.source.built}>Sketch</em>}
      {(count > 0 || doubts.length > 0) && <button className={css.count} onClick={() => setOpen(true)}>{[count > 0 && `${count} corrected`, doubts.length > 0 && `${doubts.length} worth checking`].filter(Boolean).join(', ')}</button>}
      {open && <Slip board={board} spots={spots} start={null} known={doubts} onClose={() => setOpen(false)} />}
    </>
  )
}

function Slip({ board, spots, start, known, onClose }: { board: BoardView; spots: Spot[]; start: Focus | null; known?: Doubt[]; onClose: () => void }) {
  const [at, setAt] = useState(start)
  const [given, setGiven] = useState<Given | null>(null)
  const [doubts, setDoubts] = useState(known ?? [])
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  const change = useCorrecting(board)
  const box = useRef<HTMLElement>(null)
  const hand = byHand(board.id)
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null
    box.current?.focus({ preventScroll: true })
    return () => { if (before?.isConnected) before.focus({ preventScroll: true }) }
  }, [])
  useEffect(() => {
    if (hand) return
    let here = true
    papers(board.id).then((got) => { if (here) setGiven(got) }, (e: unknown) => { if (here) setProblem(said(e)) })
    if (!known) api.doubts(board.id).then((got) => { if (here) setDoubts(got) }, () => undefined)
    return () => { here = false }
  }, [board.id, hand, known])

  const raw = given?.pack.board as { parts?: Record<string, { value?: string }> } | undefined
  const list = given ? corrections(given.first, given.pack.plan, { value: (ref) => raw?.parts?.[ref]?.value ?? '', label: (net) => net.replace(/^\//, '') }, spots) : []
  const run = async (plan: BoardPlan, label: string) => {
    if (busy || !given) return
    setBusy(true)
    setProblem('')
    try {
      if (!(await change(given, plan, label))) { setProblem('Nothing is different yet. Write the right value first.'); setBusy(false) }
    } catch (error) {
      setProblem(said(error))
      setBusy(false)
    }
  }
  const undo = (c: Correction) => void run(c.undo(given!.pack.plan), `Took back: ${c.what}`)
  const about = doubts.filter((d) => at && d.kind === at.kind && d.id === at.id)
  const others = doubts.filter((d) => !about.includes(d))
  const title = at ? '' : list.length ? 'Corrections' : 'Worth checking'
  const name = at?.kind === 'part' ? at.id : board.nets.find((n) => n.name === at?.id)?.label ?? ''

  return createPortal(
    <div className={css.wrap} onPointerDown={(e) => { if (e.target === e.currentTarget) onClose() }}
      onKeyDown={(e) => { e.stopPropagation(); if (e.key === 'Escape') onClose(); if (e.key === 'Tab') keepIn(e, box.current) }}>
      <section ref={box} className={css.slip} role="dialog" aria-modal="true" aria-label={at ? `Correct ${name}` : 'Corrections'} tabIndex={-1}>
        <Tape at="top" />
        <Bottle />
        <Close onClick={onClose} label="Put the slip away" />
        <h2>{at ? `Correct ${name}` : title}</h2>
        {hand ? (
          <p>The healthy values of this board were checked by hand, and a changed copy would lose that. If yours is built differently, stick a note on the part, or upload its own design file.</p>
        ) : (
          <>
            {about.map((d) => <p key={d.title} className={css.doubt}><b>Worth checking.</b> {d.reason}</p>)}
            {at && given && <Fields key={`${at.kind} ${at.id}`} board={board} plan={given.pack.plan} spots={spots} at={at} busy={busy} onProblem={setProblem} onDone={(f) => void run(withFilled(given.pack.plan, board, at, f), `Corrected ${name}`)} />}
            {!given && !problem && <p>Getting the papers of this board.</p>}
            <p role="alert" className={css.problem}>{problem}</p>
            {at && <p className={css.fine}>Values can be corrected here. Connections and places stay as the design has them.{!isOwn(board.id) && ' The board in the library stays as it is: you get your own copy.'}</p>}
            {others.length > 0 && (
              <div className={css.list}>
                {title !== 'Worth checking' && <h3>Worth checking{at ? ' elsewhere' : ''}</h3>}
                <ul>{others.map((d) => <li key={d.title + d.id}><button onClick={() => { setProblem(''); setAt({ kind: d.kind, id: d.id }); box.current?.scrollTo({ top: 0 }) }}>{d.title}</button><span>{d.reason}</span></li>)}</ul>
              </div>
            )}
            {list.length > 0 && (
              <div className={css.list}>
                <h3>Corrected by you</h3>
                <ul>{list.map((c) => <li key={c.key} className={css.done}><span><b>{c.what}</b> <s>{c.was || 'empty'}</s> <i>{c.now}</i></span><button disabled={busy} onClick={() => undo(c)} aria-label={`Undo: ${c.what}`}>Undo</button></li>)}</ul>
              </div>
            )}
          </>
        )}
      </section>
    </div>, document.body)
}

function Fields({ board, plan, spots, at, busy, onProblem, onDone }: { board: BoardView; plan: BoardPlan; spots: Spot[]; at: Focus; busy: boolean; onProblem: (text: string) => void; onDone: (f: Filled) => void }) {
  const part = at.kind === 'part' ? board.parts.find((p) => p.ref === at.id) : undefined
  const net = at.kind === 'net' ? board.nets.find((n) => n.name === at.id) : undefined
  const made = plan.regulators.find((r) => r.ref === at.id)
  const door = at.kind === 'part' && plan.part === at.id
  const volts = made?.volts ?? (door ? plan.volts : undefined)
  const here = spots.filter((s) => (at.kind === 'part' ? s.part === at.id : s.net === at.id && !s.part)).slice(0, 4)
  const plainRange = (s: Spot): [string, string] => [s.low === null ? '' : bare(s.low, s.unit), s.high === null ? '' : bare(s.high, s.unit)]
  const [text, setText] = useState(() => ({ value: part?.value ?? '', job: part?.job ?? '', label: net?.label ?? '', volts: volts === undefined ? '' : String(volts) }))
  const [ranges, setRanges] = useState<Record<string, [string, string]>>(() => Object.fromEntries(here.map((s) => [s.id, plainRange(s)])))
  const send = (e: FormEvent) => {
    e.preventDefault()
    const f: Filled = { healthy: {} }
    if (part) {
      if (!text.value.trim() && part.value) return onProblem('Write the value that is printed on the part.')
      if (text.value.trim() !== part.value) f.value = text.value.trim()
      if (text.job.trim() !== part.job) f.job = text.job.trim()
    }
    if (net) {
      if (!text.label.trim()) return onProblem('Give this line a name.')
      f.label = text.label.trim()
    }
    if (volts !== undefined && text.volts !== String(volts)) {
      const v = Number(text.volts.trim().replace(',', '.').replace(/\s*v$/i, '') || NaN)
      if (!Number.isFinite(v)) return onProblem('Write the voltage as a number, like 3.3.')
      f.volts = v
    }
    for (const s of here) {
      const [low, high] = ranges[s.id] ?? plainRange(s)
      const old = plainRange(s)
      if (low === old[0] && high === old[1]) continue
      const a = readTyped(low || '0', s), b = high.trim() ? readTyped(high, s) : { value: null }
      if (!a || !('value' in a) || a.value === null) return onProblem(`Write the lowest healthy reading for ${s.label} as a number.`)
      if (!b || !('value' in b)) return onProblem(`Write the highest healthy reading for ${s.label} as a number, or leave it empty.`)
      if (b.value !== null && b.value < a.value) return onProblem(`For ${s.label} the lowest number comes first.`)
      f.healthy[s.id] = [a.value, b.value]
    }
    onDone(f)
  }
  const edit = (key: keyof typeof text) => (v: string) => setText({ ...text, [key]: v })
  return (
    <form onSubmit={send} className={css.form}>
      {part && <Line label="Value printed on it" was={part.value} now={text.value} onChange={edit('value')} max={60} />}
      {volts !== undefined && <Line label={made ? 'Volts it makes' : 'Volts that come in'} was={String(volts)} now={text.volts} onChange={edit('volts')} max={6} short />}
      {net && <Line label="Name of this line" was={net.label} now={text.label} onChange={edit('label')} max={60} />}
      {here.length > 0 && (
        <fieldset>
          <legend>A healthy board reads</legend>
          {here.map((s) => {
            const old = plainRange(s), now = ranges[s.id] ?? old
            const set = (i: 0 | 1) => (v: string) => setRanges({ ...ranges, [s.id]: i ? [now[0], v] : [v, now[1]] })
            return (
              <div key={s.id} className={css.range} role="group" aria-label={s.label}>
                <b>{s.label}{s.unit && `, ${s.unit}`}</b>
                <Line label="Lowest" was={old[0]} now={now[0]} onChange={set(0)} max={10} short />
                <Line label="Highest" was={old[1]} now={now[1]} onChange={set(1)} max={10} short empty={s.type === 'resistance' ? 'no limit' : undefined} />
              </div>
            )
          })}
        </fieldset>
      )}
      {part && <Line label="What it does" was={part.job} now={text.job} onChange={edit('job')} max={300} long />}
      <button className={css.go} disabled={busy}>{busy ? 'Working it out again' : 'Correct it'}</button>
    </form>
  )
}

/** 4.94 for volts, 4.7k for ohms: what a person would type. */
const bare = (v: number, unit: string) => sayValue(v, unit).replace(/ (?=[^ ]*$)/, '').replace(/[ΩV]$/, '')

function Line({ label, was, now, onChange, max, short, long, empty }: { label: string; was: string; now: string; onChange: (v: string) => void; max: number; short?: boolean; long?: boolean; empty?: string }): ReactNode {
  const id = useId()
  const changed = now.trim() !== was
  const props = { id, value: now, maxLength: max, placeholder: empty, 'data-changed': changed || undefined, autoComplete: 'off', spellCheck: false }
  return (
    <div className={css.line} data-short={short || undefined}>
      <label htmlFor={id}>{label}</label>
      {changed && was && <s aria-label={`was ${was}`}>{was}</s>}
      {long ? <textarea rows={2} {...props} onChange={(e) => onChange(e.target.value.replace(/\n/g, ' '))} /> : <input {...props} onChange={(e) => onChange(e.target.value)} />}
    </div>
  )
}

/** Correction fluid, cap off, with a dab of it on the slip. */
const Bottle = () => (
  <svg className={css.bottle} viewBox="0 0 92 74" aria-hidden="true">
    <path d="M4 61c9-9 25-5 37-9s23 1 20 9-16 7-28 8S-2 69 4 61z" fill="#fff" stroke="#c9d1cf" />
    <g transform="rotate(14 66 36)"><path d="M54 27h24v33a4 4 0 0 1-4 4H58a4 4 0 0 1-4-4z" fill="#fdfdfb" stroke="#14212a" strokeWidth="1.600" /><path d="M54 36h24v15H54z" fill="#1c6f8a" /><path d="M57 41h18M57 46h12" stroke="#fff" strokeWidth="1.800" /><path d="M58 8h16l2 19H56z" fill="#26343c" stroke="#14212a" strokeWidth="1.600" /><path d="M61 11v13M66 11v13M71 11v13" stroke="#566973" /></g>
  </svg>
)

function keepIn(e: { shiftKey: boolean; preventDefault: () => void }, box: HTMLElement | null) {
  const all = [...(box?.querySelectorAll<HTMLElement>('button:not(:disabled), input, textarea') ?? [])]
  const edge = e.shiftKey ? all[0] : all.at(-1)
  if (all.length && (document.activeElement === edge || (e.shiftKey && document.activeElement === box))) { e.preventDefault(); (e.shiftKey ? all.at(-1) : all[0])?.focus() }
}
