import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { BoardView, Spot } from '../api/types'
import { camera } from '../board/camera'
import { centre } from '../board/geometry'
import { setHover } from '../board/hover'
import { Figure } from '../suspects/Figure'
import { Close } from '../ui/bits'
import { healthyValue, lineOf, linesOf, sayValue, spotFor, type Focus, type LineRow } from './logic'
import { CorrectIt } from './Correct'
import css from './Tag.module.css'
import type { Bench } from './useWork'

interface Props {
  board: BoardView; view: BoardView; bench: Bench; at: Focus; dock: 'left' | 'right'
  onFocus: (at: Focus | null) => void
  onSpot: (id: string) => void
  onBreak: (part: string) => void
  onAsk: (at: Focus) => void
  onMend: (part: string) => void
}

/** The tag on a string for whatever was picked: what it is, what it is joined to, and what a healthy one reads there. */
export function Tag({ board, view, bench, at, dock, onFocus, onSpot, onBreak, onAsk, onMend }: Props) {
  const { spots, work, stick } = bench
  const box = useRef<HTMLElement>(null)
  const part = at.kind === 'part' ? board.parts.find((p) => p.ref === at.id) : undefined
  const line = useMemo(() => (at.kind === 'net' ? lineOf(board, spots, at.id) : null), [at, board, spots])
  const rows = useMemo(() => (at.kind === 'part' ? linesOf(board, spots, at.id) : []), [at, board, spots])
  const own = spots.filter((s) => (at.kind === 'part' ? s.part === at.id : s.net === at.id && (s.part || s.id.includes('@'))))
  const best = spotFor(board, spots, at, work.readings)
  const note = work.notes.find((q) => q.part === at.id)?.text ?? ''
  const [writing, setWriting] = useState(false)
  const taken = (s: Spot) => work.readings.find((r) => r.id === s.id)
  useEffect(() => { box.current?.scrollTo({ top: 0 }) }, [at])
  const value = (s: Spot | null) => {
    if (!s) return <span className={css.blank}>not known</span>
    const mine = taken(s)
    return <button className={css.value} onClick={() => onSpot(s.id)} title={`${s.label}. ${s.why}. Press to type your reading.`} aria-label={`${s.label}: a healthy board reads ${s.sure ? '' : 'about '}${s.healthy}. Type my reading`}>{healthyValue(s)}{mine && <small>yours {sayValue(mine.value, s.unit)}</small>}</button>
  }
  if (!part && !line) return null
  const name = part?.ref ?? line!.label
  return (
    <>
      <Cord view={view} at={at} dock={dock} />
      <section ref={box} className={css.tag} data-dock={dock} role="dialog" aria-label={`${name}, details`} tabIndex={-1}>
        <i className={css.eye} aria-hidden="true" />
        <Close onClick={() => onFocus(null)} label="Put the tag away" />
        <header>
          {part && <Figure kind={part.kind} value={part.value} name={part.ref} />}
          <div><h2>{name}</h2><p>{part ? <code>{part.value}</code> : line!.role === 'ground' ? 'The 0 V side of the board' : line!.role === 'power' ? 'A power line' : 'A signal line'}</p></div>
        </header>
        {part?.job && <p className={css.job}>{part.job}</p>}
        {part ? (
          <>
            {own.map((s) => <p key={s.id} className={css.own}><span>{s.label}</span>{value(s)}</p>)}
            <h3>What it is joined to</h3>
            <table>
              <thead><tr><th scope="col">Line</th><th scope="col">Volts</th><th scope="col">Ohms to ground</th></tr></thead>
              <tbody>{rows.map((row) => <Joined key={row.net} row={row} value={value} onFocus={onFocus} />)}</tbody>
            </table>
          </>
        ) : (
          <>
            <h3>{line!.role === 'ground' ? 'Every reading is measured against this line' : 'A healthy board reads'}</h3>
            {line!.role !== 'ground' && <><p className={css.own}><span>Volts, power on</span>{value(line!.volts)}</p><p className={css.own}><span>Ohms to ground, power off</span>{value(line!.ohms)}</p></>}
            {own.map((s) => <p key={s.id} className={css.own}><span>{s.label.replace(/^Voltage: /, '')}</span>{value(s)}</p>)}
            {[line!.volts, line!.ohms].some((s) => s && !s.sure) && <p className={css.fine}>“About” means a chip can move this while a program runs.</p>}
            <h3>On this line</h3>
            <Refs refs={line!.others} onFocus={onFocus} most={60} />
          </>
        )}
        {part && rows.some((q) => (q.volts && !q.volts.sure) || (q.ohms && !q.ohms.sure)) && <p className={css.fine}>“About” means a chip can move this while a program runs.</p>}
        <div className={css.acts}>
          {best && <button className={css.type} onClick={() => onSpot(best.id)}>Type my reading</button>}
          {part && <button onClick={() => onMend(part.ref)}>How do I fix this?</button>}
          {part && <button onClick={() => onBreak(part.ref)}>What if it fails?</button>}
          <button onClick={() => onAsk(at)}>Ask about it</button>
        </div>
        {part && (writing || note ? (
          <label className={css.note}>My note on {part.ref}
            <textarea key={at.id} rows={2} maxLength={160} defaultValue={note} autoFocus={writing} placeholder="Looks burnt" onBlur={(e) => { setWriting(false); if (e.target.value.trim() !== note) stick(part.ref, e.target.value) }}
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); e.currentTarget.blur() } }} />
          </label>
        ) : <button className={css.stick} onClick={() => setWriting(true)}>Stick a note on {part.ref}</button>)}
        <CorrectIt board={board} spots={spots} at={at} className={css.stick} />
      </section>
    </>
  )
}

