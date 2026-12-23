import { useEffect, useRef, type ReactNode } from 'react'
import { camera } from './camera'

/** Holds something of fixed screen size over a point on the board. */
export function Pin({ x, y, className, children, keepInside }: { x: number; y: number; className?: string; children: ReactNode; keepInside?: boolean }) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => camera.subscribe(() => {
    const el = ref.current
    if (!el) return
    let [sx, sy] = camera.toScreen(x, y)
    if (keepInside) {
      const { area } = camera
      sx = Math.max(area.x + el.offsetWidth / 2 + 6, Math.min(area.x + area.w - el.offsetWidth / 2 - 6, sx))
      sy = Math.max(area.y + 8, Math.min(area.y + area.h - el.offsetHeight - 8, sy))
    }
    el.style.transform = `translate(${sx.toFixed(1)}px, ${sy.toFixed(1)}px)`
  }), [x, y, keepInside])
  return <div ref={ref} className={className} style={{ position: 'absolute', left: 0, top: 0 }}>{children}</div>
}
