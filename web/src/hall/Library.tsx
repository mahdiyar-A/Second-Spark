import { memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type FormEvent, type KeyboardEvent } from 'react'
import { api, ApiError } from '../api/client'
import { ownBoards } from '../api/packs'
import type { Found, ShelfBoard } from '../api/types'
import { BoardPicture } from '../board/BoardArt'
import { useGame } from '../case/game'
import type { From } from '../case/reducer'
import { writtenBy } from '../partner/talk'
import { still } from '../ui/motion'
import { sound } from '../ui/sound'
import desk from './Desk.module.css'
import css from './Library.module.css'
import { Mini } from './Mini'
import { divide, half, ownLot, search, step, YOURS, type By, type Lot } from './shelf'

let stock: ShelfBoard[] | null = null // the drawer stays as it was left when somebody comes back from the bench
const left = { typed: '', by: 'kind' as By, only: '', at: null as string | null, scroll: 0, found: null as (Found & { asked: string }) | null }

/** The first drawer: every board whose design is known, lying at one scale, and a full ticket for the one picked. */
export function Library() {
  const { s, dispatch, work } = useGame()
  const [boards, setBoards] = useState(stock)
  const [mine, setMine] = useState<Lot[]>([])
  const [typed, setTyped] = useState(left.typed)
  const [by, setBy] = useState<By>(left.by)
  const [only, setOnly] = useState(left.only)
  const [at, setAt] = useState(left.at)
  const [found, setFound] = useState(left.found)
  const [looking, setLooking] = useState(false)
  const [problem, setProblem] = useState('')
  const [going, setGoing] = useState(false)
  const bed = useRef<HTMLDivElement>(null)
  const desktop = useRef<HTMLDivElement>(null)
  const picture = useRef<HTMLDivElement>(null)
  useEffect(() => { Object.assign(left, { typed, by, only, at, found }) }, [typed, by, only, at, found])

  const load = useCallback(() => {
    api.library().then((got) => { stock = got; setBoards(got); setProblem('') }, (error: unknown) => {
      if (error instanceof ApiError && error.status === 0) dispatch({ type: 'down' })
      else setProblem('The drawer could not be opened.')
    })
  }, [dispatch])
  useEffect(() => { if (!stock) load() }, [load])
  useEffect(() => { void ownBoards().then((all) => setMine(all.map(ownLot))) }, [s.own])
  useLayoutEffect(() => {
    const el = bed.current
    if (el && boards) el.scrollTop = left.scroll
    return () => { if (el) left.scroll = el.scrollTop }
  }, [boards])

  const all = useMemo(() => [...mine, ...(boards ?? [])], [mine, boards])
  const hits = useMemo(() => search(all, typed), [all, typed])
  const forward = useMemo(() => (found?.matches ?? []).flatMap((m) => { const lot = all.find((b) => b.id === m.id); return lot ? [{ lot, why: m.why }] : [] }), [found, all])
  const tabs = useMemo(() => divide(all, by), [all, by])
  const sections = useMemo(() => {
    const out = new Set(forward.map((f) => f.lot.id))
    // Once boards were looked for by description, the drawer behind them shows everything else again.
    const lots = (found ? all : hits).filter((b) => !out.has(b.id))
    return divide(lots, by).filter((g) => !only || found || typed.trim() || g.name === only)
  }, [all, hits, forward, found, by, only, typed])
  const shown = sections.reduce((n, g) => n + g.lots.length, 0) + forward.length
  const picked = all.find((b) => b.id === at) ?? null
  const first = forward[0]?.lot.id ?? sections[0]?.lots[0]?.id
  const lost = !found && !!typed.trim() && !hits.length // nothing fits what is typed so far
  const onShow = picked && (forward.some((f) => f.lot.id === at) || sections.some((g) => g.lots.some((b) => b.id === at)))
  const stop = onShow ? at : first // the one board that Tab lands on

  const type = (text: string) => {
    setTyped(text)
    setFound(null)
    setProblem('')
    const best = text.trim() ? search(all, text)[0] : null
    if (best) setAt(best.id)
    bed.current?.scrollTo({ top: 0 })
  }
  const look = (e: FormEvent) => {
    e.preventDefault()
    const text = typed.trim()
    if (!text || looking) return
    setLooking(true)
    setProblem('')
    api.findBoard(text.slice(0, 300)).then((got) => {
      setFound({ ...got, asked: text })
      if (got.matches[0]) setAt(got.matches[0].id)
      sound.print()
      bed.current?.scrollTo({ top: 0 })
      requestAnimationFrame(() => bed.current?.scrollIntoView({ block: 'nearest', behavior: still() ? 'auto' : 'smooth' }))
    }, (error: unknown) => {
      if (error instanceof ApiError && error.status === 0) dispatch({ type: 'down' })
      else setProblem(error instanceof ApiError && error.status !== 404 ? error.message : 'Looking by description does not work right now. A name, a maker or a chip still does.')
    }).finally(() => setLooking(false))
  }

  const pick = useCallback((id: string) => setAt(id), [])
  const go = useCallback((id: string) => {
    setAt(id)
    setGoing(true)
    void work(id, () => whereIs(picture.current)).finally(() => setGoing(false))
  }, [work])
  const keys = (e: KeyboardEvent) => {
    const here = (e.target as Element).closest<HTMLElement>('[data-lot]')
    if (!here || !bed.current) return
    const lots = [...bed.current.querySelectorAll<HTMLElement>('[data-lot]')]
    const boxes = lots.map((el) => { const r = el.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height } })
    const to = step(boxes, lots.indexOf(here), e.key)
    if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End'].includes(e.key)) e.preventDefault()
    if (to < 0 && e.key === 'ArrowUp') return document.getElementById('which-board')?.focus()
    lots[to]?.focus()
  }
  useEffect(() => {
    const slash = (e: globalThis.KeyboardEvent) => {
      if (e.key !== '/' || e.metaKey || e.ctrlKey || (e.target as Element).closest('input, textarea, select')) return
      e.preventDefault()
      document.getElementById('which-board')?.focus()
    }
    window.addEventListener('keydown', slash)
    return () => window.removeEventListener('keydown', slash)
  }, [])

  return (
    <div className={css.desk} ref={desktop}>
      <form className={css.ask} onSubmit={look} role="search">
        <label htmlFor="which-board">Which board is it?</label>
        <span className={css.line}>
          <input id="which-board" value={typed} maxLength={300} autoComplete="off" spellCheck={false} placeholder="Describe your board or type its name" onChange={(e) => type(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'ArrowDown') { e.preventDefault(); bed.current?.querySelector<HTMLElement>('[data-lot][tabindex="0"]')?.focus() } if (e.key === 'Escape' && typed) { e.stopPropagation(); type('') } }} />
          {typed && <button type="button" className={css.wipe} onClick={() => { type(''); document.getElementById('which-board')?.focus() }} aria-label="Clear"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 3l10 10M13 3L3 13" /></svg></button>}
        </span>
        <button className={desk.plain} disabled={!typed.trim() || looking}>{looking ? 'Looking' : 'Look for it'}</button>
        <p className={css.other}><b>Not in the drawer?</b><span><button type="button" className={desk.link} onClick={() => dispatch({ type: 'desk', desk: 'own' })}>Upload its file</button> or <button type="button" className={desk.link} onClick={() => dispatch({ type: 'desk', desk: 'compare' })}>compare it</button></span></p>
      </form>

      <section className={css.cabinet} aria-label="Board library">
        <div className={css.rail}>
          <div className={css.front}>
            <Holder shown={shown} all={all.length} ready={!!boards} />
            <button className={css.slide} role="switch" aria-checked={by === 'maker'} aria-label="Divide by maker instead of by kind" data-by={by} onClick={() => { sound.click(); setOnly(''); setBy(by === 'kind' ? 'maker' : 'kind') }}><span>kind</span><i aria-hidden="true" /><span>maker</span></button>
          </div>
          <div className={css.tabs} role="group" aria-label={by === 'kind' ? 'Show one kind' : 'Show one maker'}>
            <button aria-pressed={!only} onClick={() => { setOnly(''); if (typed || found) type('') }}>All</button>
            {tabs.map((t) => <button key={t.name} data-mine={t.name === YOURS || undefined} aria-pressed={only === t.name} onClick={() => { if (typed || found) type(''); setOnly(only === t.name ? '' : t.name); bed.current?.scrollTo({ top: 0 }) }}>{t.name} <i>{t.lots.length}</i></button>)}
          </div>
        </div>
        <div className={css.bed} ref={bed} onKeyDown={keys}>
          {!boards && !problem && <p className={css.empty}>Opening the drawer</p>}
          {found && (
            <section className={css.forward} aria-label="Boards that fit your words">
              <header><h3>{forward.length > 1 ? 'It could be one of these' : forward.length ? 'It could be this one' : 'No board here fits that'}</h3><p>{found.text} <small>{writtenBy(found.source)}</small></p></header>
              {forward.length > 0 && <div className={css.lots}>{forward.map(({ lot, why }) => <Card key={lot.id} lot={lot} why={why} on={at === lot.id} stop={stop === lot.id} onPick={pick} onGo={go} />)}</div>}
            </section>
          )}
          {problem && <p className={css.empty} role="alert">{problem} {!boards && <button className={css.again} onClick={load}>Try again</button>}</p>}
          {boards && lost && !problem && <p className={css.empty}><b>No board has that in its name.</b> Press Enter and it is looked for by what you wrote.</p>}
          {sections.map((g) => (
            <section key={g.name} className={css.section} aria-label={g.name}>
              <h3 className={css.plate} data-mine={g.name === YOURS || undefined}><span>{g.name}</span></h3>
              <div className={css.lots}>{g.lots.map((lot) => <Card key={lot.id} lot={lot} on={at === lot.id} stop={stop === lot.id} onPick={pick} onGo={go} />)}</div>
            </section>
          ))}
          {boards && shown > 0 && <Leftovers />}
        </div>
        <Ruler />
      </section>

      <Twine box={desktop} bed={bed} at={onShow ? at : null} />
      <aside className={css.side} aria-label="The board you picked">
        {picked && !lost ? <Picked key={picked.id} lot={picked} going={going} picture={picture} onGo={() => go(picked.id)} /> : <Blank />}
      </aside>
      <p className="sr" role="status">{looking ? 'Looking through the drawer' : found ? found.text : typed.trim() ? `${hits.length} ${hits.length === 1 ? 'board fits' : 'boards fit'}` : ''}</p>
    </div>
  )
}

