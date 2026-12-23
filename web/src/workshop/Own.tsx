import { useEffect, useRef, useState, type DragEvent, type FormEvent } from 'react'
import { api, ApiError } from '../api/client'
import { forgetBoard, keepBoard } from '../api/packs'
import type { BoardBuilt, BoardPlan, BoardRead, BoardView, Feeder } from '../api/types'
import { BoardPicture } from '../board/BoardArt'
import { useGame } from '../case/game'
import { Tape } from '../ui/bits'
import { sound } from '../ui/sound'
import desk from '../hall/Desk.module.css'
import { OwnMap, SUPPLY, INKS } from './OwnMap'
import { MOST_BYTES, slim, wrongFile } from './slim'
import css from './Own.module.css'

const said = (error: unknown) => error instanceof ApiError ? error.message : 'Something went wrong while reading this file. Try it once more.'
const text = (n: number) => String(n)

/** Hand in a design file, check what the bench made of it, and use the board like any other. */
export function Own({ onFix }: { onFix: (id: string) => void }) {
  const [read, setRead] = useState<BoardRead | null>(null)
  const [done, setDone] = useState<{ id: string; view: BoardView; built?: BoardBuilt } | null>(null)
  const step = done ? 'done' : read ? 'check' : 'start'
  useEffect(() => { document.querySelector('[data-top]')?.scrollTo(0, 0) }, [step]) // each step starts at its top on a phone
  if (done) return <Ready {...done} onFix={() => onFix(done.id)} onBack={() => { setDone(null); setRead(null) }} />
  if (read) return <Check read={read} onBack={() => setRead(null)} onDone={(built) => setDone({ id: built.card.id, view: built.view, built })} />
  return <HandIn onRead={setRead} onPick={(id, view) => setDone({ id, view })} />
}

function HandIn({ onRead, onPick }: { onRead: (read: BoardRead) => void; onPick: (id: string, view: BoardView) => void }) {
  const { dispatch } = useGame()
  const [busy, setBusy] = useState('')
  const [problem, setProblem] = useState('')
  const [over, setOver] = useState(false)
  const [helped, setHelped] = useState(true)
  const input = useRef<HTMLInputElement>(null)
  const take = async (file: Blob, name: string) => {
    if (busy) return
    setProblem('')
    const wrong = wrongFile(name, await file.slice(0, 200).text())
    if (wrong) return setProblem(wrong)
    setBusy(`Reading ${name}`)
    try {
      const small = slim(await file.text())
      if (new Blob([small]).size > MOST_BYTES) return setProblem('This board is very large, more than the bench can hold. Boards with up to about a hundred parts work best.')
      const got = await api.readBoard(small, name.replace(/\.kicad_pcb$/i, '').replace(/[_-]+/g, ' ').slice(0, 60), helped)
      sound.print()
      onRead(got)
    } catch (error) {
      setProblem(said(error))
    } finally {
      setBusy('')
    }
  }
  const sample = async () => {
    try {
      const got = await fetch('/sample.kicad_pcb')
      if (!got.ok) throw new Error('missing')
      await take(await got.blob(), 'Sample power board.kicad_pcb')
    } catch {
      setProblem('The sample file could not be loaded. Check your connection.')
    }
  }
  const drop = (e: DragEvent) => {
    e.preventDefault()
    setOver(false)
    const file = e.dataTransfer.files[0]
    if (file) void take(file, file.name)
  }
  return (
    <div className={css.handin}>
      <section className={css.scanner} data-over={over || undefined} data-busy={!!busy || undefined} aria-label="Hand in a design file"
        onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)} onDrop={drop}>
        <span className={css.lid} aria-hidden="true" />
        <div className={css.glass}>
          <span className={css.beam} aria-hidden="true" />
          <svg className={css.sheet} viewBox="0 0 120 150" aria-hidden="true">
            <path d="M8 4h78l26 26v116H8z" fill="#f4f6f2" stroke="#14212a" strokeWidth="2.4" strokeLinejoin="round" /><path d="M86 4v26h26" fill="#d5dddb" stroke="#14212a" strokeWidth="2.4" strokeLinejoin="round" />
            <g fill="none" stroke="#1b4a86" strokeWidth="2.6"><path d="M24 48h70v66H24z" strokeWidth="2" /><path d="M36 62h16v16H36zM70 60h12M70 68h12M52 70h10l8 14v16M44 78v22h14" /><circle cx="82" cy="100" r="5" /></g>
            <text x="60" y="136" textAnchor="middle" fontFamily="var(--mono)" fontSize="11" fontWeight="600" fill="#14212a">.kicad_pcb</text>
          </svg>
          <div className={css.ask}>
            <h2>{busy || 'Lay the design file here'}</h2>
            <p>{busy ? (helped ? 'Finding the parts, the lines and the power. This can take a little while.' : 'Finding the parts, the lines and the power.') : 'Drop the file that ends in .kicad_pcb, or choose it.'}</p>
            <div className={css.row}>
              <button className={desk.go} disabled={!!busy} onClick={() => input.current?.click()}>Choose a file</button>
              <button className={desk.plain} disabled={!!busy} onClick={() => void sample()}>Try it with a sample file</button>
            </div>
            <input ref={input} type="file" accept=".kicad_pcb" hidden aria-label="Design file" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void take(f, f.name) }} />
          </div>
        </div>
        <label className={css.helper}><input type="checkbox" checked={helped} onChange={(e) => setHelped(e.target.checked)} />
          <span><b>Let an AI help label the parts</b><small>Part values, footprints and net names then go to an outside AI service, if one is set up.</small></span></label>
        <p role="alert" className={css.problem}>{problem}</p>
      </section>
      <div className={css.side}>
        <section className={desk.paper}>
          <Tape at="top" />
          <h2>Why a file, and not a photo?</h2>
          <p>A photo shows the parts, but not which pins are joined under them. The design file knows every connection, so the bench can work out what each reading should be.</p>
          <p><b>Where to find it:</b> many boards publish theirs. Look on the maker's page or GitHub for a KiCad file ending in .kicad_pcb.</p>
          <p className={css.nofile}><b>No file?</b> <button className={desk.link} onClick={() => dispatch({ type: 'desk', desk: 'compare' })}>Compare it with a working board</button> or <button className={desk.link} onClick={() => dispatch({ type: 'desk', desk: 'repair' })}>pick the closest popular board</button></p>
        </section>
        <Kept onPick={onPick} />
      </div>
      <p className="sr" role="status">{busy}</p>
    </div>
  )
}

