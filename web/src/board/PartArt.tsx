import { memo } from 'react'
import type { BoardView, Part } from '../api/types'
import { bodyBox, centre, chipFrame, lookOf, marking, nearestEdge, padHalf, passiveFrame, pitchOf, plugFrame, straight, type Box } from './geometry'

type Frame = Pick<BoardView, 'width' | 'height'>

/** The colour is written in the value or in the job. */
export const ledTint = ({ value, job }: Pick<Part, 'value' | 'job'>) => /\b(blue|green)\b/i.exec(`${value} ${job}`)?.[1].toLowerCase() ?? 'red'

const Rect = ({ b, r = 0.1, fill, ...rest }: { b: Box; r?: number; fill: string; stroke?: string; strokeWidth?: number; opacity?: number }) => (
  <rect x={b.x} y={b.y} width={b.w} height={b.h} rx={r} fill={fill} {...rest} />
)

function Passive({ part }: { part: Part }) {
  const f = passiveFrame(part)
  const { length: l, width: w } = f
  const cap = l * 0.2
  const turned = f.angle > 90 || f.angle < -90
  const code = marking(part.kind, part.value)
  return (
    <g transform={`translate(${f.cx} ${f.cy}) rotate(${f.angle})`}>
      <rect x={-l / 2} y={-w / 2} width={l} height={w} rx={w * 0.08} fill="url(#tin)" />
      {part.kind === 'resistor' && (
        <>
          <rect x={-l / 2 + cap} y={-w / 2} width={l - 2 * cap} height={w} fill="url(#ceramic)" />
          <rect x={-l / 2 + cap} y={-w / 2} width={l - 2 * cap} height={w * 0.09} fill="#fff" opacity="0.2" />
          {w > 0.55 && (
            <text transform={turned ? 'rotate(180)' : undefined} y={w * 0.2} fontSize={w * 0.56} textLength={(l - 2 * cap) * 0.74}
              textAnchor="middle" lengthAdjust="spacingAndGlyphs" fill="#eceee9" className="laser">{code}</text>
          )}
        </>
      )}
      {part.kind === 'capacitor' && (
        <>
          <rect x={-l / 2 + cap * 0.95} y={-w / 2} width={l - 1.9 * cap} height={w} fill="url(#mlcc)" />
          <rect x={-l / 2 + cap} y={-w * 0.36} width={l - 2 * cap} height={w * 0.12} rx={w * 0.06} fill="#fff" opacity="0.28" />
          <path d={`M${-l / 2 + cap * 0.95} ${-w / 2}v${w}M${l / 2 - cap * 0.95} ${-w / 2}v${w}`} stroke="#5d3d20" strokeWidth={w * 0.05} opacity="0.6" />
        </>
      )}
      {part.kind === 'ferrite' && (
        <>
          <rect x={-l / 2 + cap} y={-w / 2} width={l - 2 * cap} height={w} fill="url(#ferrite)" />
          <path d={`M${-l * 0.2} ${-w * 0.12}h${l * 0.4}M${-l * 0.2} ${w * 0.12}h${l * 0.4}`} stroke="#8d9096" strokeWidth={w * 0.05} opacity="0.55" />
        </>
      )}
      {part.kind === 'diode' && (
        <>
          <rect x={-l / 2 + cap * 0.7} y={-w * 0.56} width={l - 1.4 * cap} height={w * 1.12} rx={w * 0.06} fill="url(#epoxy)" />
          <rect x={-l / 2 + cap * 1.1} y={-w * 0.56} width={l * 0.09} height={w * 1.12} fill="#dfe5e4" />
          {w > 0.7 && <path d={`M${l * 0.12} ${-w * 0.2}V${w * 0.2}L${-l * 0.08} 0zM${-l * 0.08} ${-w * 0.2}V${w * 0.2}`} fill="none" stroke="#9aa6aa" strokeWidth={w * 0.06} strokeLinejoin="round" />}
        </>
      )}
      {part.kind === 'fuse' && (
        <>
          <rect x={-l / 2 + cap} y={-w / 2} width={l - 2 * cap} height={w} fill="#2f6b4a" />
          <rect x={-l / 2 + cap} y={-w / 2} width={l - 2 * cap} height={w * 0.1} fill="#fff" opacity="0.22" />
          <path d={`M${-l * 0.2} ${w * 0.05}q${l * 0.1} ${-w * 0.42} ${l * 0.2} 0t${l * 0.2} 0`} fill="none" stroke="#dcebe0" strokeWidth={w * 0.08} strokeLinecap="round" />
        </>
      )}
      {part.kind === 'led' && (
        <>
          <rect x={-l / 2 + cap * 0.7} y={-w / 2} width={l - 1.4 * cap} height={w} rx={w * 0.06} fill="#e9e6da" />
          <rect x={-l * 0.24} y={-w * 0.4} width={l * 0.48} height={w * 0.8} rx={w * 0.2} fill={`url(#dome-${ledTint(part)})`} />
          <path d={`M${-l * 0.02} ${-w * 0.16}L${l * 0.07} 0L${-l * 0.02} ${w * 0.16}`} fill="none" stroke="#fff" opacity="0.4" strokeWidth={w * 0.05} />
          <ellipse cx={-l * 0.1} cy={-w * 0.2} rx={l * 0.07} ry={w * 0.09} fill="#fff" opacity="0.7" />
          <path d={`M${-l / 2 + cap * 0.95} ${-w / 2}v${w}`} stroke="#2f8f56" strokeWidth={w * 0.1} />
        </>
      )}
    </g>
  )
}

