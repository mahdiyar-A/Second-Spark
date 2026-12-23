export interface P { x: number; y: number }
type Bead = P & { px: number; py: number }

/** A hanging cable: beads joined by fixed lengths, moved by Verlet steps. */
export class Rope {
  beads: Bead[]
  constructor(private readonly count: number, a: P, b: P) {
    this.beads = Array.from({ length: count }, (_, i) => {
      const t = i / (count - 1)
      const x = a.x + (b.x - a.x) * t
      const y = a.y + (b.y - a.y) * t + Math.sin(t * Math.PI) * 50
      return { x, y, px: x, py: y }
    })
  }

  /** Moves one step and returns how far the busiest bead travelled. */
  step(a: P, b: P, slack: number): number {
    const span = Math.hypot(a.x - b.x, a.y - b.y)
    const gap = (span * 1.04 + slack) / (this.count - 1)
    let busiest = 0
    for (const q of this.beads) {
      const [vx, vy] = [(q.x - q.px) * 0.9, (q.y - q.py) * 0.9]
      q.px = q.x
      q.py = q.y
      q.x += vx
      q.y += vy + 0.7
    }
    const last = this.beads[this.count - 1]
    for (let i = 0; i < 14; i++) {
      Object.assign(this.beads[0], { x: a.x, y: a.y })
      Object.assign(last, { x: b.x, y: b.y })
      for (let j = 1; j < this.count; j++) {
        const [p, q] = [this.beads[j - 1], this.beads[j]]
        const [dx, dy] = [q.x - p.x, q.y - p.y]
        const d = Math.hypot(dx, dy) || 0.001
        const pull = ((d - gap) / d) * 0.5
        p.x += dx * pull
        p.y += dy * pull
        q.x -= dx * pull
        q.y -= dy * pull
      }
    }
    Object.assign(this.beads[0], { x: a.x, y: a.y })
    Object.assign(last, { x: b.x, y: b.y })
    for (const q of this.beads) busiest = Math.max(busiest, Math.abs(q.x - q.px) + Math.abs(q.y - q.py))
    return busiest
  }

  get path(): string {
    const b = this.beads
    let d = `M${b[0].x.toFixed(1)} ${b[0].y.toFixed(1)}`
    for (let i = 1; i < b.length - 1; i++) {
      d += `Q${b[i].x.toFixed(1)} ${b[i].y.toFixed(1)} ${((b[i].x + b[i + 1].x) / 2).toFixed(1)} ${((b[i].y + b[i + 1].y) / 2).toFixed(1)}`
    }
    const end = b[b.length - 1]
    return `${d}L${end.x.toFixed(1)} ${end.y.toFixed(1)}`
  }
}
