import { useEffect, useMemo, useRef } from 'react'
import type { BoardView } from '../api/types'
import { camera } from '../board/camera'
import { bodyBox, centre, nearestEdge } from '../board/geometry'
import { supplyPart } from '../board/power'

/** The cable that powers the board. It runs under the board and plugs in at the edge its socket faces. */
export function SupplyCable({ board, live }: { board: BoardView; live: boolean }) {
  const cable = useRef<SVGPathElement>(null)
  const shine = useRef<SVGPathElement>(null)
  const plug = useRef<SVGGElement>(null)
  const plan = useMemo(() => {
    const part = supplyPart(board)
    if (!part) return null
    const edge = nearestEdge(part, board)
    const b = bodyBox(part, board)
    const [cx, cy] = centre(part)
    const at = { top: [cx, b.y], bottom: [cx, b.y + b.h], left: [b.x, cy], right: [b.x + b.w, cy] }[edge]
    return { at: at as [number, number], edge, wide: edge === 'top' || edge === 'bottom' ? b.w : b.h }
  }, [board])
  useEffect(() => {
    if (!plan) return
    const draw = () => {
      const { at, edge, wide } = plan
      const [x, y] = camera.toScreen(...at)
      const [ux, uy] = { top: [0, -1], right: [1, 0], bottom: [0, 1], left: [-1, 0] }[edge]
      const k = camera.view.k
      const z = (k * wide) / 11
      // The plug is a right-angle one: the cable leaves it sideways, along the board's edge.
      const [sx, sy] = [-uy, ux]
      const end = [x + (ux * 2.6 + sx * 4.6) * z, y + (uy * 2.6 + sy * 4.6) * z]
      const box = document.querySelector('[data-tip-anchor="supply"]')?.getBoundingClientRect()
      const to = box?.width ? [box.x + 16, box.y + box.height * 0.45] : [innerWidth + 20, camera.area.y + camera.area.h * 0.9]
      const right = camera.toScreen(board.width, 0)[0] + 54
      const d = edge === 'top'
        ? `M${end[0]} ${end[1]}C${right - 20} ${end[1]} ${right} ${end[1] + 8} ${right} ${end[1] + 90}S${to[0] - 90} ${to[1]} ${to[0]} ${to[1]}`
        : `M${end[0]} ${end[1]}C${end[0] + sx * 90 * z / 8} ${end[1] + sy * 60} ${to[0] - 90} ${to[1]} ${to[0]} ${to[1]}`
      cable.current?.setAttribute('d', d)
      shine.current?.setAttribute('d', d)
      plug.current?.setAttribute('transform', `translate(${x} ${y}) rotate(${{ top: 0, right: 90, bottom: 180, left: 270 }[edge]}) scale(${z})`)
    }
    const settled = setTimeout(draw, 900) // the supply slides in when a case opens
    const off = camera.subscribe(draw)
    return () => { clearTimeout(settled); off() }
  }, [plan, board])
  if (!plan) return null
  return (
    <svg aria-hidden="true" style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', zIndex: 1, pointerEvents: 'none' }}>
      <path ref={cable} fill="none" stroke="#3b474d" strokeWidth="9" />
      <path ref={shine} fill="none" stroke="#6c7b83" strokeWidth="2.4" transform="translate(-1.5 -1.5)" />
      <g ref={plug}>
        <path d="M-4.6 -0.1h9.2v-1.2h-9.2z" fill="#c3cbcd" />
        <path d="M3 -3.4h3v1.6h-3z" fill="#1c2226" />
        <path d="M-4.4 -1.1h8.2l0.6 -0.5v-2l-0.6 -0.5h-7.6l-0.6 0.5z" fill="#2a3338" stroke="#11181b" strokeWidth="0.12" />
        <path d="M-3.9 -3.8h7.4" stroke="#5a666c" strokeWidth="0.16" />
        <circle cx="0" cy="-2.6" r="0.34" fill={live ? '#ff7a52' : '#55636a'} />
      </g>
    </svg>
  )
}