function Chip({ part }: { part: Part }) {
  const { body: b, leads } = chipFrame(part)
  const big = part.pads.length > 16
  const m = Math.min(b.w, b.h)
  const one = part.pads.find((p) => p.number === '1') ?? part.pads[0]
  const dot = {
    x: Math.max(b.x + m * 0.13, Math.min(b.x + b.w - m * 0.13, one.x)),
    y: Math.max(b.y + m * 0.13, Math.min(b.y + b.h - m * 0.13, one.y)),
  }
  const tall = b.h > b.w * 1.15
  const lines = big ? splitName(part.value) : [part.value.replace(/[-_].*$/, ''), part.value.replace(/^[^-_]*[-_]?/, '')].filter(Boolean)
  const wide = (tall ? b.h : b.w) * (big ? 0.66 : 0.62)
  const size = Math.min((tall ? b.w : b.h) * (big ? 0.13 : 0.24), (wide / Math.max(...lines.map((t) => t.length))) * 1.45)
  return (
    <g>
      {leads.map((l, i) => {
        const [cx, cy] = [l.x2 - l.x1, l.y2 - l.y1]
        const len = Math.hypot(cx, cy) || 1
        const [ux, uy] = [cx / len, cy / len]
        const knee = len * 0.42
        return (
          <g key={i}>
            <path d={`M${l.x1} ${l.y1}L${l.x2} ${l.y2}`} stroke="#7f8a8e" strokeWidth={l.w} />
            <path d={`M${l.x1 + ux * knee} ${l.y1 + uy * knee}L${l.x2} ${l.y2}`} stroke="#d9dfe0" strokeWidth={l.w * 0.82} />
            <path d={`M${l.x1 + ux * knee * 0.8} ${l.y1 + uy * knee * 0.8}l${ux * len * 0.1} ${uy * len * 0.1}`} stroke="#fff" strokeWidth={l.w * 0.82} />
          </g>
        )
      })}
      <Rect b={b} r={m * 0.025} fill="#101416" />
      <Rect b={{ x: b.x + m * 0.02, y: b.y + m * 0.02, w: b.w - m * 0.04, h: b.h - m * 0.05 }} r={m * 0.03} fill="url(#epoxy)" />
      <path d={`M${b.x + m * 0.04} ${b.y + b.h - m * 0.06}V${b.y + m * 0.04}H${b.x + b.w - m * 0.04}`} fill="none" stroke="#69747a" strokeWidth={m * 0.014} opacity="0.8" />
      <circle cx={dot.x} cy={dot.y} r={m * 0.055} fill="#14181a" stroke="#58636a" strokeWidth={m * 0.012} />
      <g transform={`translate(${b.x + b.w / 2} ${b.y + b.h / 2})${tall ? ' rotate(-90)' : ''}`} className="laser" fill="#b9c2c4" textAnchor="middle">
        {lines.map((t, i) => (
          <text key={t} y={(i - (lines.length - 1) / 2) * size * 1.35 + size * 0.35} fontSize={size}>{t}</text>
        ))}
      </g>
    </g>
  )
}

