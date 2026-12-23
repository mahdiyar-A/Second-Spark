import type { BoardView } from '../api/types'
import { setHover } from '../board/hover'
import { Figure } from '../suspects/Figure'
import { Plain, Tape } from '../ui/bits'
import { Ammeter, Damage, Roll } from '../workshop/TinkerArt'
import { faultWords } from '../workshop/tinkerLogic'
import tinker from '../workshop/Tinker.module.css'
import type { Twin } from './useWhatIf'
import css from './WhatIf.module.css'

/** Pick a part, pick how it fails. */
export function Break({ board, twin, onPick, onHide }: { board: BoardView; twin: Twin; onPick: (part: string) => void; onHide: () => void }) {
  const { faults, part, broken, breakIt, mend, chance } = twin
  const picked = board.parts.find((p) => p.ref === part)
  const ways = faults.find((f) => f.part === part)
  return (
    <div className={css.column}>
      <section className={tinker.tags} aria-label="Ways it can fail">
        <Tape at="top" />
        {picked ? (
          <>
            <header><Figure kind={picked.kind} value={picked.value} name={picked.ref} /><div><h2>What if {picked.ref} fails?</h2><p><code>{picked.value}</code></p></div></header>
            {ways ? (
              <ul key={picked.ref}>
                {ways.modes.map((m) => {
                  const on = broken?.part === picked.ref && broken.mode === m.mode
                  return <li key={m.mode}><button aria-pressed={on} onClick={() => (on ? mend() : void breakIt(picked.ref, m.mode))}><Damage mode={m.mode} /><span>{faultWords(m.label, picked.ref)}</span></button></li>
                })}
              </ul>
            ) : <p className={tinker.none}>The simulation has no believable way for {picked.ref} to fail. Pick one of the parts below.</p>}
          </>
        ) : <p className={tinker.none}><b>Pick a part.</b> Press one on the board or below, then choose how it fails. Every reading is worked out again, so you can see if it looks like your board.</p>}
        <div className={css.acts}>
          {broken ? <button className={css.main} onClick={mend}>Mend it</button> : <button className={ways ? css.side : css.main} disabled={!faults.length} onClick={chance}>{ways ? 'Choose for me' : 'Fail something for me'}</button>}
          {broken && <button className={css.side} onClick={chance}>Another fault</button>}
        </div>
        {broken && <button className={css.plain} onClick={onHide}>Hide this fault, to try finding it yourself or to send to someone</button>}
      </section>
      <section className={tinker.box} aria-label="Parts that can fail">
        <h2>Parts that can fail <span>{faults.length}</span></h2>
        <ul>
          {faults.map((f) => {
            const own = board.parts.find((p) => p.ref === f.part)
            return (
              <li key={f.part}>
                <button aria-pressed={part === f.part} data-broken={broken?.part === f.part || undefined} aria-label={`${f.part}, ${f.kind}, ${own?.value ?? ''}. ${f.modes.length} ${f.modes.length === 1 ? 'way' : 'ways'} to fail`}
                  onClick={() => onPick(f.part)} onPointerEnter={() => setHover({ part: f.part, net: null })} onPointerLeave={() => setHover({ part: null })}
                  onFocus={() => setHover({ part: f.part, net: null })} onBlur={() => setHover({ part: null })}>
                  <Figure kind={f.kind} value={own?.value ?? ''} name={f.part} /><b>{f.part}</b>
                </button>
              </li>
            )
          })}
        </ul>
      </section>
    </div>
  )
}

/** What the fault does to every reading, in the order of a printed roll. */
export function Changed({ twin }: { twin: Twin }) {
  const { broken, base, lit, wasLit, setLook } = twin
  const moved = broken?.readings.filter((r) => r.changed) ?? []
  const rest = (broken ?? base)?.readings.length ?? 0
  const noticed = broken?.symptoms.filter((q) => q.on) ?? []
  const lights = broken ? sayLights([...wasLit], lit) : null
  const words = (text: string) => /[a-z]{3}/i.test(text)
  const show = broken ?? base
  return (
    <div className={css.changed}>
      <Ammeter before={show?.amps.before ?? 0} now={(broken ? show?.amps.after : show?.amps.before) ?? 0} />
      {!broken ? <p className={css.idle}>{rest ? `This is a simulated twin of the board, healthy and running. Fail a part and the readings that move, out of ${rest}, are printed here.` : 'Warming up.'}</p> : (
        <>
          <h2>{broken.label}</h2>
          <p><Plain text={broken.lesson.startsWith(`${broken.part}: `) ? broken.lesson.slice(broken.part.length + 2) : broken.lesson} /></p>
          <p className={css.notice}><b>You would notice:</b> {noticed.length ? <span>{noticed.map((q) => q.label).join('. ')}.</span> : 'nothing. Only the meter can tell.'}{lights && ` ${lights}`}</p>
          <table className={css.roll}>
            <thead><tr><th scope="col">Reading</th><th scope="col">Was</th><th scope="col">Now</th></tr></thead>
            <tbody>
              {moved.map((r) => (
                <tr key={r.test_id} data-bad={!r.ok || undefined} onPointerEnter={() => setLook(r)} onPointerLeave={() => setLook(null)}>
                  <th scope="row">{r.points.length ? <button onFocus={() => setLook(r)} onBlur={() => setLook(null)} onClick={() => setLook(r)} title="Show where the probes go">{r.label}</button> : r.label}</th>
                  <td data-say={words(r.before) || undefined}>{r.before}</td>
                  <td data-say={words(r.after) || undefined}><Roll now={r.after} was={r.before} /><span className="sr">{r.ok ? ', still in the healthy range' : ', out of range'}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className={css.rest}>{moved.length ? `The other ${rest - moved.length} stay the same.` : `None of the ${rest} readings moved.`}</p>
        </>
      )}
      <p className="sr" role="status" aria-live="polite">{broken ? `${broken.label}. ${moved.length} readings changed.` : ''}</p>
    </div>
  )
}

function sayLights(before: string[], after: string[]): string | null {
  const off = before.filter((q) => !after.includes(q))
  const on = after.filter((q) => !before.includes(q))
  const one = (list: string[], end: string) => `${list.join(' and ')} ${list.length > 1 ? 'have' : 'has'} ${end}.`
  return [off.length ? one(off, 'gone dark') : '', on.length ? one(on, 'come on') : ''].filter(Boolean).join(' ') || null
}
