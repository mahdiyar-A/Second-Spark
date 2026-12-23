import { useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../api/client'
import type { Compared, PairKind, PairRow } from '../api/types'
import { useGame } from '../case/game'
import { Tape } from '../ui/bits'
import desk from '../hall/Desk.module.css'
import { Gadget } from './Gadget'
import { example, readSpot, restore, suggested, toPair, type Spot } from './spots'
import css from './Compare.module.css'

const KEEP = 'second-spark.compare'
const load = () => { try { return restore(localStorage.getItem(KEEP)) } catch { return suggested() } }
const STAMP: Record<PairRow['state'], string> = { same: 'Same', short: 'Short', open: 'No path', missing: 'No power', low: 'Lower', high: 'Higher' }

/** For a gadget with no design file: the working one is the drawing. */
export function Compare() {
  const [spots, setSpots] = useState<Spot[]>(load)
  const [before, setBefore] = useState<Spot[] | null>(null) // what the example or a fresh slip replaced
  const [found, setFound] = useState<{ for: string; got: Compared } | null>(null)
  const [problem, setProblem] = useState('')
  const [on, setOn] = useState<string | null>(null)
  const added = useRef<string | null>(null)
  const slip = useRef<HTMLDivElement>(null)

  useEffect(() => { try { localStorage.setItem(KEEP, JSON.stringify(spots)) } catch { /* a private window forgets them */ } }, [spots])

  const ready = spots.flatMap((s) => { const pair = toPair(s); return pair ? [{ id: s.id, pair }] : [] })
  const asked = JSON.stringify(ready.map((r) => r.pair))
  useEffect(() => {
    let old = false
    const id = setTimeout(() => {
      api.compare(JSON.parse(asked)).then(
        (got) => { if (!old) { setFound({ for: asked, got }); setProblem('') } },
        (error: unknown) => { if (!old) setProblem(error instanceof ApiError ? error.message : 'These readings could not be compared.') },
      )
    }, 260)
    return () => { old = true; clearTimeout(id) }
  }, [asked])

  const rowOf = (id: string) => found?.for === asked ? found.got.rows[ready.findIndex((r) => r.id === id)] : undefined
  const change = (id: string, with_: Partial<Spot>) => setSpots(spots.map((s) => (s.id === id ? { ...s, ...with_ } : s)))
  const replace = (next: Spot[]) => {
    if (spots.some((s) => s.good || s.bad || s.at === null)) setBefore(spots)
    setSpots(next)
  }
  const add = () => {
    const id = `x${Date.now()}`
    added.current = id
    setSpots([...spots, { id, at: null, name: '', kind: 'diode', good: '', bad: '' }])
  }
  useEffect(() => {
    if (!added.current) return
    slip.current?.querySelector<HTMLInputElement>(`[data-spot="${added.current}"] input`)?.focus()
    added.current = null
  }, [spots])

  const states = Object.fromEntries(spots.flatMap((s) => { const row = rowOf(s.id); return s.at !== null && row ? [[s.at, row.state === 'same' ? 'same' : 'odd']] : [] })) as Record<number, 'same' | 'odd'>
  const shown = spots.flatMap((s) => (s.at === null ? [] : [s.at]))
  const lit = spots.find((s) => s.id === on)?.at ?? null
  return (
    <div className={css.desk}>
      <div className={css.left}>
        <div className={css.pair}>
          <figure><Tape at="top" /><Gadget lit={lit} shown={shown} title="The working board, with the suggested spots numbered" /><figcaption>Good one</figcaption></figure>
          <figure data-bad><Tape at="top" /><Gadget lit={lit} shown={shown} states={states} title="The broken board, with the same spots" /><figcaption>Bad one</figcaption></figure>
        </div>
        <section className={css.verdict} aria-live="polite" aria-label="What the readings say">
          <h2>{found?.got.headline ?? 'Read the same point on both boards to begin.'}</h2>
          <ol>{found?.got.next.map((n) => <li key={n}>{n}</li>)}</ol>
        </section>
        {!!found?.got.rows.length && <Known />}
      </div>
      <div className={`${desk.paper} ${css.slip}`} ref={slip}>
        <Tape at="right" />
        <h2>Your readings</h2>
        <p className={css.safe}><i aria-hidden="true" /><span>Unplug both boards for diode and ohms. Only volts needs power. Keep the black probe on ground, such as the metal of the USB plug.</span></p>
        <div className={css.rows} role="group" aria-label="Spots to compare">
          <div className={css.names} aria-hidden="true"><span>Spot</span><span>Meter on</span><span>Good one</span><span>Bad one</span><span /></div>
          {spots.map((s, i) => {
            const row = rowOf(s.id)
            const name = s.name || `Spot ${i + 1}`
            const wrong = (['good', 'bad'] as const).map((side) => { const v = readSpot(s[side], s.kind); return v && 'problem' in v ? v.problem : '' })
            const missing = !s.name.trim() && (s.good || s.bad) ? 'Give this spot a name.' : ''
            return (
              <div key={s.id} className={css.row} data-spot={s.id} data-state={row?.state} onFocus={() => setOn(s.id)} onPointerEnter={() => setOn(s.id)}>
                <span className={css.spot}><b data-odd={row && row.state !== 'same' ? '' : undefined}>{i + 1}</b><input className={desk.field} value={s.name} maxLength={60} aria-label={`Name of spot ${i + 1}`} placeholder="Where you measure" onChange={(e) => change(s.id, { name: e.target.value })} /></span>
                <select className={desk.field} value={s.kind} aria-label={`Meter setting for ${name}`} onChange={(e) => change(s.id, { kind: e.target.value as PairKind })}><option value="diode">Diode</option><option value="ohms">Ohms</option><option value="volts">Volts</option></select>
                {(['good', 'bad'] as const).map((side, k) => (
                  <input key={side} className={`${desk.field} ${css.value}`} value={s[side]} aria-label={`${name}, ${side} board`} aria-invalid={!!wrong[k]} aria-describedby={wrong[k] ? `${s.id}-note` : undefined}
                    placeholder={s.kind === 'ohms' ? '4.7k' : s.kind === 'volts' ? '3.3' : '0.52'} autoComplete="off" onChange={(e) => change(s.id, { [side]: e.target.value })} />
                ))}
                <button className={css.cut} onClick={() => setSpots(spots.filter((q) => q.id !== s.id))} aria-label={`Remove ${name}`} title="Remove"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 3l10 10M13 3L3 13" /></svg></button>
                <p id={`${s.id}-note`} className={css.note} data-wrong={wrong[0] || wrong[1] || missing ? '' : undefined}>
                  {wrong[0] || wrong[1] || missing || (row && <><b className={css.stamp} data-same={row.state === 'same' || undefined}>{STAMP[row.state]}</b>{row.note}</>)}
                </p>
              </div>
            )
          })}
        </div>
        <p role="alert" className={desk.bad}>{problem}</p>
        <div className={css.foot}>
          <button className={desk.plain} disabled={spots.length >= 40} onClick={add}>Add a spot</button>
          <button className={desk.link} onClick={() => replace(example())}>Show me an example</button>
          <button className={desk.link} onClick={() => replace(suggested())}>Start over</button>
          {before && <button className={desk.link} onClick={() => { setSpots(before); setBefore(null) }}>Bring back the last slip</button>}
          {!before && <span>OL means no path. Type it as OL.</span>}
        </div>
      </div>
    </div>
  )
}

/** With readings on the slip, the board's own design would say much more than a comparison can. */
function Known() {
  const { dispatch } = useGame()
  return <p className={css.known}>Do you know what board it is? If it is in the drawer, the bench knows what every spot should read. <button className={desk.link} onClick={() => dispatch({ type: 'desk', desk: 'library' })}>Look for it in the drawer</button></p>
}