const splitName = (v: string) => (v.length > 9 ? [v.slice(0, Math.ceil(v.length / 2) + 1), v.slice(Math.ceil(v.length / 2) + 1)] : [v])

function Header({ part }: { part: Part }) {
  const h = Math.min(pitchOf(part), 2.54) / 2
  const c = h * 0.28
  return (
    <g>
      {part.pads.map((p, i) => (
        <g key={i} transform={`translate(${p.x} ${p.y})`}>
          <path d={`M${-h + c} ${-h}H${h - c}L${h} ${-h + c}V${h - c}L${h - c} ${h}H${-h + c}L${-h} ${h - c}V${-h + c}Z`} fill="url(#nylon)" />
          <path d={`M${-h} ${h - c}V${-h + c}L${-h + c} ${-h}H${h - c}`} fill="none" stroke="#5c656b" strokeWidth="0.06" />
          <rect x={-h * 0.42} y={-h * 0.42} width={h * 0.84} height={h * 0.84} fill="#0c0f11" />
          <rect x={-h * 0.27} y={-h * 0.27} width={h * 0.54} height={h * 0.54} rx="0.06" fill="url(#gold)" />
          <path d={`M${-h * 0.27} ${-h * 0.27}L0 0L${h * 0.27} ${-h * 0.27}`} fill="#fff2c4" opacity="0.65" />
        </g>
      ))}
    </g>
  )
}

function Usb({ part, board }: { part: Part; board: Frame }) {
  const b = bodyBox(part, board)
  const edge = nearestEdge(part, board)
  const [cx, cy] = [b.x + b.w / 2, b.y + b.h / 2]
  const turn = { top: 0, right: 90, bottom: 180, left: 270 }[edge]
  const [w, h] = edge === 'top' || edge === 'bottom' ? [b.w, b.h] : [b.h, b.w]
  return (
    <g transform={`translate(${cx} ${cy}) rotate(${turn})`}>
      {[-1, 1].flatMap((s) => [-0.18, 0.3].map((y) => (
        <rect key={`${s}${y}`} x={s * (w / 2 + 0.12) - 0.35} y={h * y - 0.55} width="0.7" height="1.1" rx="0.3" fill="url(#tin)" />
      )))}
      <rect x={-w / 2} y={-h / 2} width={w} height={h} rx="0.55" fill="url(#steel)" stroke="#6d797e" strokeWidth="0.08" />
      <rect x={-w / 2} y={-h / 2} width={w} height="0.5" rx="0.24" fill="#eff3f3" />
      <path d={`M${-w / 2 + 0.5} ${-h / 2 + 0.62}H${w / 2 - 0.5}`} stroke="#6d797e" strokeWidth="0.07" />
      <path d={`M0 ${-h / 2 + 0.62}V${h / 2}`} stroke="#8c979b" strokeWidth="0.06" />
      <path d={`M-0.5 ${h * 0.12}h1l-0.18 0.5h-0.64z`} fill="#8c979b" />
      {[-1, 1].map((s) => (
        <g key={s}>
          <path d={`M${s * w * 0.27 - 0.7} ${-h * 0.18}v1.7h1.4v-1.7`} fill="#aab4b7" stroke="#6d797e" strokeWidth="0.07" />
          <circle cx={s * w * 0.27} cy={h * 0.28} r="0.36" fill="#5f6b70" />
        </g>
      ))}
      <path d={`M${-w * 0.42} ${-h * 0.28}V${h * 0.36}`} stroke="#fff" strokeWidth="0.2" opacity="0.5" strokeLinecap="round" />
    </g>
  )
}