function Joined({ row, value, onFocus }: { row: LineRow; value: (s: Spot | null) => React.ReactNode; onFocus: (at: Focus) => void }) {
  return (
    <>
      <tr onPointerEnter={() => setHover({ net: row.net, part: null })} onPointerLeave={() => setHover({ net: null })}>
        <th scope="row" colSpan={row.role === 'ground' ? 1 : 3}><button className={css.line} data-role={row.role} onClick={() => onFocus({ kind: 'net', id: row.net })} onFocus={() => setHover({ net: row.net, part: null })} onBlur={() => setHover({ net: null })}><i />{row.label}</button></th>
        {row.role === 'ground' && <td colSpan={2} className={css.blank}>0 V, measure from here</td>}
      </tr>
      {row.role !== 'ground' && <tr className={css.with}><td><Refs refs={row.others} onFocus={onFocus} most={5} /></td><td>{value(row.volts)}</td><td>{value(row.ohms)}</td></tr>}
    </>
  )
}

function Refs({ refs, onFocus, most }: { refs: string[]; onFocus: (at: Focus) => void; most: number }) {
  const [all, setAll] = useState(false)
  const shown = all ? refs : refs.slice(0, most)
  return (
    <span className={css.refs}>
      {shown.map((ref) => <button key={ref} onClick={() => onFocus({ kind: 'part', id: ref })} onPointerEnter={() => setHover({ part: ref, net: null })} onPointerLeave={() => setHover({ part: null })}
        onFocus={() => setHover({ part: ref, net: null })} onBlur={() => setHover({ part: null })}>{ref}</button>)}
      {shown.length < refs.length && <button onClick={() => setAll(true)}>{refs.length - most} more</button>}
    </span>
  )
}

/** The string from the tag to the thing it belongs to. */
function Cord({ view, at, dock }: { view: BoardView; at: Focus; dock: 'left' | 'right' }) {
  const path = useRef<SVGPathElement>(null)
  const end = useMemo(() => {
    const part = view.parts.find((p) => p.ref === at.id)
    if (at.kind === 'part') return part ? centre(part) : null
    const pads = view.parts.flatMap((p) => p.pads.filter((q) => q.net === at.id))
    const best = pads.sort((a, b) => (dock === 'left' ? a.x - b.x : b.x - a.x))[0]
    return best ? [best.x, best.y] as [number, number] : null
  }, [view, at, dock])
  useLayoutEffect(() => {
    if (!end) { path.current?.setAttribute('d', ''); return }
    return camera.subscribe(() => {
      const eye = document.querySelector(`.${css.eye}`)?.getBoundingClientRect()
      if (!eye) return
      const [x, y] = camera.toScreen(...end)
      const [a, b] = [eye.x + eye.width / 2, eye.y + eye.height / 2]
      path.current?.setAttribute('d', `M${a} ${b}C${a + (x - a) * 0.35} ${b - 26} ${x + (a - x) * 0.25} ${y - 30} ${x} ${y}`)
    })
  }, [end])
  return <svg className={css.cord} aria-hidden="true"><path ref={path} /></svg>
}
