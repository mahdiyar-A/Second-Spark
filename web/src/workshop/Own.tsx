import { useEffect, useRef, useState, type CSSProperties, type DragEvent, type FormEvent } from 'react'
import { api, ApiError } from '../api/client'
import { forgetBoard, keepBoard } from '../api/packs'
import type { BoardBuilt, BoardPlan, BoardRead, Feeder, Found, ShelfBoard } from '../api/types'
import { BoardPicture } from '../board/BoardArt'
import { useGame } from '../case/game'
import { Tape } from '../ui/bits'
import { sound } from '../ui/sound'
import desk from '../hall/Desk.module.css'
import { Photo } from './Photo'
import { OwnMap, SUPPLY, INKS } from './OwnMap'
import { Sketch } from './OwnSketch'
import { MOST_BYTES, prepare, TAKES, wrongFile } from './slim'
import type { Draft } from './sketch'
import css from './Own.module.css'

const said = (error: unknown) => error instanceof ApiError ? error.message : 'Something went wrong while reading this file. Try once more.'
const text = (n: number) => String(n)

/** Hand in a design file, check what the bench made of it, and use the board like any other. */
export function Own() {
  const [read, setRead] = useState<BoardRead | null>(null)
  const [done, setDone] = useState<BoardBuilt | null>(null)
  const [byHand, setByHand] = useState(false)
  const [photo, setPhoto] = useState<Blob | null>(null)
  const [start, setStart] = useState<Draft>()
  const step = done ? 'done' : read ? 'check' : byHand ? 'sketch' : photo ? 'photo' : 'start'
  useEffect(() => { document.querySelector('[data-top]')?.scrollTo(0, 0) }, [step]) // each step starts at its top on a phone
  if (done) return <Ready built={done} onBack={() => { setDone(null); setRead(null); setByHand(false); setPhoto(null) }} />
  if (read) return <Check read={read} onBack={() => setRead(null)} onDone={setDone} />
  if (byHand) return <Sketch start={start} onBack={() => setByHand(false)} onDone={setDone} />
  if (photo) return <Photo file={photo} onAgain={setPhoto} onSketch={(draft) => { setStart(draft); setByHand(true) }} onBack={() => setPhoto(null)} />
  return <HandIn onRead={setRead} onSketch={() => { setStart(undefined); setByHand(true) }} onPhoto={setPhoto} />
}

const SLEEVES = [
  { name: 'KiCad', end: '.kicad_pcb', where: 'in the project folder', tone: '#cfe3d2' },
  { name: 'Eagle', end: '.brd', where: 'next to the .sch file', tone: '#f0cfc0' },
  { name: 'EasyEDA', end: '.json', where: 'File, Export, EasyEDA', tone: '#cddcee' },
  { name: 'Altium and others', end: '.ipc .d356', where: 'export an IPC-D-356 netlist', tone: '#e0c691' },
  { name: 'Boardview', end: '.bvr .brd', where: 'from laptop repair, as plain text', tone: '#dccfe6' },
]