/** The socket of a battery or a sensor cable, open towards the edge of the board. */
function Plug({ part }: { part: Part }) {
  const { body: b, turn, contacts, mounts } = plugFrame(part)!
  const [w, h] = turn % 180 ? [b.h, b.w] : [b.w, b.h]
  const pale = contacts.length < 4
  const c = pale ? { side: '#cfc6ae', top: '#f1ebd9', edge: '#fffdf3', line: '#a69c80', deep: '#5d553f' } : { side: '#15191b', top: '#2b3236', edge: '#66727a', line: '#0b0d0e', deep: '#050607' }
  const step = w / (contacts.length + 1)
  return (
    <g>
      {[...contacts, ...mounts].map((p, i) => {
        const [hx, hy] = padHalf(p)
        return <Rect key={i} b={{ x: p.x - hx * 0.72, y: p.y - hy * 0.8, w: hx * 1.44, h: hy * 1.6 }} r={0.08} fill="url(#tin)" />
      })}
      <g transform={`translate(${b.x + b.w / 2} ${b.y + b.h / 2}) rotate(${turn})`}>
        <rect x={-w / 2} y={-h / 2} width={w} height={h} rx={h * 0.04} fill={c.side} />
        <rect x={-w / 2 + w * 0.02} y={-h / 2 + h * 0.03} width={w * 0.96} height={h * 0.9} rx={h * 0.03} fill={c.top} />
        <path d={`M${-w * 0.47} ${h * 0.4}V${-h * 0.45}H${w * 0.47}`} fill="none" stroke={c.edge} strokeWidth={h * 0.018} opacity="0.8" />
        <path d={`M${-w * 0.36} ${-h / 2}V${-h * 0.12}H${w * 0.36}V${-h / 2}`} fill={c.deep} stroke={c.line} strokeWidth={h * 0.015} />
        {contacts.map((_, i) => <rect key={i} x={-w / 2 + step * (i + 1) - w * 0.018} y={-h * 0.44} width={w * 0.036} height={h * 0.3} fill="url(#gold)" />)}
        {[-1, 1].map((s) => <path key={s} d={`M${s * w * 0.42} ${-h / 2}v${h * 0.26}`} stroke={c.line} strokeWidth={w * 0.03} />)}
        <path d={`M${-w * 0.4} ${h * 0.18}H${w * 0.4}`} stroke={c.line} strokeWidth={h * 0.014} opacity="0.7" />
      </g>
    </g>
  )
}

const Pads = ({ part, grow = 1 }: { part: Part; grow?: number }) => part.pads.map((p, i) => {
  const [hx, hy] = padHalf(p)
  return <Rect key={i} b={{ x: p.x - hx * 0.8 * grow, y: p.y - hy * 0.8 * grow, w: hx * 1.6 * grow, h: hy * 1.6 * grow }} r={Math.min(hx, hy) * 0.4} fill="url(#tin)" />
})

/** The round power socket, with its hole to the edge of the board. */
function Jack({ part, board }: { part: Part; board: Frame }) {
  const b = bodyBox(part, board)
  const turn = { top: 0, right: 90, bottom: 180, left: 270 }[nearestEdge(part, board)]
  const [w, h] = turn % 180 ? [b.h, b.w] : [b.w, b.h]
  return (
    <g>
      <Pads part={part} />
      <g transform={`translate(${b.x + b.w / 2} ${b.y + b.h / 2}) rotate(${turn})`}>
        <rect x={-w / 2} y={-h / 2} width={w} height={h} rx="0.4" fill="url(#epoxy)" />
        <rect x={-w / 2} y={-h / 2} width={w} height={h * 0.26} rx="0.4" fill="#0f1214" />
        <path d={`M${-w * 0.45} ${h * 0.46}V${-h * 0.2}H${w * 0.45}V${h * 0.46}`} fill="none" stroke="#5c656b" strokeWidth="0.09" />
        <path d={`M${-w * 0.36} ${h * 0.44}V${-h * 0.1}A${w * 0.36} ${w * 0.2} 0 0 1 ${w * 0.36} ${-h * 0.1}V${h * 0.44}Z`} fill="#22282b" stroke="#454e53" strokeWidth="0.07" />
        <path d={`M${-w * 0.2} ${h * 0.36}V0`} stroke="#8a969c" strokeWidth="0.22" opacity="0.45" strokeLinecap="round" />
        <rect x={-w * 0.07} y={-h / 2 + 0.2} width={w * 0.14} height={h * 0.2} fill="url(#gold)" />
      </g>
    </g>
  )
}

