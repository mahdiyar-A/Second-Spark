import { useEffect, useRef } from 'react'
import type { BoardView } from '../api/types'
import { useGame } from '../case/game'
import { keyOf } from '../case/reducer'
import { Close } from '../ui/bits'
import { centre } from './geometry'
import { setHover } from './hover'
import { Pin } from './Pin'
import css from './PartTag.module.css'

/** The label tied to a part when you pick it up: what it does, and its pads as places to put a probe. */
export function PartTag({ board, name, onClose }: { board: BoardView; name: string; onClose: () => void }) {
  const { s, dispatch, place, swap } = useGame()
  const box = useRef<HTMLDivElement>(null)
  const part = board.parts.find((p) => p.ref === name)!
  const [x, y] = centre(part)
  const known = s.file?.suspects.some((q) => q.part === name)
  const seen = new Set<string>()
  const pads = part.pads.filter((p) => p.net && !seen.has(p.net) && seen.add(p.net))
  const label = (net: string | null) => board.nets.find((q) => q.name === net)?.label ?? 'not connected'
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null
    box.current?.focus({ preventScroll: true })
    return () => before?.focus({ preventScroll: true })
  }, [])
  return (
    <Pin x={x} y={y + 1.2} className={css.pin} keepInside>
      <div ref={box} className={css.tag} role="dialog" aria-label={`${part.ref} details`} tabIndex={-1}
        onKeyDown={(e) => { if (e.key === 'Escape') { e.stopPropagation(); onClose() } }}>
        <Close onClick={onClose} label="Put the part tag away" />
        <h3><b>{part.ref}</b> {part.value}</h3>
        {part.job && <p>{part.job}</p>}
        {s.file?.mode === 'practice' && !s.file.closed_at && pads.length > 0 && (
          <ul className={css.pads}>
            {pads.map((p, i) => (
              <li key={i} onPointerEnter={() => setHover({ net: p.net })} onPointerLeave={() => setHover({ net: null })}>
                <span><b>{p.number}</b> {label(p.net)}</span>
                <button data-lead="red" onClick={() => place('red', { part: part.ref, pad: p.number })} aria-label={`Red probe on ${part.ref} pad ${p.number}, ${label(p.net)}`}>Red</button>
                <button data-lead="black" onClick={() => place('black', { part: part.ref, pad: p.number })} aria-label={`Black probe on ${part.ref} pad ${p.number}, ${label(p.net)}`}>Black</button>
              </li>
            ))}
          </ul>
        )}
        {known && <button className={css.open} onClick={() => { onClose(); dispatch({ type: 'suspect', key: keyOf(name) }) }}>See the case against {part.ref}</button>}
        {known && !s.file?.closed_at && s.step === 'ready' && <button className={css.swap} onClick={() => { onClose(); void swap(name) }}>Swap {part.ref} and see</button>}
      </div>
    </Pin>
  )
}
