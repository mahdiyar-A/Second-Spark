import { useEffect, useRef, type PointerEvent as Press } from 'react'
import type { BoardView } from '../api/types'
import { camera } from '../board/camera'
import { findPad, nearestPad, type PadRef } from '../board/geometry'
import { useGame } from '../case/game'
import { ease, still } from '../ui/motion'
import css from './Leads.module.css'
import { Rope, type P } from './rope'

type Name = 'red' | 'black'
const NAMES: Name[] = ['black', 'red']
/** Direction from the tip back up the handle, in degrees. They open in a V so close pads stay visible. */
const LEAN = { red: -14, black: 38 }
const LENGTH = 150

interface Wire { rope: Rope | null; tip: P; from: P; start: number; time: number; to: PadRef | null; held: boolean; lift: number }

const jack = (name: Name): P => {
  const box = document.querySelector(`[data-jack="${name}"]`)?.getBoundingClientRect()
  if (box?.width) return { x: box.x + box.width / 2, y: box.y + box.height / 2 }
  // On a phone the meter can be in a closed tray; the cables then leave past the edge of the board.
  const { area } = camera
  return { x: area.x + area.w + 30, y: area.y + area.h * (name === 'red' ? 0.86 : 0.95) }
}

const home = (name: Name): P => {
  const { area } = camera
  const near = innerWidth <= 960
  return near
    ? { x: area.x + area.w - 84, y: area.y + area.h - (name === 'red' ? 34 : 78) }
    : { x: area.x + area.w - (name === 'red' ? 112 : 138), y: area.y + area.h - (name === 'red' ? 62 : 128) }
}

/** The two probes and their cables, moved outside React so they keep up with the pointer. */
export function Leads({ board }: { board: BoardView }) {
  const { s, landed, place } = useGame()
  const refs = useRef<Record<Name, { wire: SVGPathElement | null; shine: SVGPathElement | null; shade: SVGPathElement | null; probe: SVGGElement | null; dark: SVGGElement | null; dimple: SVGCircleElement | null }>>({
    red: { wire: null, shine: null, shade: null, probe: null, dark: null, dimple: null },
    black: { wire: null, shine: null, shade: null, probe: null, dark: null, dimple: null },
  })
  const wires = useRef<Record<Name, Wire>>({
    red: { rope: null, tip: { x: 0, y: 0 }, from: { x: 0, y: 0 }, start: 0, time: 0, to: null, held: false, lift: 0 },
    black: { rope: null, tip: { x: 0, y: 0 }, from: { x: 0, y: 0 }, start: 0, time: 0, to: null, held: false, lift: 0 },
  })
  const wake = useRef<() => void>(() => undefined)
  const arrive = useRef(landed)
  useEffect(() => { arrive.current = landed })
  const flying = useRef(false)

  useEffect(() => {
    let frame = 0
    const goal = (name: Name): P => {
      const { to } = wires.current[name]
      const pad = to && findPad(board, to)
      if (!pad) return home(name)
      const [x, y] = camera.toScreen(pad.x, pad.y)
      return { x, y }
    }
    const step = (now: number) => {
      let moving = false
      const size = innerWidth <= 960 ? 0.62 : innerWidth < 1330 ? 0.86 : 1
      for (const name of NAMES) {
        const w = wires.current[name]
        const el = refs.current[name]
        if (!w.held) {
          const end = goal(name)
          const t = w.time ? Math.min(1, (now - w.start) / w.time) : 1
          const e = ease(t)
          const hop = Math.sin(Math.PI * t)
          w.tip = { x: w.from.x + (end.x - w.from.x) * e, y: w.from.y + (end.y - w.from.y) * e - hop * 40 }
          w.lift = t < 1 ? hop : 0
          if (t < 1) moving = true
          else w.time = 0
        } else w.lift = 1
        const angle = LEAN[name] + w.lift * (name === 'red' ? -6 : 6)
        const rad = (angle * Math.PI) / 180
        const tail = { x: w.tip.x + Math.cos(rad) * LENGTH * size, y: w.tip.y + Math.sin(rad) * LENGTH * size }
        const from = jack(name)
        w.rope ??= new Rope(18, tail, from)
        let busy = 0
        for (let i = still() ? 60 : 2; i > 0; i--) busy = w.rope.step(tail, from, name === 'red' ? 34 : innerHeight < 800 ? 14 : 60)
        if (busy > 0.75) moving = true
        const d = w.rope.path
        el.wire?.setAttribute('d', d)
        el.shine?.setAttribute('d', d)
        el.shade?.setAttribute('d', d)
        el.probe?.setAttribute('transform', `translate(${w.tip.x.toFixed(1)} ${w.tip.y.toFixed(1)}) rotate(${angle.toFixed(1)}) scale(${size})`)
        const drop = 4 + w.lift * 16
        el.dark?.setAttribute('transform', `translate(${(w.tip.x + drop * 0.6).toFixed(1)} ${(w.tip.y + drop).toFixed(1)}) rotate(${angle.toFixed(1)}) scale(${size})`)
        el.dimple?.setAttribute('cx', w.tip.x.toFixed(1))
        el.dimple?.setAttribute('cy', w.tip.y.toFixed(1))
      }
      const up = NAMES.some((q) => wires.current[q].time > 0)
      if (flying.current && !up) {
        flying.current = false
        for (const name of NAMES) {
          const el = refs.current[name].dimple
          if (wires.current[name].to && el && !still()) el.animate([{ r: 2, opacity: 0.9 }, { r: 15, opacity: 0 }], { duration: 420, easing: 'ease-out' })
        }
        arrive.current()
      }
      frame = moving || up ? requestAnimationFrame(step) : 0
    }
    wake.current = () => { if (!frame) frame = requestAnimationFrame(step) }
    for (const name of NAMES) wires.current[name].tip = home(name)
    wake.current()
    const off = camera.subscribe(() => wake.current())
    const nudge = () => wake.current()
    window.addEventListener('resize', nudge)
    const settled = setInterval(nudge, 60) // the meter slides in when a case opens
    const enough = setTimeout(() => clearInterval(settled), 1000)
    const drift = new ResizeObserver(nudge)
    const meter = document.querySelector('[data-jack="red"]')
    if (meter) drift.observe(meter)
    return () => {
      off()
      drift.disconnect()
      clearInterval(settled)
      clearTimeout(enough)
      window.removeEventListener('resize', nudge)
      cancelAnimationFrame(frame)
      frame = 0
    }
  }, [board])

  const { red, black } = s.probes
  const { step } = s
  useEffect(() => {
    const now = performance.now()
    const go = { red, black }
    for (const name of NAMES) {
      const w = wires.current[name]
      const same = w.to?.part === go[name]?.part && w.to?.pad === go[name]?.pad
      w.to = go[name]
      if (same && step !== 'flying') continue
      w.from = { ...w.tip }
      w.start = now + (name === 'black' && !still() ? 90 : 0)
      w.time = still() ? 1 : same ? 260 : 640
    }
    if (step === 'flying') flying.current = true
    wake.current()
  }, [red, black, step])

  // The jacks move with the trays, so give the cables a few frames to follow.
  useEffect(() => {
    const id = setTimeout(() => wake.current(), 60)
    return () => clearTimeout(id)
  }, [s.tray])

  const free = s.file?.mode === 'practice' && !s.file.closed_at && (step === 'ready' || step === 'read')
  const grab = (name: Name) => (e: Press<SVGGElement>) => {
    if (!free) return
    e.preventDefault()
    const el = e.currentTarget
    el.setPointerCapture(e.pointerId)
    const w = wires.current[name]
    const off = { x: w.tip.x - e.clientX, y: w.tip.y - e.clientY }
    w.held = true
    w.time = 0
    const move = (m: PointerEvent) => {
      w.tip = { x: m.clientX + off.x, y: m.clientY + off.y }
      wake.current()
    }
    const drop = () => {
      el.removeEventListener('pointermove', move)
      el.removeEventListener('pointerup', drop)
      el.removeEventListener('pointercancel', drop)
      w.held = false
      const [x, y] = camera.toBoard(w.tip.x, w.tip.y)
      const pad = nearestPad(board, x, y, 22 / camera.view.k)
      w.to = pad && { part: pad.part, pad: pad.pad }
      w.from = { ...w.tip }
      w.start = performance.now()
      w.time = pad ? 90 : 420
      wake.current()
      place(name, w.to)
    }
    el.addEventListener('pointermove', move)
    el.addEventListener('pointerup', drop)
    el.addEventListener('pointercancel', drop)
    wake.current()
  }

  return (
    <svg className={css.leads} aria-hidden="true">
      {NAMES.map((name) => (
        <g key={name}>
          <path ref={(el) => { refs.current[name].shade = el }} className={css.shade} />
          <g ref={(el) => { refs.current[name].dark = el }} className={css.dark}><path d="M0 0 40 -4 46 -9 150 -8 150 8 46 9 40 4Z" /></g>
        </g>
      ))}
      {NAMES.map((name) => (
        <g key={name}>
          <path ref={(el) => { refs.current[name].wire = el }} className={css.wire} data-lead={name} />
          <path ref={(el) => { refs.current[name].shine = el }} className={css.shine} data-lead={name} />
          <circle ref={(el) => { refs.current[name].dimple = el }} className={css.dimple} />
          <g ref={(el) => { refs.current[name].probe = el }} className={css.probe} data-free={free || undefined} onPointerDown={grab(name)}><Probe name={name} /></g>
        </g>
      ))}
    </svg>
  )
}