/** Where the picture of the board lies on the screen, without the margin round it. */
function whereIs(box: HTMLElement | null): From | null {
  const svg = box?.querySelector('svg')
  if (!svg) return null
  const r = svg.getBoundingClientRect()
  const v = svg.viewBox.baseVal
  const k = Math.min(r.width / v.width, r.height / v.height)
  const [w, h] = [(v.width + 2 * v.x) * k, (v.height + 2 * v.y) * k]
  return r.width ? { x: r.x + (r.width - w) / 2, y: r.y + (r.height - h) / 2, w, h } : null
}

interface CardProps { lot: Lot; why?: string; on: boolean; stop: boolean; onPick: (id: string) => void; onGo: (id: string) => void }

const Card = memo(function Card({ lot, why, on, stop, onPick, onGo }: CardProps) {
  const small = half(lot)
  return (
    <button className={css.lot} data-lot={lot.id} data-why={why ? '' : undefined} aria-pressed={on} tabIndex={stop ? 0 : -1} title={why ? undefined : `${lot.name}, ${lot.maker}`}
      onFocus={() => onPick(lot.id)} onClick={(e) => { onPick(lot.id); if (e.detail === 0) onGo(lot.id) }} onDoubleClick={() => onGo(lot.id)}
      aria-label={`${lot.name}. ${lot.mine ? 'Your own board' : `${lot.kind} by ${lot.maker}`}${lot.chip ? `, ${lot.chip}` : ''}.${why ? ` ${why}` : ''} Enter puts it on the bench.`}>
      <span className={css.art} style={{ '--w': lot.width + 1.2, '--h': lot.height + 1.2, '--k': small ? 0.5 : 1 } as CSSProperties}><Mini lot={lot} />{small && <i className={css.half}>half size</i>}</span>
      <span className={css.name}>{lot.name}</span>
      {why && <span className={css.why}>{why}</span>}
    </button>
  )
})