function Kept({ onPick }: { onPick: (id: string, view: BoardView) => void }) {
  const { s, dispatch } = useGame()
  const [sure, setSure] = useState<string | null>(null)
  if (!s.own.length) return null
  const remove = (id: string) => {
    if (sure !== id) return setSure(id)
    void forgetBoard(id)
    dispatch({ type: 'disown', id })
    setSure(null)
  }
  return (
    <section className={css.kept} aria-label="Your boards">
      <h2>Your boards <small>kept in this browser only</small></h2>
      <ul>
        {s.own.map((id) => {
          const name = s.boards.find((b) => b.id === id)?.name ?? 'Your board'
          return (
            <li key={id}>
              <button className={css.use} onClick={() => onPick(id, s.views[id])}><BoardPicture board={s.views[id]} /><b>{name}</b></button>
              <button className={desk.link} onClick={() => remove(id)} onBlur={() => setSure(null)} aria-label={sure === id ? `Really remove ${name}` : `Remove ${name}`}>{sure === id ? 'Really remove' : 'Remove'}</button>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

type Row = Omit<Feeder, 'volts'> & { volts: string; key: number }

/** The bench's guess, as a slip the person signs off. */
function Check({ read, onBack, onDone }: { read: BoardRead; onBack: () => void; onDone: (built: BoardBuilt) => void }) {
  const { dispatch } = useGame()
  const { plan, view } = read
  const [name, setName] = useState(plan.name)
  const [part, setPart] = useState(plan.part)
  const [net, setNet] = useState(plan.net)
  const [volts, setVolts] = useState(text(plan.volts))
  const [ground, setGround] = useState(plan.ground)
  const [rows, setRows] = useState<Row[]>(plan.regulators.map((r, key) => ({ ...r, volts: text(r.volts), key })))
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')
  const head = useRef<HTMLHeadingElement>(null)
  useEffect(() => head.current?.focus({ preventScroll: true }), [])
  const nets = view.nets.map((n) => ({ id: n.name, label: n.role === 'signal' ? n.label : n.name.replace(/^\//, '') }))
    .sort((a, b) => Number(!!/^Net-|unconnected/.test(a.id)) - Number(!!/^Net-|unconnected/.test(b.id)) || a.label.localeCompare(b.label))
  const on = (ref: string) => new Set(view.parts.find((p) => p.ref === ref)?.pads.map((d) => d.net))
  const lines = (ref: string, but: string[] = []) => {
    const here = on(ref)
    const some = nets.filter((n) => here.has(n.id) && !but.includes(n.id))
    return [some, nets.filter((n) => !some.includes(n) && !but.includes(n.id))] as const
  }
  const doors = [...view.parts].sort((a, b) => Number(b.kind === 'connector') - Number(a.kind === 'connector') || a.ref.localeCompare(b.ref, 'en', { numeric: true }))
  const change = (key: number, with_: Partial<Row>) => setRows(rows.map((r) => (r.key === key ? { ...r, ...with_ } : r)))
  const free = read.chips.find((c) => !rows.some((r) => r.ref === c))
  const add = () => {
    if (!free) return
    const [here] = lines(free, [ground])
    setRows([...rows, { ref: free, into: here.find((n) => n.id === net)?.id ?? here[0]?.id ?? net, out: here.find((n) => n.id !== net)?.id ?? net, volts: '3.3', key: Math.max(0, ...rows.map((r) => r.key)) + 1 }])
  }
  const number = (v: string) => Number(v.trim().replace(',', '.').replace(/\s*v$/i, '') || NaN)
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (busy) return
    if (!name.trim()) return setProblem('Give the board a name first.')
    if (!Number.isFinite(number(volts))) return setProblem('Write the input voltage as a number, like 5.')
    const odd = rows.find((r) => !Number.isFinite(number(r.volts)))
    if (odd) return setProblem(`Write the voltage ${odd.ref} makes as a number, like 3.3.`)
    setProblem('')
    setBusy(true)
    const next: BoardPlan = { ...plan, name: name.trim(), part, net, volts: number(volts), ground, regulators: rows.map((r) => ({ ref: r.ref, into: r.into, out: r.out, volts: number(r.volts) })) }
    try {
      const built = await api.buildBoard({ board: read.board, plan: next })
      const own = { pack: built.pack, view: built.view, card: built.card }
      await keepBoard(own)
      dispatch({ type: 'own', boards: [own] })
      sound.stamp()
      onDone(built)
    } catch (error) {
      setProblem(said(error))
      setBusy(false)
    }
  }
  const pick = ([here, rest]: ReturnType<typeof lines>) => (
    <>
      <optgroup label="Joined to this part">{here.map((n) => <option key={n.id} value={n.id}>{n.label}</option>)}</optgroup>
      <optgroup label="All other lines">{rest.map((n) => <option key={n.id} value={n.id}>{n.label}</option>)}</optgroup>
    </>
  )
  return (
    <div className={css.check}>
      <OwnMap view={view} part={part} net={net} volts={volts} rows={rows} />
      <form className={`${desk.paper} ${css.form}`} onSubmit={(e) => void submit(e)}>
        <Tape at="right" />
        <h2 ref={head} tabIndex={-1}>Is this how it is powered?</h2>
        <p className={css.lead}>{view.parts.length} parts and {view.nets.length} lines were read from the file. The power is a guess, {read.source === 'rule-based' ? 'made by fixed rules' : `made by fixed rules and ${read.source}`}. Correct what is wrong.</p>
        <div className={css.fields}>
          <label className={css.wide}>Name<input className={desk.field} value={name} maxLength={60} onChange={(e) => setName(e.target.value)} /></label>
          <fieldset className={css.supply}>
            <legend><i style={{ background: SUPPLY }} />Power comes in at</legend>
            <label>Part<select className={desk.field} value={part} onChange={(e) => setPart(e.target.value)}>{doors.map((p) => <option key={p.ref} value={p.ref}>{p.ref}{p.value && p.value !== p.ref ? `, ${p.value.slice(0, 26)}` : ''}</option>)}</select></label>
            <label>Line<select className={desk.field} value={net} onChange={(e) => setNet(e.target.value)}>{pick(lines(part))}</select></label>
            <label>Volts<input className={desk.field} value={volts} inputMode="decimal" onChange={(e) => setVolts(e.target.value)} /></label>
          </fieldset>
          <label className={css.wide}>Ground, the 0 volt line<select className={desk.field} value={ground} onChange={(e) => setGround(e.target.value)}>{nets.map((n) => <option key={n.id} value={n.id}>{n.label}</option>)}</select></label>
          <div className={css.regs}>
            <h3>Regulators <small>chips that turn one voltage into another</small></h3>
            {!rows.length && <p className={desk.note}>None found. That is fine if the whole board runs on the input voltage.</p>}
            {rows.map((r, i) => (
              <fieldset key={r.key}>
                <legend className="sr">Regulator {r.ref}</legend>
                <label><span><i style={{ background: INKS[i % INKS.length] }} />Chip</span><select className={desk.field} value={r.ref} onChange={(e) => change(r.key, { ref: e.target.value })}>{[...new Set([r.ref, ...read.chips])].map((c) => <option key={c}>{c}</option>)}</select></label>
                <label>Takes<select className={desk.field} value={r.into} onChange={(e) => change(r.key, { into: e.target.value })}>{pick(lines(r.ref))}</select></label>
                <label>Feeds<select className={desk.field} value={r.out} onChange={(e) => change(r.key, { out: e.target.value })}>{pick(lines(r.ref))}</select></label>
                <label>Volts<input className={desk.field} value={r.volts} inputMode="decimal" onChange={(e) => change(r.key, { volts: e.target.value })} /></label>
                <button type="button" className={css.cut} onClick={() => setRows(rows.filter((q) => q.key !== r.key))} aria-label={`Remove regulator ${r.ref}`} title="Remove"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 3l10 10M13 3L3 13" /></svg></button>
              </fieldset>
            ))}
            {free && <button type="button" className={desk.link} onClick={add}>Add a regulator</button>}
          </div>
          {read.notes.length > 0 && <div className={css.notes}><h3>Notes from reading the file</h3><ul>{read.notes.map((n, i) => <li key={i}>{n}</li>)}</ul></div>}
        </div>
        <p role="alert" className={css.problem}>{problem}</p>
        <div className={css.row}>
          <button className={desk.go} disabled={busy}>{busy ? 'Working out its readings' : 'This is right, put it on the bench'}</button>
          <button type="button" className={desk.link} onClick={onBack}>Use another file</button>
        </div>
      </form>
    </div>
  )
}

/** The board is known. Three things to do with it. */
function Ready({ id, view, built, onFix, onBack }: { id: string; view: BoardView; built?: BoardBuilt; onFix: () => void; onBack: () => void }) {
  const { s, open, tinker } = useGame()
  const head = useRef<HTMLHeadingElement>(null)
  useEffect(() => head.current?.focus({ preventScroll: true }), [])
  return (
    <div className={css.ready}>
      <figure className={css.bag}><Tape at="top" /><BoardPicture board={view} title={view.name} /></figure>
      <section className={desk.paper}>
        <Tape at="right" />
        <h2 ref={head} tabIndex={-1}>{view.name} is ready.</h2>
        <p>{built ? `The bench can test ${built.suspects} of its parts with ${built.tests} different readings. ` : ''}It is kept in this browser, and it now has a place in the tray too.</p>
        <ul className={css.jobs}>
          <li><button className={desk.go} disabled={s.opening} onClick={() => void open({ board: id, mode: 'practice' }, null)}>{s.opening ? 'Opening' : 'Solve a hidden fault on it'}</button><span>A simulated fault, so you learn your board before you need to.</span></li>
          <li><button className={desk.plain} onClick={() => tinker(view)}>Break it on purpose</button><span>Damage a part and see which readings change.</span></li>
          <li><button className={desk.plain} onClick={onFix}>Fix the real one</button><span>You measure the board in your hands, the bench tells you where.</span></li>
        </ul>
        <button className={desk.link} onClick={onBack}>Back to your files</button>
      </section>
    </div>
  )
}