function Probe({ name }: { name: Name }) {
  const c = name === 'red' ? { a: '#c2321f', b: '#e4604a', d: '#7e1c10' } : { a: '#1c2226', b: '#5a666c', d: '#0a0d0f' }
  return (
    <g>
      <path d="M-4 -12H156V14H-4Z" fill="transparent" />
      <path d="M0 0 20 -2.1 34 -2.6V2.6L20 2.1Z" fill="url(#tin)" stroke="#6d797e" strokeWidth="0.6" />
      <path d="M34 -3.6h9l4 -4.4h6v16h-6l-4 -4.4h-9z" fill={c.d} />
      <path d="M53 -11c4 0 5 2 5 11s-1 11-5 11c-3 0-4-3-4-11s1-11 4-11z" fill={c.a} stroke={c.d} />
      <path d="M57 -7.4C70 -8.6 76 -5.6 90 -5.8S132 -7.4 144 -5V5C132 7.4 104 5.6 90 5.8S70 8.6 57 7.4Z" fill={c.a} stroke={c.d} strokeWidth="0.8" />
      <path d="M60 -4.6C74 -5.4 80 -3 92 -3.2S130 -4.4 142 -2.8" stroke={c.b} strokeWidth="2" fill="none" strokeLinecap="round" />
      {[64, 69, 74, 79, 84].map((x) => <path key={x} d={`M${x} -5V5.4`} stroke={c.d} strokeWidth="1.5" />)}
      <path d="M144 -4h5l5 1.4v5.2l-5 1.4h-5z" fill={c.d} />
      <text x="116" y="2.4" fontSize="6.4" textAnchor="middle" fill="#fff" opacity="0.92" className={css.mark}>{name === 'red' ? 'VΩ +' : 'COM'}</text>
    </g>
  )
}
