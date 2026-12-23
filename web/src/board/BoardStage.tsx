import { memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from 'react'
import type { BoardView, Test, Track } from '../api/types'
import { useGame } from '../case/game'
import { nextMove } from '../case/next'
import { still } from '../ui/motion'
import { BoardBase, BoardParts, BoardShadows, PadShape, strokes } from './BoardArt'
import { camera } from './camera'
import { bodyBox, centre, joinOutline, neighbour, padHalf, type Edge } from './geometry'
import { setHover, useHover } from './hover'
import { useLamp, type Lit } from './lit'
import { Loupe } from './Loupe'
import { PartArt } from './PartArt'
import { PartTag } from './PartTag'
import { Pin } from './Pin'
import { PowerRun } from './PowerRun'
import css from './BoardStage.module.css'

const NetGlow = memo(function NetGlow({ board, nets }: { board: BoardView; nets: string[] }) {
  const outline = useMemo(() => joinOutline(board.outline), [board])
  const [front, back] = useMemo(() => {
    const on = board.tracks.filter((t) => t.net && nets.includes(t.net))
    return [strokes(on.filter((t) => t.side !== 'back')), strokes(on.filter((t) => t.side === 'back'))]
  }, [board, nets])
  return (
    <g>
      <path d={outline} fill="#06100e" opacity="0.5" fillRule="evenodd" />
      <g strokeLinecap="round" fill="none" stroke="#ffb35c">
        {back.map(([w, d]) => <path key={w} d={d} strokeWidth={w + 0.06} opacity="0.6" strokeDasharray="0.7 0.6" />)}
        {front.map(([w, d]) => <path key={w} d={d} strokeWidth={w + 0.06} />)}
      </g>
      {board.parts.flatMap((p) => p.pads.filter((q) => q.net && nets.includes(q.net)).map((q, i) => <PadShape key={p.ref + i} pad={q} fill="#ffe0ae" grow={0.05} />))}
    </g>
  )
})

/** What the pointer or a chosen thing lights up: the parts named, their lines, and whatever else is on those lines. */
function useLit(board: BoardView): { parts: Set<string>; nets: string[] } | null {
  const { net, part } = useHover()
  const { now, held } = useLamp()
  return useMemo(() => {
    const own = part && !net ? board.parts.find((p) => p.ref === part)?.pads.map((q) => q.net) ?? [] : []
    const ground = (name: string | null) => !name || board.nets.some((q) => q.name === name && q.role === 'ground')
    const lit: Lit | null = net ? { nets: [net], parts: part ? [part] : [] } : part ? { parts: [part], nets: own.filter((q): q is string => !ground(q)) } : now ?? held
    if (!lit) return null
    const nets = [...new Set(lit.nets)]
    const live = nets.filter((q) => !ground(q))
    return { nets, parts: new Set([...lit.parts, ...board.parts.filter((p) => p.pads.some((q) => q.net && live.includes(q.net))).map((p) => p.ref)]) }
  }, [board, net, part, now, held])
}

function LitCopper({ board }: { board: BoardView }) {
  const lit = useLit(board)
  return lit && <NetGlow board={board} nets={lit.nets} />
}

/** Dims the drawn parts without drawing them again, then lays the lit ones on top. */
function LitParts({ board, bare }: { board: BoardView; bare?: ReadonlySet<string> }) {
  const lit = useLit(board)
  const on = lit !== null
  useEffect(() => {
    const layer = document.getElementById('art-parts')?.closest('svg')
    layer?.toggleAttribute('data-dim', on)
    return () => { layer?.removeAttribute('data-dim') }
  }, [on])
  return lit && <g>{board.parts.filter((p) => lit.parts.has(p.ref) && !bare?.has(p.ref)).map((p) => <PartArt key={p.ref} part={p} board={board} />)}</g>
}

const Hits = memo(function Hits({ board, bare }: { board: BoardView; bare?: ReadonlySet<string> }) {
  const lines = useMemo(() => {
    const by = new Map<string, Track[]>()
    for (const t of board.tracks) if (t.net) by.set(t.net, [...(by.get(t.net) ?? []), t])
    return [...by].map(([net, tracks]) => [net, strokes(tracks)] as const)
  }, [board])
  return (
    <g fill="transparent">
      {lines.map(([net, paths]) => paths.map(([w, d]) => <path key={net + w} data-net={net} d={d} fill="none" stroke="transparent" strokeWidth={w + 0.5} />))}
      {board.parts.map((p) => {
        const b = bodyBox(p, board)
        return (
          <g key={p.ref} data-part={p.ref}>
            {!bare?.has(p.ref) && <rect x={b.x - 0.2} y={b.y - 0.2} width={b.w + 0.4} height={b.h + 0.4} />}
            {p.pads.map((q, i) => {
              const [hx, hy] = padHalf(q)
              return <rect key={i} data-net={q.net ?? undefined} x={q.x - hx} y={q.y - hy} width={hx * 2} height={hy * 2} />
            })}
          </g>
        )
      })}
    </g>
  )
})

/** Brackets round the hovered, focused or suspected part. */
function Brackets({ board, name, tone }: { board: BoardView; name: string; tone: 'soft' | 'strong' }) {
  const part = board.parts.find((p) => p.ref === name)
  if (!part) return null
  const b = bodyBox(part, board)
  const [x1, y1, x2, y2] = part.bbox
  const m = 0.55
  const [l, t] = [Math.min(b.x, x1) - m, Math.min(b.y, y1) - m]
  const [r, u] = [Math.max(b.x + b.w, x2) + m, Math.max(b.y + b.h, y2) + m]
  const c = Math.min(1.1, (r - l) * 0.3, (u - t) * 0.3)
  const d = `M${l} ${t + c}V${t}H${l + c}M${r - c} ${t}H${r}V${t + c}M${r} ${u - c}V${u}H${r - c}M${l + c} ${u}H${l}V${u - c}`
  return (
    <g fill="none" className={tone === 'strong' ? css.bracketStrong : undefined}>
      <path d={d} stroke="#0b1518" strokeWidth={tone === 'strong' ? 0.42 : 0.3} strokeLinecap="square" opacity="0.75" />
      <path d={d} stroke={tone === 'strong' ? '#ffb35c' : '#edf0ea'} strokeWidth={tone === 'strong' ? 0.22 : 0.14} strokeLinecap="square" />
    </g>
  )
}

function HoverMarks({ board }: { board: BoardView }) {
  const { part } = useHover()
  return part ? <Brackets board={board} name={part} tone="soft" /> : null
}

function HoverNet({ board }: { board: BoardView }) {
  const { net } = useHover()
  const nets = useMemo(() => (net ? [net] : []), [net])
  return net ? <NetGlow board={board} nets={nets} /> : null
}

function NetLabel({ board }: { board: BoardView }) {
  const { net, part } = useHover()
  const found = board.nets.find((q) => q.name === net)
  const over = board.parts.find((p) => p.ref === part)
  if (!found && !over) return null
  return (
    <p className={css.netLabel}>
      {over && <span><b>{over.ref}</b> {over.value}</span>}
      {found && <span><i data-role={found.role} />{found.label}, {found.pads} pads</span>}
    </p>
  )
}

function Targets({ test }: { test: Test }) {
  return test.points.map((p) => (
    <Pin key={p.lead} x={p.x} y={p.y}>
      <span className={css.target} data-lead={p.lead}><i /></span>
    </Pin>
  ))
}

interface StageProps {
  board: BoardView
  /** Drawn in board millimetres: `under` below the parts, `children` above them. */
  under?: ReactNode
  children?: ReactNode
  /** Part with strong brackets. */
  chosen?: string | null
  /** Takes over what choosing a part does, instead of the tag with its pads. */
  onPick?: (part: string, byKey: boolean) => void
  /** The workbench: whatever is pointed at or chosen is traced and the rest dims. A line can be chosen too, and `null` is a tap on nothing. */
  trace?: { onNet: (net: string | null) => void }
  /** Parts on the other side, of which only the pins show. */
  bare?: ReadonlySet<string>
}

export function BoardStage({ board, under, children, chosen, onPick, trace, bare }: StageProps) {
  const { s, dispatch } = useGame()
  const stage = useRef<HTMLDivElement>(null)
  const layers = useRef<SVGGElement[]>([])
  const layer = useCallback((g: SVGGElement | null) => {
    if (!g) return
    layers.current.push(g)
    g.setAttribute('transform', camera.transform)
    return () => { layers.current = layers.current.filter((q) => q !== g) }
  }, [])
  const [open, setOpen] = useState<string | null>(null)
  const [focus, setFocus] = useState<string | null>(null)

  useLayoutEffect(() => {
    camera.setBoard(board.width, board.height)
    return camera.subscribe(() => layers.current.forEach((g) => g.setAttribute('transform', camera.transform)))
  }, [board])

  // The board that lay in the bag is the one that lands on the mat, so it starts from there.
  const from = s.from
  useLayoutEffect(() => {
    if (!from || still() || !stage.current) return
    const [x, y] = camera.toScreen(0, 0)
    const k = from.w / (board.width * camera.view.k)
    stage.current.animate(
      [
        { transform: `translate(${from.x - x * k}px, ${from.y - y * k}px) scale(${k})`, easing: 'cubic-bezier(.3,.1,.2,1)' },
        { transform: 'none' },
      ],
      { duration: 780 },
    )
  }, [from, board])

  const move = nextMove(s)
  const pointed = (move.kind === 'probe' || move.kind === 'enter' || move.kind === 'cover') && !s.suspect ? move.test : null
  const suspect = s.suspect && s.suspect !== '?' ? s.suspect : null

  const testId = pointed?.id
  useEffect(() => {
    if (s.ending) return camera.fit()
    if (suspect) {
      const part = board.parts.find((p) => p.ref === suspect)
      if (part) camera.show([centre(part)], 19, 520, innerWidth > 960 ? 340 : 0)
    } else if (pointed) {
      camera.show(pointed.points.map((p) => [p.x, p.y]))
    }
    // Only a new test, suspect or ending moves the view; anything else would fight the person.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [testId, suspect, s.ending, board])

  const drag = useRef<{ x: number; y: number; moved: number; part: string | null; net: string | null } | null>(null)
  const pointers = useRef(new Map<number, { x: number; y: number }>())
  const down = (e: PointerEvent) => {
    pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY })
    drag.current = { x: e.clientX, y: e.clientY, moved: 0, part: hitPart(e.target), net: (e.target as Element).getAttribute('data-net') }
    e.currentTarget.setPointerCapture(e.pointerId)
  }
  const moveTo = (e: PointerEvent) => {
    const held = pointers.current.get(e.pointerId)
    if (!held) {
      const net = (e.target as Element).getAttribute('data-net')
      setHover({ net, part: hitPart(e.target) })
      return
    }
    if (pointers.current.size === 2) {
      const other = [...pointers.current].find(([id]) => id !== e.pointerId)![1]
      const before = Math.hypot(held.x - other.x, held.y - other.y)
      const after = Math.hypot(e.clientX - other.x, e.clientY - other.y)
      if (before > 0) camera.zoomAt(after / before, (e.clientX + other.x) / 2, (e.clientY + other.y) / 2)
    } else if (drag.current) {
      drag.current.moved += Math.hypot(e.clientX - held.x, e.clientY - held.y)
      if (drag.current.moved > 4) camera.pan(e.clientX - held.x, e.clientY - held.y)
    }
    held.x = e.clientX
    held.y = e.clientY
  }
  const up = (e: PointerEvent) => {
    pointers.current.delete(e.pointerId)
    if (drag.current && drag.current.moved <= 4) {
      const { part, net } = drag.current
      if (!part && trace) trace.onNet(net)
      if (!onPick) setOpen(part)
      else if (part) onPick(part, false)
      if (part) setFocus(part)
    }
    drag.current = null
  }

  useEffect(() => {
    const el = stage.current!
    const wheel = (e: WheelEvent) => {
      e.preventDefault()
      camera.zoomAt(Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0016)), e.clientX, e.clientY)
    }
    el.addEventListener('wheel', wheel, { passive: false })
    return () => el.removeEventListener('wheel', wheel)
  }, [])

  const keys = (e: KeyboardEvent) => {
    const dir = ({ ArrowUp: 'top', ArrowRight: 'right', ArrowDown: 'bottom', ArrowLeft: 'left' } as Record<string, Edge>)[e.key]
    if (dir) {
      e.preventDefault()
      const next = neighbour(board, focus, dir)
      setFocus(next)
      setHover({ part: next, net: null })
      const [x, y] = centre(board.parts.find((p) => p.ref === next)!)
      if (camera.view.k > camera.fitScale * 1.1) camera.show([[x, y]], camera.view.k, 200)
      return
    }
    if (e.key === ' ' && focus) {
      e.preventDefault()
      if (onPick) onPick(focus, true)
      else setOpen(focus)
    }
  }

  const spoken = board.parts.find((p) => p.ref === focus)
  return (
    <>
      <div
        ref={stage}
        className={css.stage}
        data-live={s.ending === 'power' || undefined}
        role="application"
        tabIndex={0}
        aria-label={spoken ? `Board. ${spoken.ref}, ${spoken.kind}, ${spoken.value}. ${spoken.job}` : `Board ${board.name}. Arrow keys move from part to part, ${onPick ? 'space picks it' : 'space shows the pads'}.`}
        onPointerDown={down}
        onPointerMove={moveTo}
        onPointerUp={up}
        onPointerCancel={up}
        onPointerLeave={() => setHover({ net: null, part: null })}
        onKeyDown={keys}
        onBlur={() => setHover({ part: null })}
      >
        <svg className={css.layer}><g ref={layer}><g id="art-base"><BoardBase board={board} /></g></g></svg>
        <svg className={`${css.layer} ${css.glow}`}><g ref={layer}>{under}{trace ? <LitCopper board={board} /> : <HoverNet board={board} />}</g></svg>
        <svg className={`${css.layer} ${css.shadows}`}><g ref={layer} id="art-shadows-cam"><g id="art-shadows"><BoardShadows board={board} bare={bare} /></g></g></svg>
        <svg className={`${css.layer} ${css.parts}`}><g ref={layer}><g id="art-parts"><BoardParts board={board} bare={bare} /></g></g></svg>
        <svg className={css.layer}>
          <g ref={layer}>
            {trace && <LitParts board={board} bare={bare} />}
            {s.ending === 'power' && <PowerRun board={board} onDone={() => dispatch({ type: 'ending', ending: 'file' })} />}
            <HoverMarks board={board} />
            {suspect && <Brackets board={board} name={suspect} tone="strong" />}
            {children}
            {chosen && <Brackets key={chosen} board={board} name={chosen} tone="strong" />}
          </g>
        </svg>
        <svg className={css.layer}><g ref={layer}><Hits board={board} bare={bare} /></g></svg>
      </div>
      <div className={css.pins}>
        {pointed && <Targets test={pointed} />}
        {!trace && <NetLabel board={board} />}
      </div>
      {open && !s.ending && <PartTag key={open} board={board} name={open} onClose={() => setOpen(null)} />}
      {s.loupe && !s.ending && <Loupe board={board} focus={focus} />}
    </>
  )
}

const hitPart = (el: EventTarget) => (el as Element).closest('[data-part]')?.getAttribute('data-part') ?? null
