import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { api, ApiError } from '../api/client'
import { keepBoard } from '../api/packs'
import type { BoardBuilt } from '../api/types'
import { useGame } from '../case/game'
import desk from '../hall/Desk.module.css'
import { Tape } from '../ui/bits'
import { sound } from '../ui/sound'
import own from './Own.module.css'
import css from './OwnSketch.module.css'
import { blank, lineNames, ready, sources, type Draft, type Maker, type User } from './sketch'

const PLUGS = ['USB-C', 'Micro USB', 'Barrel jack', 'Battery', 'Screw terminals', 'Two wires']
let made = 0
const key = () => ++made

/** Write down what is on the board. The page beside it shows the map that comes out. */
export function Sketch({ start = blank, onBack, onDone }: { start?: Draft; onBack: () => void; onDone: (built: BoardBuilt) => void }) {
  const { dispatch } = useGame()
  const [d, setD] = useState<Draft>(start)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')
  const head = useRef<HTMLHeadingElement>(null)
  useEffect(() => head.current?.focus({ preventScroll: true }), [])
  const set = (part: Partial<Draft>) => { setD({ ...d, ...part }); setProblem('') }
  const lines = lineNames(d)
  const maker = (k: number, part: Partial<Maker>) => set({ makers: d.makers.map((m) => (m.key === k ? { ...m, ...part } : m)) })
  const cutMaker = (i: number) => {
    const move = (u: User) => ({ ...u, line: u.line > i + 1 ? u.line - 1 : u.line === i + 1 ? 0 : u.line })
    set({ makers: d.makers.filter((_, n) => n !== i), chips: d.chips.map(move), lights: d.lights.map(move) })
  }
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (busy) return
    const got = ready(d)
    if (typeof got === 'string') return setProblem(got)
    setBusy(true)
    setProblem('')
    try {
      const built = await api.sketchBoard(got)
      const mine = { pack: built.pack, view: built.view, card: built.card }
      await keepBoard(mine)
      dispatch({ type: 'own', boards: [mine] })
      sound.stamp()
      onDone(built)
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : 'That did not work. Try once more.')
      setBusy(false)
    }
  }
  const users = (field: 'chips' | 'lights', title: string, hint: string, most: number, word: string) => (
    <fieldset className={css.many}>
      <legend>{title} <small>{hint}</small></legend>
      {d[field].map((u) => (
        <div key={u.key} className={css.user}>
          <label><span className="sr">{word}, what is printed on it</span><input className={desk.field} value={u.name} maxLength={40} placeholder={field === 'chips' ? 'ATmega328P' : 'Green light'} onChange={(e) => set({ [field]: d[field].map((q) => (q.key === u.key ? { ...q, name: e.target.value } : q)) })} /></label>
          <label><span className="sr">Line that feeds it</span><select className={desk.field} value={u.line} onChange={(e) => set({ [field]: d[field].map((q) => (q.key === u.key ? { ...q, line: Number(e.target.value) } : q)) })}>{lines.map((l, i) => <option key={i} value={i}>on {l}</option>)}</select></label>
          <Cut label={`Remove ${u.name || word}`} onClick={() => set({ [field]: d[field].filter((q) => q.key !== u.key) })} />
        </div>
      ))}
      {d[field].length < most && <button type="button" className={desk.link} onClick={() => set({ [field]: [...d[field], { key: key(), name: '', line: d.makers.length }] })}>Add a {word}</button>}
    </fieldset>
  )
  return (
    <div className={css.desk}>
      <form className={`${desk.paper} ${own.form}`} onSubmit={(e) => void submit(e)}>
        <Tape at="right" />
        <h2 ref={head} tabIndex={-1}>What can you see on it?</h2>
        <p className={own.lead}>{start === blank ? 'Read the markings under a bright light. Leave out what you are not sure of.' : 'This came from your photo. Compare it with the board, and fill in the gaps.'}</p>
        <div className={css.fields}>
          <label className={own.wide}>What is it?<input className={desk.field} value={d.name} maxLength={40} placeholder="Bedside lamp board" onChange={(e) => set({ name: e.target.value })} /></label>
          <div className={css.input}>
            <label>Power comes in at<select className={desk.field} value={d.plug} onChange={(e) => set({ plug: e.target.value, ...(/usb/i.test(e.target.value) && { volts: '5' }) })}>{PLUGS.map((p) => <option key={p}>{p}</option>)}</select></label>
            <label>Volts in<input className={desk.field} value={d.volts} inputMode="decimal" maxLength={6} onChange={(e) => set({ volts: e.target.value })} /></label>
            <label className={css.tick}><input type="checkbox" checked={d.fuse} onChange={(e) => set({ fuse: e.target.checked })} />There is a fuse</label>
          </div>
          <fieldset className={css.many}>
            <legend>Regulators <small>they turn one voltage into a lower one, often three legs and a wide tab</small></legend>
            {d.makers.map((m, i) => (
              <div key={m.key} className={css.maker}>
                <label>Printed on it<input className={desk.field} value={m.marking} maxLength={40} placeholder="AMS1117-3.3" onChange={(e) => maker(m.key, { marking: e.target.value })} /></label>
                <label>Volts in<input className={desk.field} value={m.into} inputMode="decimal" maxLength={6} onChange={(e) => maker(m.key, { into: e.target.value })} /></label>
                <label>Volts out<input className={desk.field} value={m.out} inputMode="decimal" maxLength={6} onChange={(e) => maker(m.key, { out: e.target.value })} /></label>
                <Cut label={`Remove regulator ${m.marking || i + 1}`} onClick={() => cutMaker(i)} />
              </div>
            ))}
            {d.makers.length < 4 && <button type="button" className={desk.link} onClick={() => set({ makers: [...d.makers, { key: key(), marking: '', into: d.volts, out: '' }] })}>Add a regulator</button>}
          </fieldset>
          {users('chips', 'Main chips', 'the bigger black squares', 8, 'chip')}
          {users('lights', 'Lights', 'only the ones that show it is on', 4, 'light')}
        </div>
        <p role="alert" className={own.problem}>{problem}</p>
        <div className={own.row}>
          <button className={desk.go} disabled={busy}>{busy ? 'Drawing it' : 'Make the map'}</button>
          <button type="button" className={desk.link} onClick={onBack}>Back</button>
        </div>
      </form>
      <Page d={d} lines={lines} />
    </div>
  )
}

