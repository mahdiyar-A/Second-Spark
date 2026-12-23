import { useRef, useState, type CSSProperties } from 'react'
import type { BoardCard, BoardView } from '../api/types'
import { BoardPicture } from '../board/BoardArt'
import { useGame } from '../case/game'
import type { From } from '../case/reducer'
import { RepairForm } from './RepairForm'
import css from './Intake.module.css'

const MARGIN = 1.6 // blank millimetres BoardPicture leaves round the board

/** The tray of boards that came in. All three are drawn at one scale, so a big board really has a big bag. */
export function Intake() {
  const { s, open, dispatch } = useGame()
  const [torn, setTorn] = useState<string | null>(null)
  const repair = s.intake === 'repair'
  const cards = [...s.boards].sort((a, b) => a.difficulty - b.difficulty)
  const widths = cards.map((c) => s.views[c.id]?.width ?? 40)
  const total = widths.reduce((a, b) => a + b, 0) || 122
  const tallest = Math.max(...cards.map((c) => s.views[c.id]?.height ?? 40), 1)
  const start = (id: string, from: () => From) => {
    setTorn(id)
    void open({ board: id, mode: 'practice' }, from)
  }
  return (
    <main className={css.scene} data-opening={s.opening || undefined}>
      <header className={css.head}>
        <h1>{repair ? 'What is on your bench?' : 'Three boards came in dead.'}</h1>
        <p>{repair ? 'Tell the bench which board you have and what it does. It will tell you where to put the probes.' : 'Open a bag, take a few readings, and find the part that failed. No experience needed.'}</p>
      </header>
      {repair ? <RepairForm /> : (
        <div className={css.tray} style={{ '--total': total, '--tall': tallest } as CSSProperties}>
          {cards.map((c, i) => <Bag key={c.id} card={c} view={s.views[c.id]} first={i === 0} torn={torn === c.id && s.opening} busy={s.opening} onOpen={(from) => start(c.id, from)} />)}
        </div>
      )}
      <button className={css.other} disabled={s.opening} onClick={() => dispatch({ type: 'intake', mode: repair ? 'practice' : 'repair' })}>
        {repair ? 'Back to the practice boards' : 'I have a real board to fix'}
      </button>
    </main>
  )
}

const LEVEL = ['', 'Easy', 'Medium', 'Hard']

function Bag({ card, view, first, torn, busy, onOpen }: { card: BoardCard; view?: BoardView; first: boolean; torn: boolean; busy: boolean; onOpen: (from: () => From) => void }) {
  const art = useRef<HTMLDivElement>(null)
  const where = () => {
    const r = art.current!.getBoundingClientRect()
    const [w, h] = view ? [view.width, view.height] : [40, 30]
    const k = r.width / (w + 2 * MARGIN)
    return { x: r.x + MARGIN * k, y: r.y + MARGIN * k, w: w * k, h: h * k }
  }
  return (
    <button className={css.lot} data-torn={torn || undefined} disabled={busy} onClick={() => onOpen(where)}
      aria-label={`Open the ${card.name}. ${first ? 'Start with this one' : 'Open this case'}. ${LEVEL[card.difficulty]}, about ${card.minutes} minutes, ${card.parts} parts. ${card.blurb}`}>
      <span className={css.bag} style={{ '--w': view?.width ?? 40, '--h': view?.height ?? 30 } as CSSProperties}>
        <span className={css.back} />
        <span className={css.board} ref={art}>{view && <BoardPicture board={view} />}</span>
        <span className={css.film}>
          <svg className={css.creases} viewBox="0 0 200 200" preserveAspectRatio="none" aria-hidden="true">
            <path d="M0 40L60 66 92 40M200 30L150 74 158 120M20 200L44 150 30 110M200 170L160 160 120 200M92 40L108 0" fill="none" stroke="#fff" strokeOpacity="0.4" vectorEffect="non-scaling-stroke" />
            <path d="M0 43L60 69 92 43M200 33L150 77 158 123M20 203L44 153 30 113" fill="none" stroke="#14212a" strokeOpacity="0.22" vectorEffect="non-scaling-stroke" />
          </svg>
          <span className={css.sheen} />
          <svg className={css.warning} viewBox="0 0 120 46" aria-hidden="true">
            <rect width="120" height="46" rx="3" fill="#f3c22e" /><path d="M22 6L38 36H6z" fill="none" stroke="#14212a" strokeWidth="3" strokeLinejoin="round" />
            <path d="M14 31l8-6 6 2M22 25v-7" stroke="#14212a" strokeWidth="2.6" fill="none" strokeLinecap="round" />
            <text x="46" y="20" fontSize="11.5" fontWeight="700" fill="#14212a">Static sensitive</text><text x="46" y="34" fontSize="10" fill="#14212a">Open at a bench</text>
          </svg>
        </span>
        <span className={css.zip}><i /></span>
      </span>
      <svg className={css.string} viewBox="0 0 60 60" aria-hidden="true"><path d="M30 0C20 14 44 18 34 32S26 46 30 58" fill="none" stroke="#5b3a1c" strokeWidth="2.4" /><path d="M30 0C20 14 44 18 34 32S26 46 30 58" fill="none" stroke="#d9b98a" strokeWidth="1" strokeDasharray="2 2.4" /></svg>
      <span className={css.ticket} data-level={card.difficulty}>
        <b>{card.name}</b>
        <span className={css.words}>{card.blurb}</span>
        <span className={css.facts}>
          <span className={css.level}>{[1, 2, 3].map((n) => <svg key={n} viewBox="0 0 14 18" data-on={n <= card.difficulty || undefined}><path d="M8 1L2 10h4l-1 7 7-10H8z" /></svg>)}{LEVEL[card.difficulty]}</span>
          <span>{card.parts} parts</span><span>about {card.minutes} min</span>
        </span>
        <span className={css.go}>{torn ? 'Opening' : first ? 'Start with this one' : 'Open this case'}</span>
      </span>
    </button>
  )
}
