import { ease, tween } from '../ui/motion'

export interface Rect { x: number; y: number; w: number; h: number }
type View = { x: number; y: number; k: number }

/**
 * Where the board sits on screen. Kept outside React so panning, zooming and cables never cause a render.
 * x, y is the board point (mm) held at the middle of the free area; k is pixels per millimetre.
 */
class Camera {
  view: View = { x: 15, y: 12, k: 10 }
  area: Rect = { x: 0, y: 0, w: 100, h: 100 }
  size = { w: 30, h: 25 }
  private listeners = new Set<() => void>()
  private stop: () => void = () => undefined
  private wholeBoard = true

  subscribe = (fn: () => void) => {
    this.listeners.add(fn)
    fn()
    return () => { this.listeners.delete(fn) }
  }

  private set(view: View) {
    this.view = view
    this.listeners.forEach((fn) => fn())
  }

  get fitScale() {
    return Math.max(2, Math.min((this.area.w - 60) / (this.size.w + 1), (this.area.h - 56) / (this.size.h + 1)))
  }

  setArea(area: Rect) {
    this.area = area
    if (this.wholeBoard) this.fit(0)
    else this.set({ ...this.view })
  }

  setBoard(w: number, h: number) {
    this.size = { w, h }
    this.fit(0)
  }

  fit(ms = 420) {
    this.wholeBoard = true
    this.go({ x: this.size.w / 2, y: this.size.h / 2, k: this.fitScale }, ms)
  }

  /** Brings board points into the free area, zooming in only until small pads are easy to see. `hidden` is how much of its left side is covered. */
  show(points: [number, number][], closest = 19, ms = 520, hidden = 0) {
    if (!points.length) return this.fit(ms)
    const xs = points.map((p) => p[0])
    const ys = points.map((p) => p[1])
    const [w, h] = [Math.max(...xs) - Math.min(...xs) + 9, Math.max(...ys) - Math.min(...ys) + 9]
    const k = Math.min(Math.max(closest, this.fitScale), this.fitScale * 2.4, this.area.w / w, this.area.h / h)
    if (k <= this.fitScale * 1.12 && !hidden) return this.fit(ms)
    this.wholeBoard = false
    // Never leave a gap on one side while the board runs off the other: centre it if it fits, else keep an edge in view.
    const place = (at: number, size: number, room: number) => {
      const half = room / 2 / k
      return size + 3 <= half * 2 ? size / 2 : Math.max(half - 2.5, Math.min(size - half + 2.5, at))
    }
    const x = place((Math.min(...xs) + Math.max(...xs)) / 2, this.size.w, this.area.w - hidden)
    const y = place((Math.min(...ys) + Math.max(...ys)) / 2, this.size.h, this.area.h)
    this.go({ x: x - hidden / 2 / k, y, k }, ms)
  }

  private go(to: View, ms: number) {
    this.stop()
    const from = this.view
    this.stop = tween(ms, (t) => {
      const e = ease(t)
      const k = from.k * (to.k / from.k) ** e
      this.set({ x: from.x + (to.x - from.x) * e, y: from.y + (to.y - from.y) * e, k })
    })
  }

  private clamp(v: View): View {
    const m = 4
    return { x: Math.max(-m, Math.min(this.size.w + m, v.x)), y: Math.max(-m, Math.min(this.size.h + m, v.y)), k: v.k }
  }

  zoomAt(factor: number, sx: number, sy: number) {
    this.stop()
    this.wholeBoard = false
    const k = Math.max(this.fitScale * 0.7, Math.min(this.fitScale * 9, this.view.k * factor))
    const [mx, my] = this.toBoard(sx, sy)
    const [cx, cy] = this.middle
    this.set(this.clamp({ x: mx - (sx - cx) / k, y: my - (sy - cy) / k, k }))
  }

  zoom(factor: number) {
    this.wholeBoard = false
    this.go({ ...this.view, k: Math.max(this.fitScale * 0.7, Math.min(this.fitScale * 9, this.view.k * factor)) }, 200)
  }

  pan(dx: number, dy: number) {
    this.stop()
    this.wholeBoard = false
    this.set(this.clamp({ ...this.view, x: this.view.x - dx / this.view.k, y: this.view.y - dy / this.view.k }))
  }

  get middle(): [number, number] {
    return [this.area.x + this.area.w / 2, this.area.y + this.area.h / 2]
  }

  toScreen(x: number, y: number): [number, number] {
    const [cx, cy] = this.middle
    return [cx + (x - this.view.x) * this.view.k, cy + (y - this.view.y) * this.view.k]
  }

  toBoard(sx: number, sy: number): [number, number] {
    const [cx, cy] = this.middle
    return [this.view.x + (sx - cx) / this.view.k, this.view.y + (sy - cy) / this.view.k]
  }

  get transform() {
    const [x, y] = this.toScreen(0, 0)
    return `translate(${x.toFixed(2)} ${y.toFixed(2)}) scale(${this.view.k.toFixed(4)})`
  }
}

export const camera = new Camera()
