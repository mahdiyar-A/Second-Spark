import { useCallback, useLayoutEffect, useRef, useState, type CSSProperties } from 'react'
import type { BoardView } from '../api/types'
import { BoardPicture } from '../board/BoardArt'
import { useGame } from '../case/game'
import type { From } from '../case/reducer'
import { DEMOS, type Demo } from './demoList'
import desk from './Desk.module.css'
import css from './Demos.module.css'

const MARGIN = 1.6 // blank millimetres BoardPicture leaves round the board

/** Three real boards, each with a simulated fault somewhere on it, for anyone who has no broken board at hand. */
export function Demos() {
  const { s, open } = useGame()
  const [torn, setTorn] = useState<string | null>(null)
  const bags = useRef(new Map<string, () => From>())
  const start = useCallback((id: string) => {
    setTorn(id)
    void open({ board: id, mode: 'practice' }, bags.current.get(id) ?? null)
  }, [open])
  const views = DEMOS.map((d) => s.views[d.id])
  return (
    <div className={css.tray} data-opening={s.opening || undefined} style={{ '--tall': Math.max(...views.map((v) => v?.height ?? 30)) + 2 * MARGIN, '--total': views.reduce((a, v) => a + (v?.width ?? 40) + 2 * MARGIN, 0) } as CSSProperties}>
      {DEMOS.map((d, i) => <Bag key={d.id} demo={d} view={views[i]} first={!i} busy={s.opening} torn={torn === d.id && s.opening} onOpen={() => start(d.id)} keep={(where) => { bags.current.set(d.id, where) }} />)}
    </div>
  )
}

interface BagProps { demo: Demo; view?: BoardView; first: boolean; busy: boolean; torn: boolean; onOpen: () => void; keep: (where: () => From) => void }

function Bag({ demo, view, first, busy, torn, onOpen, keep }: BagProps) {
  const art = useRef<HTMLSpanElement>(null)
  const [w, h] = view ? [view.width, view.height] : [40, 30]
  useLayoutEffect(() => {
    keep(() => {
      const r = art.current!.getBoundingClientRect()
      const k = Math.min(r.width / (w + 2 * MARGIN), r.height / (h + 2 * MARGIN))
      return { x: r.x + (r.width - w * k) / 2, y: r.y + (r.height - h * k) / 2, w: w * k, h: h * k }
    })
  })
  return (
    <section className={css.lot} data-torn={torn || undefined} aria-labelledby={`demo-${demo.id}`}>
      <div className={css.stand}>
        <div className={css.bag} style={{ '--w': w + 2 * MARGIN, '--h': h + 2 * MARGIN } as CSSProperties}>
          <span className={css.back} />
          <span className={css.board} ref={art}>{view && <BoardPicture board={view} />}</span>
          <span className={css.film}>
            <svg viewBox="0 0 200 200" preserveAspectRatio="none" aria-hidden="true">
              <path d="M0 40L60 66 92 40M200 30L150 74 158 120M20 200L44 150 30 110M200 170L160 160 120 200M92 40L108 0" fill="none" stroke="#fff" strokeOpacity="0.32" vectorEffect="non-scaling-stroke" />
              <path d="M0 43L60 69 92 43M200 33L150 77 158 123M20 203L44 153 30 113" fill="none" stroke="#14212a" strokeOpacity="0.2" vectorEffect="non-scaling-stroke" />
            </svg>
            <i className={css.sheen} />
          </span>
          <span className={css.zip}><i /></span>
          <span className={css.sticker}>Demo</span>
        </div>
      </div>
      <div className={css.ticket}>
        <h2 id={`demo-${demo.id}`}>{demo.name}</h2>
        <p className={css.size}>{demo.size}</p>
        <p><b>What it shows:</b> {demo.shows}</p>
        <button className={first ? desk.go : desk.plain} disabled={busy} onClick={onOpen} aria-describedby={`demo-${demo.id}`}>{torn ? 'Opening' : first ? 'Start with this one' : 'Try this one'}</button>
      </div>
    </section>
  )
}