const Cut = ({ label, onClick }: { label: string; onClick: () => void }) => (
  <button type="button" className={own.cut} onClick={onClick} aria-label={label} title="Remove"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 3l10 10M13 3L3 13" /></svg></button>
)

/** The power map in pencil: the plug, and one row for each voltage line. */
function Page({ d, lines }: { d: Draft; lines: string[] }) {
  const rows = lines.map((line, i) => ({ line, maker: d.makers[i - 1], users: [...d.chips.filter((c) => c.line === i).map((c) => ({ ...c, light: false })), ...d.lights.filter((c) => c.line === i).map((c) => ({ ...c, light: true }))] }))
  const from = sources(d)
  const down = Math.max(0, ...from.map((f, i) => (f === 0 ? i + 1 : 0)))
  const high = 118 + rows.length * 84
  const cut = (text: string, most: number) => (text.length > most ? `${text.slice(0, most - 1)}…` : text)
  return (
    <figure className={css.page}>
      <svg viewBox={`0 0 520 ${Math.max(high, 400)}`} role="img" aria-label={`Your map so far: ${rows.length} voltage ${rows.length === 1 ? 'line' : 'lines'}, ${d.chips.length} chips.`}>
        <g fill="none" stroke="#1d3a6e" strokeWidth="2.200" strokeLinecap="round" strokeLinejoin="round">
          <path d="M22 78c1-2 60-2 62 0s1 38-1 40-59 2-61 0-1-38 0-40z" /><path d="M34 88v20M44 88v20" />
          <path d={`M84 98H${d.fuse ? 104 : 136}`} />
          {d.fuse && <path d="M104 98c5-14 11-14 16 0s11 14 16 0" />}
          <path d={`M136 98V${98 + down * 84}`} />
          {rows.map((r, i) => {
            const y = 98 + i * 84
            return (
              <g key={i}>
                {r.maker && <>{from[i - 1] === 0 ? <path d={`M136 ${y}H154`} /> : from[i - 1] === null ? null
                  : <><path d={`M262 ${98 + from[i - 1]! * 84}V${y - 31}H146V${y}H154`} /><circle cx="262" cy={98 + from[i - 1]! * 84} r="3" fill="#1d3a6e" /></>}<path d={`M154 ${y - 19}c30-2 64-1 92 0 1 12 1 26 0 39-30 1-62 1-92 0-1-13-1-27 0-39z`} fill="#fdfbf2" /></>}
                <path d={`M${r.maker ? 246 : 136} ${y}H${276 + Math.max(0, Math.min(r.users.length, 3) - 1) * 80 + (r.users.length ? 34 : 0)}`} />
                {r.users.slice(0, 3).map((u, k) => (
                  <g key={k} transform={`translate(${310 + k * 80} ${y})`}>
                    <path d="M0 0V13" />
                    {u.light ? <><path d="M-10 13H10L0 30zM-10 30H10" fill="#fff3a8" /><path d="M14 16l8-6M16 24l8-5" /></> : <path d="M-34 13c22-1 46-1 68 0 1 9 1 19 0 28-22 1-46 1-68 0-1-9-1-19 0-28z" fill="#fdfbf2" />}
                  </g>
                ))}
              </g>
            )
          })}
        </g>
        <g fontFamily="var(--hand)" fill="#1d3a6e" fontSize="17">
          <text x="22" y="42" fontSize="25">{cut(d.name || 'My board', 34)}</text>
          <text x="22" y="140" fontSize="16">{d.plug}</text>
          {rows.map((r, i) => {
            const y = 98 + i * 84
            return (
              <g key={i}>
                {r.maker && <text x="200" y={y + 6} textAnchor="middle" fontSize="15">{cut(r.maker.marking || '?', 12)}</text>}
                <text x={r.maker ? 252 : 144} y={y - 7} fill="#b0301c">{r.maker ? `${r.maker.out || '?'} V` : `${d.volts || '?'} V in`}</text>
                {r.users.slice(0, 3).map((u, k) => <text key={k} x={310 + k * 80} y={u.light ? y + 46 : y + 32} textAnchor="middle" fontSize="14">{cut(u.name || '?', 10)}</text>)}
                {r.users.length > 3 && <text x="510" y={y - 7} textAnchor="end" fontSize="15">and {r.users.length - 3} more</text>}
              </g>
            )
          })}
        </g>
      </svg>
      <figcaption>This is your map, not the maker’s. The bench adds the small parts nearly every board has: a capacitor on each line and a resistor by each light.</figcaption>
    </figure>
  ) as ReactNode
}
