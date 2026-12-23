import { memo, useEffect, useMemo, useRef } from 'react'
import type { BoardView } from '../api/types'
import { camera } from './camera'
import { centre, padHalf } from './geometry'
import css from './Loupe.module.css'

const enlarge = (k: number) => Math.max(k * 1.7, Math.min(k * 3, 62))

/** Pad numbers and net names, engraved into the glass: they exist only here. */
const Fine = memo(function Fine({ board }: { board: BoardView }) {
  const label = useMemo(() => new Map(board.nets.map((q) => [q.name, q.label])), [board])
  const names = board.parts.flatMap((part) => {
    const [cx, cy] = centre(part)
    return part.pads.map((p, i) => {
      const [hx, hy] = padHalf(p)
      const size = Math.min(0.62, Math.max(0.2, Math.min(hx, hy) * 1.15))
      const dense = part.pads.length > 16
      const flat = dense ? hx >= hy : true
      const text = p.net ? label.get(p.net) ?? p.net : ''
      // Net names sit outside the part so they never cover the number on the pad.
      const out = flat ? (p.x < cx ? -1 : 1) : p.y < cy ? -1 : 1
      const pos: [number, number] = flat && dense ? [p.x + out * (hx + 0.2), p.y + size * 0.35]
        : dense ? [p.x, p.y + out * (hy + 0.2)] : [p.x, p.y + (p.y < cy - 0.1 ? -hy - 0.16 : hy + 0.16 + size * 0.8)]
      return (
        <g key={part.ref + i} style={{ fontSize: `calc(min(${size}px, var(--u) * 15px))` }}>
          <text x={p.x} y={p.y + size * 0.35} textAnchor="middle" fill="#14212a" fontWeight="700">{p.number}</text>
          {text && (
            <text x={pos[0]} y={pos[1]} className={css.net} strokeWidth={size * 0.35}
              transform={dense && !flat ? `rotate(-90 ${pos[0]} ${pos[1]}) translate(0 ${size * 0.35})` : undefined}
              textAnchor={dense ? ((flat ? out : -out) < 0 ? 'end' : 'start') : 'middle'}>{text}</text>
          )}
        </g>
      )
    })
  })
  return <g className={css.fine}>{names}</g>
})

export function Loupe({ board, focus }: { board: BoardView; focus: string | null }) {
  const box = useRef<HTMLDivElement>(null)
  const scene = useRef<SVGGElement>(null)
  const at = useRef<[number, number] | null>(null)

  useEffect(() => {
    const draw = () => {
      const el = box.current
      if (!el || !scene.current) return
      const r = el.offsetWidth / 2
      const [sx, sy] = at.current ?? camera.middle
      const [mx, my] = camera.toBoard(sx, sy)
      const k = enlarge(camera.view.k)
      el.style.transform = `translate(${sx - r}px, ${sy - r}px)`
      el.style.setProperty('--u', String(1 / k))
      scene.current.setAttribute('transform', `translate(${r - mx * k} ${r - my * k}) scale(${k})`)
    }
    let frame = 0
    const move = (e: PointerEvent) => {
      at.current = [e.clientX, e.clientY]
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(draw)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerdown', move)
    const off = camera.subscribe(draw)
    return () => {
      off()
      cancelAnimationFrame(frame)
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerdown', move)
    }
  }, [])

  useEffect(() => {
    const part = board.parts.find((p) => p.ref === focus)
    if (!part) return
    return camera.subscribe(() => {
      at.current = camera.toScreen(...centre(part))
      const el = box.current
      if (!el) return
      const r = el.offsetWidth / 2
      const [mx, my] = centre(part)
      const k = enlarge(camera.view.k)
      el.style.setProperty('--u', String(1 / k))
      el.style.transform = `translate(${at.current[0] - r}px, ${at.current[1] - r}px)`
      scene.current?.setAttribute('transform', `translate(${r - mx * k} ${r - my * k}) scale(${k})`)
    })
  }, [focus, board])

  return (
    <div ref={box} className={css.loupe} aria-hidden="true">
      <svg className={css.handle} viewBox="0 0 120 120">
        <path d="M6 6 18 18" stroke="#3a4348" strokeWidth="18" />
        <path d="M18 18 98 98" stroke="#1d2326" strokeWidth="25" strokeLinecap="round" />
        <path d="M22 16 98 92" stroke="#5a666c" strokeWidth="4" strokeLinecap="round" />
        <path d="M38 38l9-9M50 50l9-9M62 62l9-9M74 74l9-9M86 86l9-9" stroke="#0c1012" strokeWidth="3" transform="translate(-6 6)" />
      </svg>
      <div className={css.glass}>
        <svg><rect width="100%" height="100%" fill="#7b929d" />
          <g ref={scene}><use href="#art-base" /><use href="#art-shadows" /><use href="#art-parts" /><Fine board={board} /></g>
        </svg>
      </div>
      <svg className={css.ring} viewBox="0 0 240 240">
        <circle cx="120" cy="120" r="112" fill="none" stroke="#15191c" strokeWidth="14" />
        <circle cx="120" cy="120" r="114" fill="none" stroke="#66737a" strokeWidth="3" />
        <circle cx="120" cy="120" r="105.5" fill="none" stroke="#c3cbcd" strokeWidth="1.5" />
        {Array.from({ length: 12 }, (_, i) => (
          <g key={i} transform={`rotate(${i * 30 + 15} 120 120)`}><rect x="115.5" y="5" width="9" height="5" rx="1.4" fill="#fff8dd" stroke="#e8b45a" strokeWidth="0.8" /></g>
        ))}
        <path d="M44 92A82 82 0 0 1 96 42" fill="none" stroke="#fff" strokeWidth="7" strokeLinecap="round" opacity="0.34" />
        <path d="M120 101v8M120 131v8M101 120h8M131 120h8" stroke="#fff" strokeWidth="1.5" opacity="0.8" />
      </svg>
    </div>
  )
}