function Card({ part, board }: { part: Part; board: Frame }) {
  const b = bodyBox(part, board)
  const m = Math.min(b.w, b.h)
  return (
    <g>
      <Pads part={part} />
      <Rect b={b} r={0.3} fill="url(#steel)" stroke="#6d797e" strokeWidth={0.08} />
      <Rect b={{ x: b.x + m * 0.07, y: b.y + m * 0.07, w: b.w - m * 0.14, h: b.h - m * 0.14 }} r={0.2} fill="none" stroke="#f3f6f6" strokeWidth={0.07} />
      <text x={b.x + b.w / 2} y={b.y + b.h / 2 + m * 0.05} fontSize={m * 0.14} textAnchor="middle" fill="#4c585d" className="laser">microSD</text>
    </g>
  )
}

function Screws({ part, board }: { part: Part; board: Frame }) {
  const b = bodyBox(part, board)
  const r = pitchOf(part) * 0.32
  return (
    <g>
      <Rect b={b} r={0.25} fill="#1f6b4a" />
      <Rect b={{ x: b.x + 0.2, y: b.y + 0.2, w: b.w - 0.4, h: b.h - 0.55 }} r={0.2} fill="#2f8a62" />
      {part.pads.map((p, i) => (
        <g key={i} transform={`translate(${p.x} ${p.y}) rotate(${24 + i * 37})`}>
          <circle r={r * 1.2} fill="#0f3a28" />
          <circle r={r} fill="url(#steel)" stroke="#6d797e" strokeWidth="0.07" />
          <path d={`M${-r * 0.8} 0H${r * 0.8}`} stroke="#4d585d" strokeWidth={r * 0.26} />
        </g>
      ))}
    </g>
  )
}

function Tact({ part, board }: { part: Part; board: Frame }) {
  const b = bodyBox(part, board)
  const [cx, cy] = [b.x + b.w / 2, b.y + b.h / 2]
  const r = Math.min(b.w, b.h) * 0.27
  return (
    <g>
      {part.pads.map((p, i) => (
        <path key={i} d={`M${cx + (p.x - cx) * 0.6} ${cy + (p.y - cy) * 0.6}L${p.x} ${p.y}`} stroke="url(#tin)" strokeWidth="0.95" />
      ))}
      {part.pads.map((p, i) => <path key={i} d={`M${cx + (p.x - cx) * 0.6} ${cy + (p.y - cy) * 0.6}L${p.x} ${p.y}`} stroke="#c3cbcd" strokeWidth="0.95" />)}
      <Rect b={b} r={0.3} fill="#1c2124" />
      <Rect b={{ x: b.x + 0.18, y: b.y + 0.18, w: b.w - 0.36, h: b.h - 0.36 }} r={0.25} fill="url(#steel)" />
      {[[0.45, 0.45], [b.w - 0.45, 0.45], [0.45, b.h - 0.45], [b.w - 0.45, b.h - 0.45]].map(([x, y]) => (
        <circle key={`${x}${y}`} cx={b.x + x} cy={b.y + y} r="0.17" fill="#4d585d" />
      ))}
      <circle cx={cx} cy={cy} r={r * 1.24} fill="#66737a" />
      <circle cx={cx} cy={cy} r={r} fill="url(#nylon)" />
      <path d={`M${cx - r * 0.66} ${cy - r * 0.2}A${r * 0.7} ${r * 0.7} 0 0 1 ${cx + r * 0.2} ${cy - r * 0.66}`} stroke="#8a969c" strokeWidth="0.12" fill="none" strokeLinecap="round" />
    </g>
  )
}