/** What is asked of a newcomer, in three lines, where the board's ticket will hang. */
const Blank = () => (
  <>
    <div className={css.spot}><Lamp /><p>your board goes here</p></div>
    <div className={css.ticket} data-blank>
      <h2>Pick your board first.</h2>
      <ol><li>Find it in the drawer, or describe it.</li><li>On the bench, see what every spot should read.</li><li>Type in what your meter shows. What differs points to the part that failed.</li></ol>
    </div>
  </>
)

const volts = (v: number) => `${+v.toFixed(2)} V`

function Picked({ lot, going, picture, onGo }: { lot: Lot; going: boolean; picture: React.RefObject<HTMLDivElement | null>; onGo: () => void }) {
  const { s, dispatch } = useGame()
  const [more, setMore] = useState(false)
  const view = s.views[lot.id]
  // The full drawing is fetched once the choice has settled, so the bench has it ready as well.
  useEffect(() => {
    if (view) return
    const id = setTimeout(() => { api.board(lot.id).then((got) => dispatch({ type: 'view', view: got }), () => undefined) }, 320)
    return () => clearTimeout(id)
  }, [view, lot.id, dispatch])
  const facts: [string, string][] = [
    ...(lot.chip ? [['Main chip', lot.chip] as [string, string]] : []),
    ['Size', `${+lot.width.toFixed(0)} by ${+lot.height.toFixed(0)} mm`],
    ['Parts', String(lot.parts)], ['Lines', String(lot.nets)],
    ['Powered by', volts(lot.volts)],
    ...(lot.rails.length ? [['Makes', lot.rails.map(volts).join(', ')] as [string, string]] : []),
  ]
  return (
    <>
      <div className={css.spot} data-lit><Lamp /><div ref={picture} className={css.big}>{view ? <BoardPicture board={view} title={`Drawing of ${lot.name}`} /> : <Mini lot={lot} />}</div></div>
      <div className={css.ticket} data-open={more || undefined} data-eyelet>
        <div className={css.words}>
          <header><h2>{lot.name}</h2>{!lot.mine && <span className={css.stamp} data-hand={lot.checked === 'hand' || undefined}>{lot.checked === 'hand' ? 'Checked by hand' : 'Worked out by program'}</span>}</header>
          <p className={css.what}>{lot.mine ? 'You brought this one. It is kept in this browser.' : <>{lot.kind}. {lot.blurb}</>}</p>
          <button className={css.more} aria-expanded={more} onClick={() => setMore(!more)}>{more ? 'Less about it' : 'More about it'}</button>
          <dl>{facts.map(([k, v]) => <div key={k} data-wide={k === 'Main chip' || undefined}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
          <p className={css.how}>{lot.checked === 'hand' ? 'Its healthy values were checked by hand against the design and the data sheets.' : 'Its healthy values were worked out by the program from the design file. Nobody has checked them by hand.'}</p>
          {lot.url && <p className={css.how}>Drawn by {lot.maker}. Licence {lot.licence}. <a href={lot.url} target="_blank" rel="noreferrer">Original files</a></p>}
        </div>
        <button className={desk.go} disabled={going} onClick={onGo}>{going ? 'Bringing it over' : 'Put it on the bench'}</button>
      </div>
    </>
  )
}

/** The card in the holder on the drawer's front. Its number follows what is on show. */
const Holder = ({ shown, all, ready }: { shown: number; all: number; ready: boolean }) => (
  <p className={css.holder}><b>Open boards</b><span>{!ready ? 'counting' : shown === all ? `${all} in here` : `${shown} of ${all}`}</span></p>
)

/** The steel edge is a ruler at the scale of the boards above it. */
const Ruler = () => (
  <div className={css.ruler} aria-hidden="true">
    <svg><defs><pattern id="mm" width="10" height="16" patternUnits="userSpaceOnUse"><path d="M.5 0V9M5.500 0V6" /><path d="M1.500 0V3.500M2.500 0V3.500M3.500 0V3.500M4.500 0V3.500M6.500 0V3.500M7.500 0V3.500M8.500 0V3.500M9.500 0V3.500" strokeWidth=".3" /></pattern></defs><rect width="100%" height="16" fill="url(#mm)" /></svg>
    <span className={css.mark}>Second Spark, drawer 1. Boards at one scale, small marks are 1 mm</span>
  </div>
)

const Lamp = () => (
  <svg className={css.lamp} viewBox="0 0 150 74" aria-hidden="true">
    <path d="M150 5L104 20" stroke="#2b3940" strokeWidth="9" strokeLinecap="round" /><path d="M150 4L104 19" stroke="#8b9a9f" strokeWidth="4" strokeLinecap="round" />
    <circle cx="103" cy="21" r="8" fill="url(#steel)" stroke="#4b5a62" /><path d="M98 21h10" stroke="#39444a" strokeWidth="2" />
    <path d="M62 22C70 8 92 8 100 24L112 52H38z" fill="#c2321f" /><path d="M66 24C72 14 82 12 88 14L70 52H52z" fill="#e8705c" opacity=".55" /><path d="M36 51h78v7H36z" fill="#7d1d10" /><ellipse cx="75" cy="58" rx="33" ry="4.500" fill="#fff3c9" />
  </svg>
)

/** What always ends up at the back of a drawer: a bag of drying beads and a used roll of solder wick. */
const Leftovers = () => (
  <svg className={css.leftovers} viewBox="0 0 230 74" aria-hidden="true">
    <g transform="rotate(-5 60 40)"><path d="M12 16h92v46H12z" fill="#e9eeee" /><path d="M12 16h92v5H12zM12 57h92v5H12z" fill="#cdd6d8" /><path d="M20 21v36M96 21v36" stroke="#cdd6d8" /><text x="58" y="36" textAnchor="middle" fontSize="11" fontWeight="700" fontFamily="var(--text)" fill="#1b4a86">SILICA GEL</text><text x="58" y="49" textAnchor="middle" fontSize="8.500" fontWeight="600" fontFamily="var(--text)" fill="#1b4a86">keeps the boards dry</text></g>
    <path d="M176 60C196 66 214 58 224 66" stroke="#7d4a22" strokeWidth="5" fill="none" /><path d="M176 60C196 66 214 58 224 66" stroke="#d08a4e" strokeWidth="4" strokeDasharray="1.500 1.500" fill="none" /><path d="M212 61.500l12 4.500" stroke="#b9c2c4" strokeWidth="5" />
    <circle cx="160" cy="40" r="25" fill="#f0c33c" /><circle cx="160" cy="40" r="25" fill="none" stroke="#a97d10" strokeWidth="1.500" /><circle cx="160" cy="40" r="16" fill="#b4632a" /><path d="M147 40a13 13 0 0 1 26 0M149.500 40a10.500 10.500 0 0 1 21 0" fill="none" stroke="#e2a26c" strokeWidth="1" /><circle cx="160" cy="40" r="7" fill="#1d282e" />
    <text x="160" y="22" textAnchor="middle" fontSize="7" fontWeight="700" fontFamily="var(--text)" fill="#5c4204">WICK 2.0</text>
  </svg>
)

/** The string from the ticket to its board. It lets go when the board is scrolled out of sight. */
function Twine({ box, bed, at }: { box: React.RefObject<HTMLDivElement | null>; bed: React.RefObject<HTMLDivElement | null>; at: string | null }) {
  const [d, setD] = useState('')
  useEffect(() => {
    const [table, lane] = [box.current, bed.current]
    if (!table || !lane) return
    const draw = () => {
      const from = at ? lane.querySelector(`[data-lot="${CSS.escape(at)}"]:not([data-why]) span`)?.getBoundingClientRect() : null
      const to = table.querySelector('[data-eyelet]')?.getBoundingClientRect()
      const l = lane.getBoundingClientRect()
      if (!from || !to || from.bottom < l.y + 14 || from.y + from.height / 2 > l.bottom - 6) return setD('')
      const o = table.getBoundingClientRect()
      const [x1, y1, x2, y2] = [from.right - o.x - 3, from.y + from.height / 2 - o.y, to.x + 21 - o.x, to.y + 21 - o.y]
      setD(`M${x1} ${y1}C${x1 + 40} ${y1 + 34} ${x2 - 90} ${Math.max(y1, y2) + 50} ${x2} ${y2}`)
    }
    draw()
    const id = setTimeout(draw, still() ? 0 : 230) // once the board has risen
    const watch = new ResizeObserver(draw)
    watch.observe(table)
    lane.addEventListener('scroll', draw, { passive: true })
    return () => { clearTimeout(id); watch.disconnect(); lane.removeEventListener('scroll', draw) }
  }, [box, bed, at])
  return <svg className={css.string} aria-hidden="true"><path d={d} stroke="#0b1317" strokeOpacity="0.4" strokeWidth="3" transform="translate(2 4)" /><path d={d} stroke="#6b4522" strokeWidth="3" /><path d={d} stroke="#e8cfa3" strokeWidth="1.3" strokeDasharray="3 2.600" /></svg>
}
