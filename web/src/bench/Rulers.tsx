import { useEffect, useRef } from 'react'
import { camera } from '../board/camera'
import css from './Rulers.module.css'

const T = 20

/** Millimetre rulers printed along the mat. A pointer on each shows where the cursor is on the board. */
export function Rulers() {
  const canvas = useRef<HTMLCanvasElement>(null)
  const x = useRef<HTMLElement>(null)
  const y = useRef<HTMLElement>(null)
  useEffect(() => {
    const el = canvas.current!
    const g = el.getContext('2d')!
    let box = ''
    const draw = () => {
      const { area, view } = camera
      const ratio = Math.min(devicePixelRatio, 2)
      const size = `${area.x} ${area.y} ${area.w} ${area.h}`
      if (size !== box) {
        box = size
        el.width = area.w * ratio
        el.height = area.h * ratio
        Object.assign(el.style, { left: `${area.x}px`, top: `${area.y}px`, width: `${area.w}px`, height: `${area.h}px` })
      }
      g.setTransform(ratio, 0, 0, ratio, 0, 0)
      g.clearRect(0, 0, area.w, area.h)
      g.strokeStyle = '#24363f'
      g.fillStyle = '#24363f'
      g.lineWidth = 1
      g.font = '500 10px "Martian Mono Variable", monospace'
      const each = view.k < 6 ? 5 : 1
      const [left, top] = camera.toBoard(area.x, area.y)
      const [right, bottom] = camera.toBoard(area.x + area.w, area.y + area.h)
      g.beginPath()
      for (let mm = Math.ceil(left / each) * each; mm < right; mm += each) {
        const sx = Math.round((mm - left) * view.k) + 0.5
        if (sx < T) continue
        g.moveTo(sx, 0)
        g.lineTo(sx, mm % 10 === 0 ? 13 : mm % 5 === 0 ? 9 : 5)
        if (mm % 10 === 0) g.fillText(String(mm), sx + 3, 13)
      }
      for (let mm = Math.ceil(top / each) * each; mm < bottom; mm += each) {
        const sy = Math.round((mm - top) * view.k) + 0.5
        if (sy < T) continue
        g.moveTo(0, sy)
        g.lineTo(mm % 10 === 0 ? 13 : mm % 5 === 0 ? 9 : 5, sy)
        if (mm % 10 === 0) g.fillText(String(mm), 3, sy + 12)
      }
      g.stroke()
    }
    const off = camera.subscribe(draw)
    const move = (e: PointerEvent) => {
      const { area } = camera
      const [mx, my] = camera.toBoard(e.clientX, e.clientY)
      const inside = e.clientX > area.x && e.clientX < area.x + area.w && e.clientY > area.y && e.clientY < area.y + area.h
      for (const [ref, value, moveBy] of [[x, mx, `translate(${e.clientX}px, ${area.y}px)`], [y, my, `translate(${area.x}px, ${e.clientY}px)`]] as const) {
        if (!ref.current) continue
        ref.current.style.opacity = inside ? '1' : '0'
        ref.current.style.transform = moveBy
        ref.current.dataset.mm = value.toFixed(1)
      }
    }
    window.addEventListener('pointermove', move)
    void document.fonts.ready.then(draw)
    return () => { off(); window.removeEventListener('pointermove', move) }
  }, [])
  return (
    <div className={css.rulers} aria-hidden="true">
      <canvas ref={canvas} />
      <i ref={x} data-axis="x" /><i ref={y} data-axis="y" />
    </div>
  )
}
