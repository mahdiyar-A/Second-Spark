import type { Point } from '../board/geometry'

/** Routes like board copper: straight runs joined by one 45 degree piece in the middle. */
export function route45([x1, y1]: Point, [x2, y2]: Point, first: 'h' | 'v' = 'h'): Point[] {
  const dx = x2 - x1
  const dy = y2 - y1
  const diag = Math.min(Math.abs(dx), Math.abs(dy))
  const sx = Math.sign(dx)
  const sy = Math.sign(dy)
  const wide = Math.abs(dx) >= Math.abs(dy)
  const spare = Math.abs(Math.abs(dx) - Math.abs(dy))
  // The straight part only fits along the longer direction; `first` decides how it is shared out.
  const lead = (first === 'h') === wide ? spare / 2 : spare * 0.2
  const a: Point = wide ? [x1 + sx * lead, y1] : [x1, y1 + sy * lead]
  const b: Point = [a[0] + sx * diag, a[1] + sy * diag]
  return tidy([[x1, y1], a, b, [x2, y2]])
}

function tidy(points: Point[]): Point[] {
  return points.filter((p, i) => i === 0 || Math.hypot(p[0] - points[i - 1][0], p[1] - points[i - 1][1]) > 0.01)
}

export const pathOf = (points: Point[]) => `M${points.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join('L')}`