function HandIn({ onRead, onSketch, onPhoto }: { onRead: (read: BoardRead) => void; onSketch: () => void; onPhoto: (photo: Blob) => void }) {
  const [busy, setBusy] = useState('')
  const [problem, setProblem] = useState('')
  const [over, setOver] = useState(false)
  const [helped, setHelped] = useState(true)
  const input = useRef<HTMLInputElement>(null)
  const take = async (file: Blob, name: string) => {
    if (busy) return
    setProblem('')
    const wrong = wrongFile(name, await file.slice(0, 6000).text())
    if (wrong) return setProblem(wrong)
    setBusy(`Reading ${name}`)
    try {
      const small = prepare(await file.text())
      if (new Blob([small]).size > MOST_BYTES) return setProblem('This board is very large, more than the bench can hold. Boards with up to about a hundred parts work best.')
      const got = await api.readBoard(small, name.replace(/\.[a-z0-9_]{2,10}$/i, '').replace(/[_-]+/g, ' ').slice(0, 60), helped, name.slice(-200))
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
          <div className={css.ask}>
            <h2>{busy || 'I have the design file'}</h2>
            <p>{busy ? (helped ? 'Finding the parts, the lines and the power. This can take a little while.' : 'Finding the parts, the lines and the power.') : 'Drop it on the glass, or choose it.'}</p>
            <div className={css.row}>
              <button className={desk.go} disabled={!!busy} onClick={() => input.current?.click()}>Choose a file</button>
              <button className={desk.plain} disabled={!!busy} onClick={() => void sample()}>Try it with a sample file</button>
            </div>
            <input ref={input} type="file" accept={TAKES} hidden aria-label="Design file" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void take(f, f.name) }} />
          </div>
        </div>
        <p role="alert" className={css.problem}>{problem}</p>
        <ul className={css.sleeves} aria-label="Files the bench can read">
          {SLEEVES.map((f) => <li key={f.name} style={{ '--tone': f.tone } as CSSProperties}><b>{f.name}</b><code>{f.end}</code><span>{f.where}</span></li>)}
        </ul>
        <label className={css.helper}><input type="checkbox" checked={helped} onChange={(e) => setHelped(e.target.checked)} />
          <span><b>Let an AI help label the parts</b><small>Part values, footprints and net names then go to an outside AI service, if one is set up. The file itself stays in this browser; the server works on a copy and does not save it.</small></span></label>
      </section>
      <div className={css.side}>
        <NoFile onSketch={onSketch} onPhoto={onPhoto} />
        <Kept />
      </div>
      <p className="sr" role="status">{busy}</p>
    </div>
  )
}

/** Four ways on for somebody who has the board in their hand and nothing else. */
function NoFile({ onSketch, onPhoto }: { onSketch: () => void; onPhoto: (photo: Blob) => void }) {
  const { dispatch, work } = useGame()
  const [words, setWords] = useState('')
  const [found, setFound] = useState<Found | null>(null)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')
  const [shelf, setShelf] = useState<ShelfBoard[]>([])
  const input = useRef<HTMLInputElement>(null)
  const sample = async () => {
    try {
      const got = await fetch('/sample-photo.jpg')
      if (!got.ok) throw new Error('missing')
      onPhoto(await got.blob())
    } catch { setProblem('The sample picture could not be loaded. Check your connection.') }
  }
  const look = async (e: FormEvent) => {
    e.preventDefault()
    if (busy) return
    if (words.trim().length < 3) return setProblem('Say a little more, like “small blue board with USB-C that charges a battery”.')
    setBusy(true)
    setProblem('')
    try {
      const [got, all] = await Promise.all([api.findBoard(words.trim()), api.library()])
      setShelf(all)
      setFound(got)
    } catch (error) { setProblem(error instanceof ApiError ? error.message : 'That did not work. Try once more.') } finally { setBusy(false) }
  }
  const lay = async (id: string, name: string) => {
    await work(id)
    dispatch({ type: 'notice', text: `These healthy readings are for the ${name}, not for your board. Where yours is built differently they will differ.` })
  }
  const close = (found?.matches ?? []).flatMap((m) => { const b = shelf.find((q) => q.id === m.id); return b ? [{ ...m, name: b.name }] : [] }).slice(0, 2)
  return (
    <section className={css.nofile} aria-label="I only have the board">
      <i className={css.string} aria-hidden="true" />
      <h2>I only have the board</h2>
      <p>That is how it is with most things that break. There are four ways on.</p>
      <ol>
        <li className={css.first}>
          <b>Show it a photo</b>
          <span>An AI reads the markings, finds your board or starts a map of it. The photo goes to an outside AI service and is not kept here. No board at hand? <button className={desk.link} onClick={() => void sample()}>Use a sample picture</button></span>
          <button className={desk.go} onClick={() => input.current?.click()}>Use a photo</button>
          <input ref={input} type="file" accept="image/*" hidden aria-label="Photo of your board" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) onPhoto(f) }} />
        </li>
        <li className={css.first}>
          <b>Write down what you can see</b>
          <span>The plug, the regulators, the main chips. It becomes a simple map to measure against.</span>
          <button className={desk.plain} onClick={onSketch}>Write it down</button>
        </li>
        <li>
          <b>Find one that is like it</b>
          <form onSubmit={(e) => void look(e)}><label className="sr" htmlFor="own-words">Describe your board</label><input id="own-words" className={desk.field} value={words} maxLength={200} placeholder="Blue, USB-C, charges a battery" onChange={(e) => setWords(e.target.value)} /><button className={desk.plain} disabled={busy}>{busy ? 'Looking' : 'Look'}</button></form>
          <span role="status">{problem || (found && !close.length ? 'Nothing in the drawer is close. Write down what you can see instead.' : '')}</span>
          {close.map((m) => <span key={m.id} className={css.match}><button className={desk.link} onClick={() => void lay(m.id, m.name)}>Open the {m.name}</button> {m.why}</span>)}
          {close.length > 0 && <small>The readings will be for that design. If yours differs, treat them as hints.</small>}
        </li>
        <li>
          <b>Hold it against one that works</b>
          <span>If you have two of the same, <button className={desk.link} onClick={() => dispatch({ type: 'desk', desk: 'compare' })}>compare them spot by spot</button>.</span>
        </li>
      </ol>
    </section>
  )
}

