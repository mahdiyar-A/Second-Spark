import { useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from 'react'
import type { BoardCard, BoardView } from '../api/types'
import { BoardPicture } from '../board/BoardArt'
import { useGame } from '../case/game'
import type { From } from '../case/reducer'
import { useMedia } from '../ui/motion'
import { Tape } from '../ui/bits'
import desk from '../hall/Desk.module.css'
import { OrderSlip } from './OrderSlip'
import css from './Intake.module.css'

const MARGIN = 1.6 // blank millimetres BoardPicture leaves round the board
const LEVEL = ['', 'Easy', 'Medium', 'Hard']
const short = (name: string) => name.split(',')[0]

/** The tray of boards that came in, all at one scale, and one full ticket for the bag being looked at. */
export function Tray({ desk: job }: { desk: 'practice' | 'break' }) {
  const { s, open, tinker } = useGame()
  const [torn, setTorn] = useState<string | null>(null)
  const [at, setAt] = useState<string | null>(null)
  const phone = useMedia('(max-width: 960px)')
  const table = useRef<HTMLDivElement>(null)
  const row = useRef<HTMLDivElement>(null)
  const bags = useRef(new Map<string, () => From>())
  const later = useRef(0)
  const mine = (c: BoardCard) => s.own.includes(c.id)
  const cards = [...s.boards].sort((a, b) => Number(mine(a)) - Number(mine(b)) || a.difficulty - b.difficulty)
  const shown = cards.find((c) => c.id === at) ?? cards[0]
  const sizes = cards.map((c) => sizeOf(s.views[c.id]))
  const start = useCallback((card: BoardCard) => {
    const view = s.views[card.id]
    if (job === 'break') return view && tinker(view)
    setTorn(card.id)
    void open({ board: card.id, mode: 'practice' }, bags.current.get(card.id) ?? null)
  }, [job, s.views, open, tinker])
  const look = (id: string, soon = false) => {
    clearTimeout(later.current)
    // The pointer crosses other bags on its way to the ticket, so it has to rest on one for a moment.
    if (soon) later.current = window.setTimeout(() => setAt(id), 110)
    else setAt(id)
  }
  useLayoutEffect(() => () => clearTimeout(later.current), [])
  /** On a phone the row is swiped, and the ticket belongs to the bag in the middle. */
  const swiped = () => {
    if (!phone || !row.current) return
    const box = row.current.getBoundingClientRect()
    const far = (el: Element) => { const r = el.getBoundingClientRect(); return Math.abs(r.x + r.width / 2 - box.x - box.width / 2) }
    const lots = [...row.current.children]
    const near = lots.reduce((a, b) => (far(b) < far(a) ? b : a))
    const card = cards[lots.indexOf(near)]
    if (card) look(card.id, true)
  }
  const verb = job === 'break' ? 'Break this one' : shown.id === cards[0].id ? 'Start with this one' : 'Open this case'
  return (
    <div className={css.table} ref={table} data-opening={s.opening || undefined}>
      <div className={css.tray}>
        <div className={css.row} ref={row} onScroll={swiped} style={{ '--total': sizes.reduce((a, z) => a + z.w + 2 * MARGIN, 0), '--tall': Math.max(...sizes.map((z) => z.h)) + 2 * MARGIN, '--n': cards.length } as CSSProperties}>
          {cards.map((c, i) => (
            <Bag key={c.id} card={c} view={s.views[c.id]} size={sizes[i]} first={i === 0 && job === 'practice'} own={mine(c)} job={job} busy={s.opening}
              on={shown.id === c.id} torn={torn === c.id && s.opening} onLook={(soon) => look(c.id, soon)} onOpen={() => start(c)}
              keep={(where) => { bags.current.set(c.id, where) }} />
          ))}
        </div>
      </div>
      <TicketString table={table} row={row} at={shown.id} />
      <div className={css.under}>
        <section className={css.ticket} data-level={shown.difficulty} aria-label="About this board" data-eyelet>
          <div className={css.says}>
            <h2>{shown.name}</h2>
            <p className={css.words}>{mine(shown) ? 'You brought this one. Its readings are worked out from its design file.' : shown.blurb.replace(/(\d) V\b/g, '$1\u00a0V')}</p>
            <p className={css.facts}><Bolts n={shown.difficulty} /><span>{shown.parts} parts</span>{job === 'practice' && <span>about {shown.minutes} min</span>}</p>
          </div>
          <button className={desk.go} disabled={s.opening} onClick={() => start(shown)}>{torn && s.opening ? 'Opening' : verb}</button>
        </section>
        {job === 'practice' ? <OrderSlip /> : (
          <div className={`${desk.paper} ${css.plan}`}>
            <Tape at="right" />
            <ol><li>Put a healthy board on the mat.</li><li>Pick a part and choose what goes wrong with it.</li><li>See what changes, then mend it or hide the fault for a friend.</li></ol>
          </div>
        )}
      </div>
    </div>
  )
}

/** A very large board of one's own is drawn smaller, so the others stay easy to see. */
function sizeOf(view?: BoardView) {
  if (!view) return { w: 40, h: 30 }
  const k = Math.min(1, 72 / view.width, 56 / view.height)
  return { w: view.width * k, h: view.height * k }
}

const Bolts = ({ n }: { n: number }) => (
  <span className={css.level}>
    {[1, 2, 3].map((i) => <svg key={i} viewBox="0 0 14 18" aria-hidden="true" data-on={i <= n || undefined}><path d="M8 1L2 10h4l-1 7 7-10H8z" /></svg>)}{LEVEL[n]}
  </span>
)

/** The string that ties the full ticket to its bag. */
function TicketString({ table, row, at }: { table: React.RefObject<HTMLDivElement | null>; row: React.RefObject<HTMLDivElement | null>; at: string }) {
  const [d, setD] = useState('')
  useEffect(() => {
    const box = table.current
    const lane = row.current
    if (!box || !lane) return
    const draw = () => {
      const from = lane.querySelector('[data-on] [data-tag]')?.getBoundingClientRect()
      const to = box.querySelector('[data-eyelet]')?.getBoundingClientRect()
      if (!from || !to) return
      const o = box.getBoundingClientRect()
      const [x1, y1] = [Math.max(o.x + 20, Math.min(o.right - 20, from.x + from.width / 2)) - o.x, from.bottom - o.y - 3]
      const [x2, y2] = [to.x + 22 - o.x, to.y + 22 - o.y]
      const dip = Math.min(30, 9 + Math.abs(x2 - x1) * 0.02)
      setD(`M${x1} ${y1}C${x1} ${y1 + dip} ${x1 + (x2 - x1) * 0.25} ${y1 + dip + 3} ${(x1 + x2) / 2} ${y1 + dip}S${x2 + 4} ${y2 - 24} ${x2} ${y2}`)
    }
    draw()
    const watch = new ResizeObserver(draw)
    watch.observe(box)
    watch.observe(lane)
    lane.addEventListener('scroll', draw)
    return () => { watch.disconnect(); lane.removeEventListener('scroll', draw) }
  }, [table, row, at])
  return (
    <svg className={css.string} aria-hidden="true">
      <path d={d} stroke="#14212a" strokeOpacity="0.35" strokeWidth="3" transform="translate(2 4)" /><path d={d} stroke="#6b4522" strokeWidth="3" /><path d={d} stroke="#e8cfa3" strokeWidth="1.3" strokeDasharray="3 2.6" />
    </svg>
  )
}

interface BagProps {
  card: BoardCard; view?: BoardView; size: { w: number; h: number }; first: boolean; own: boolean; job: 'practice' | 'break'; busy: boolean; on: boolean; torn: boolean
  onLook: (soon: boolean) => void; onOpen: () => void; keep: (where: () => From) => void
}

function Bag({ card, view, size, first, own, job, busy, on, torn, onLook, onOpen, keep }: BagProps) {
  const art = useRef<HTMLSpanElement>(null)
  useLayoutEffect(() => {
    keep(() => {
      const r = art.current!.getBoundingClientRect()
      const [w, h] = view ? [view.width, view.height] : [40, 30]
      const k = Math.min(r.width / (w + 2 * MARGIN), r.height / (h + 2 * MARGIN))
      return { x: r.x + (r.width - w * k) / 2, y: r.y + (r.height - h * k) / 2, w: w * k, h: h * k }
    })
  })
  const about = `${LEVEL[card.difficulty]}, about ${card.minutes} minutes, ${card.parts} parts. ${card.blurb}`
  return (
    <button className={css.lot} data-torn={torn || undefined} data-on={on || undefined} disabled={busy} onClick={onOpen} onFocus={() => onLook(false)}
      onPointerEnter={(e) => e.pointerType === 'mouse' && onLook(true)}
      aria-label={job === 'break' ? `Break the ${card.name}. ${card.blurb}` : `Open the ${card.name}. ${first ? 'Start with this one' : 'Open this case'}. ${about}`}>
      <span className={css.bag} style={{ '--w': size.w + 2 * MARGIN, '--h': size.h + 2 * MARGIN } as CSSProperties}>
        <span className={css.back} />
        <span className={css.board} ref={art}>{view && <BoardPicture board={view} />}</span>
        <span className={css.film}>
          <svg className={css.creases} viewBox="0 0 200 200" preserveAspectRatio="none" aria-hidden="true">
            <path d="M0 40L60 66 92 40M200 30L150 74 158 120M20 200L44 150 30 110M200 170L160 160 120 200M92 40L108 0" fill="none" stroke="#fff" strokeOpacity="0.32" vectorEffect="non-scaling-stroke" />
            <path d="M0 43L60 69 92 43M200 33L150 77 158 123M20 203L44 153 30 113" fill="none" stroke="#14212a" strokeOpacity="0.2" vectorEffect="non-scaling-stroke" />
          </svg>
          <span className={css.sheen} />
        </span>
        <span className={css.zip}><i /></span>
        {first && <span className={css.flag}>Start here</span>}
        {own && <span className={css.flag} data-own>Yours</span>}
      </span>
      <span className={css.tag} data-level={card.difficulty} data-tag><b>{short(card.name)}</b><Bolts n={card.difficulty} /></span>
    </button>
  )
}
