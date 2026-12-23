import { memo, useMemo, useState, type RefObject } from 'react'
import type { BoardView } from '../api/types'
import { setHover } from '../board/hover'
import { Figure } from '../suspects/Figure'
import css from './Cards.module.css'
import { cards, search, type Card, type Focus } from './logic'

/** The index box: a card for every part and every line on the board. */
export const Cards = memo(function Cards({ board, chosen, measured, noted, field, onFocus }: {
  board: BoardView; chosen: Focus | null; measured: ReadonlyMap<string, boolean>; noted: ReadonlySet<string>
  field: RefObject<HTMLInputElement | null>; onFocus: (at: Focus) => void
}) {
  const [text, setText] = useState('')
  const all = useMemo(() => cards(board), [board])
  const found = useMemo(() => search(all, text), [all, text])
  const count = found.reduce((n, g) => n + g.cards.length, 0)
  const point = (c: Card | null) => setHover({ part: c?.focus.kind === 'part' ? c.focus.id : null, net: c?.focus.kind === 'net' ? c.focus.id : null })
  return (
    <div className={css.box}>
      <label className={css.find}>Find a part or a line
        <input ref={field} type="search" value={text} placeholder="U1, 3.3 V, capacitor" onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && found[0]) { e.preventDefault(); onFocus(found[0].cards[0].focus) } }} />
      </label>
      <p className="sr" role="status">{text ? `${count} found` : ''}</p>
      <div className={css.list}>
        {found.map((g) => (
          <section key={g.title} aria-label={g.title}>
            <h3><span>{g.title}</span> {g.cards.length}</h3>
            <ul>
              {g.cards.map((c) => {
                const mark = measured.get(`${c.focus.kind} ${c.focus.id}`)
                return (
                  <li key={c.focus.id}>
                    <button aria-pressed={chosen?.kind === c.focus.kind && chosen.id === c.focus.id} onClick={() => onFocus(c.focus)}
                      onPointerEnter={() => point(c)} onPointerLeave={() => point(null)} onFocus={() => point(c)} onBlur={() => point(null)}>
                      {c.kind ? <Figure kind={c.kind} value={c.value} name={c.name} /> : <i aria-hidden="true" />}
                      <b data-line={!c.kind || undefined}>{c.name}</b>{c.value && <code>{c.value}</code>}
                      <small>{c.about}</small>
                      {mark !== undefined && <em data-off={mark || undefined}>{mark ? 'off' : 'fine'}</em>}
                      {noted.has(c.focus.id) && <u>note</u>}
                    </button>
                  </li>
                )
              })}
            </ul>
          </section>
        ))}
        {!count && <p className={css.none}>Nothing on this board matches. Try a name printed on it, such as {board.parts[0]?.ref}, or a value.</p>}
      </div>
    </div>
  )
})