function Slide({ part, board }: { part: Part; board: Frame }) {
  const b = bodyBox(part, board)
  const tall = b.h > b.w
  const toLeft = b.x + b.w / 2 < board.width / 2
  const knob = tall
    ? { x: toLeft ? b.x - 1.5 : b.x + b.w - 0.1, y: b.y + b.h * 0.24, w: 1.6, h: b.h * 0.24 }
    : { x: b.x + b.w * 0.24, y: b.y - 1.5, w: b.w * 0.24, h: 1.6 }
  return (
    <g>
      {part.pads.map((p, i) => {
        const [hx, hy] = padHalf(p)
        return <Rect key={i} b={{ x: p.x - hx * 0.7, y: p.y - hy * 0.7, w: hx * 1.4, h: hy * 1.4 }} r={0.08} fill="url(#tin)" />
      })}
      <Rect b={knob} r={0.18} fill="url(#nylon)" />
      <path d={tall ? `M${knob.x + 0.35} ${knob.y + 0.25}v${knob.h - 0.5}M${knob.x + 0.75} ${knob.y + 0.25}v${knob.h - 0.5}` : `M${knob.x + 0.25} ${knob.y + 0.35}h${knob.w - 0.5}`} stroke="#5c666c" strokeWidth="0.1" />
      <Rect b={b} r={0.18} fill="url(#steel)" stroke="#6d797e" strokeWidth={0.07} />
      <Rect b={{ x: b.x + b.w * 0.24, y: b.y + b.h * 0.3, w: b.w * 0.2, h: b.h * 0.4 }} r={0.12} fill="#4f5b60" />
      <path d={`M${b.x + b.w * 0.78} ${b.y + 0.5}V${b.y + b.h - 0.5}`} stroke="#fff" strokeWidth="0.14" opacity="0.55" />
    </g>
  )
}

function Crystal({ part }: { part: Part }) {
  const [x1, y1, x2, y2] = part.bbox
  const m = Math.min(x2 - x1, y2 - y1)
  const b = { x: x1 + m * 0.07, y: y1 + m * 0.07, w: x2 - x1 - m * 0.14, h: y2 - y1 - m * 0.14 }
  const tall = b.h > b.w
  const text = /mhz/i.test(part.value) ? part.value.replace(/mhz/i, '.000') : part.value.slice(0, 7)
  return (
    <g>
      <Rect b={b} r={0.2} fill="#c9bfa4" />
      <Rect b={{ x: b.x + m * 0.06, y: b.y + m * 0.06, w: b.w - m * 0.12, h: b.h - m * 0.12 }} r={0.32} fill="url(#steel)" stroke="#8c979b" strokeWidth={0.06} />
      <Rect b={{ x: b.x + m * 0.14, y: b.y + m * 0.14, w: b.w - m * 0.28, h: b.h - m * 0.28 }} r={0.24} fill="none" stroke="#f3f6f6" strokeWidth={0.06} />
      <text transform={`translate(${b.x + b.w / 2} ${b.y + b.h / 2})${tall ? ' rotate(-90)' : ''}`} y={m * 0.07} fontSize={m * 0.21} textAnchor="middle" fill="#4c585d" className="laser">{text}</text>
    </g>
  )
}

export const PartArt = memo(function PartArt({ part, board }: { part: Part; board: Frame }) {
  switch (lookOf(part)) {
    case 'passive': return <Passive part={part} />
    case 'chip': {
      const { part: even, tilt } = straight(part)
      const [x, y] = centre(part)
      return tilt ? <g transform={`rotate(${tilt} ${x} ${y})`}><Chip part={even} /></g> : <Chip part={part} />
    }
    case 'header': return <Header part={part} />
    case 'usb': return <Usb part={part} board={board} />
    case 'plug': return <Plug part={part} />
    case 'jack': return <Jack part={part} board={board} />
    case 'card': return <Card part={part} board={board} />
    case 'screws': return <Screws part={part} board={board} />
    case 'lands': return <g><Pads part={part} grow={1.15} /></g>
    case 'tact': return <Tact part={part} board={board} />
    case 'slide': return <Slide part={part} board={board} />
    case 'crystal': return <Crystal part={part} />
    default: {
      const b = bodyBox(part, board)
      const [x, y] = centre(part)
      return (
        <g>
          <Rect b={b} r={0.2} fill="url(#epoxy)" />
          <text x={x} y={y + b.h * 0.08} fontSize={Math.min(b.h * 0.26, 1, (b.w * 1.4) / part.value.length)} textAnchor="middle" fill="#b9c2c4" className="laser">{part.value}</text>
        </g>
      )
    }
  }
})