function Kept() {
  const { s, dispatch, work } = useGame()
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
              <button className={css.use} onClick={() => void work(id)} aria-label={`Put ${name} on the bench`}><BoardPicture board={s.views[id]} /><b>{name}</b></button>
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
        <p className={css.lead}>{view.parts.length} parts and {view.nets.length} lines were read from the {read.kind ?? 'design'} file. The power is a guess, {read.source === 'rule-based' ? 'made by fixed rules' : `made by fixed rules and ${read.source}`}. Correct what is wrong.</p>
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
          {!!read.doubts?.length && <div className={css.notes}><h3>Worth checking</h3><ul>{read.doubts.map((d, i) => <li key={i}><b>{d.title}.</b> {d.reason}</li>)}</ul><p>You can correct values here, or any time later on the workbench.</p></div>}
          {read.notes.length > 0 && <div className={css.notes}><h3>Notes from reading the file</h3><ul>{read.notes.map((n, i) => <li key={i}>{n}</li>)}</ul></div>}
        </div>
        <p role="alert" className={css.problem}>{problem}</p>
        <div className={css.row}>
          <button className={desk.go} disabled={busy}>{busy ? 'Working out its readings' : 'This is right'}</button>
          <button type="button" className={desk.link} onClick={onBack}>Use another file</button>
        </div>
      </form>
    </div>
  )
}

/** The board is known, and the bench is the next step. */
function Ready({ built, onBack }: { built: BoardBuilt; onBack: () => void }) {
  const { work } = useGame()
  const { view, card, suspects, tests } = built
  const sketch = view.source.built.startsWith('This is a sketch')
  const [going, setGoing] = useState(false)
  const head = useRef<HTMLHeadingElement>(null)
  useEffect(() => head.current?.focus({ preventScroll: true }), [])
  const go = () => {
    setGoing(true)
    void work(card.id).finally(() => setGoing(false))
  }
  return (
    <div className={css.ready}>
      <figure className={css.bag}><Tape at="top" /><BoardPicture board={view} title={view.name} /></figure>
      <section className={desk.paper}>
        <Tape at="right" />
        <h2 ref={head} tabIndex={-1}>{view.name} is ready.</h2>
        <p>The bench knows {view.parts.length} parts and {view.nets.length} lines on it. With a meter it can tell faults in {suspects} of the parts apart, using {tests} different readings.</p>
        <p>{sketch ? 'It is a sketch of what you saw, with the usual small parts filled in. Readings on the voltage lines are a good guide; the rest is a rough one.' : 'Its healthy values are worked out from the file, not measured on a real board.'} If something looks wrong, correct it on the workbench.</p>
        <button className={desk.go} disabled={going} onClick={go}>{going ? 'Bringing it over' : 'Put it on the bench'}</button>
        <p className={css.after}>It also lies in the drawer now, under Yours. It is kept in this browser only. <button className={desk.link} onClick={onBack}>Bring another board</button></p>
      </section>
    </div>
  )
}
