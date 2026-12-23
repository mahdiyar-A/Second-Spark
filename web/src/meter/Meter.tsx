import type { KeyboardEvent } from 'react'
import { useGame } from '../case/game'
import { showReading } from '../case/next'
import { currentTest } from '../case/reducer'
import { FreshSlip } from '../clues/Slips'
import { Screw } from '../ui/bits'
import { Digits, useShown } from './Lcd'
import { DIALS, type Dial } from './match'
import css from './Meter.module.css'

const ANGLE: Record<Dial, number> = { off: -84, voltage: -42, resistance: 0, continuity: 42, diode: 84 }
const NAME: Record<Dial, string> = {
  off: 'Off', voltage: 'Volts: how strong the push is', resistance: 'Ohms: how hard it is for current to pass',
  continuity: 'Continuity: beeps when two points are joined', diode: 'Diode: tests LEDs and other one-way parts',
}
const UNIT: Record<Dial, string> = { off: '', voltage: 'V', resistance: 'Ω', continuity: 'Ω', diode: 'V' }

function Mark({ dial }: { dial: Dial }) {
  switch (dial) {
    case 'off': return <text className={css.dialText} fontSize="12">OFF</text>
    case 'voltage': return <g><text className={css.dialText} y="-1">V</text><path d="M-8 6h16M-8 9.5h3.5M-1.8 9.5h3.6M4.5 9.5H8" stroke="currentColor" strokeWidth="1.6" /></g>
    case 'resistance': return <text className={css.dialText} fontSize="19" y="7">Ω</text>
    case 'continuity': return <g fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><circle cx="-7" r="1.6" fill="currentColor" /><path d="M-2 -4a6 6 0 0 1 0 8M2.5 -7a10 10 0 0 1 0 14M7 -10a14 14 0 0 1 0 20" /></g>
    case 'diode': return <g stroke="currentColor" strokeWidth="2" fill="currentColor"><path d="M-12 0H12" /><path d="M-5 -6V6L5 0Z" /><path d="M5 -6.5V6.5" /></g>
  }
}

export function Meter() {
  const { s, turn } = useGame()
  const test = currentTest(s)
  const hunting = s.step === 'measuring'
  const showing = s.step === 'read' || s.step === 'saving'
  const display = showing && s.reading ? showReading(test, s.reading.display) : null
  const off = s.dial === 'off' && !showing
  const lcd = useShown(display, hunting && s.dial !== 'off', off)
  const looking = s.dial === 'off' && (s.step === 'flying' || hunting)
  const value = typeof s.reading?.value === 'number' ? s.reading.value : null
  const bar = showing && value !== null ? barLevel(value, s.reading!.unit) : showing && s.reading?.display.startsWith('OL') ? 40 : 0

  const step = (e: KeyboardEvent) => {
    const by = e.key === 'ArrowRight' || e.key === 'ArrowUp' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowDown' ? -1 : 0
    if (!by) return
    e.preventDefault()
    turn(DIALS[Math.max(0, Math.min(DIALS.length - 1, DIALS.indexOf(s.dial) + by))])
  }

  return (
    <section className={css.meter} aria-label="Multimeter" data-tip-anchor="meter">
      <svg viewBox="0 0 300 446" className={css.body}>
        <path d="M34 14h232c14 0 24 9 25 23l3 118c0 10-7 14-7 24s6 14 6 24l-4 203c-1 16-11 26-27 26H38c-16 0-26-10-27-26L7 203c0-10 6-14 6-24s-7-14-7-24L9 37c1-14 11-23 25-23z" fill="#0e1a20" opacity="0.28" transform="translate(7 11)" />
        <path d="M34 4h232c14 0 24 9 25 23l3 118c0 10-7 14-7 24s6 14 6 24l-4 217c-1 16-11 26-27 26H38c-16 0-26-10-27-26L7 193c0-10 6-14 6-24s-7-14-7-24L9 27C10 13 20 4 34 4z" fill="#e3a51d" stroke="#8a5f08" strokeWidth="1.4" />
        <path d="M34 8h232c12 0 20 8 21 19" fill="none" stroke="#ffdf8c" strokeWidth="3" strokeLinecap="round" />
        <path d="M13 28L10 145" fill="none" stroke="#ffd672" strokeWidth="2.4" strokeLinecap="round" />
        {[212, 226, 240, 254, 268, 282].map((y) => <path key={y} d={`M291 ${y}l-9 3`} stroke="#a8740c" strokeWidth="4" strokeLinecap="round" />)}
        <rect x="25" y="18" width="250" height="402" rx="15" fill="#26333b" stroke="#111a1f" strokeWidth="2" />
        <path d="M27 60V34a14 14 0 0 1 14 -14H258" fill="none" stroke="#5b6d77" strokeWidth="1.6" />
        <Screw x={41} y={34} r={6} out={s.panel !== null} /><Screw x={259} y={34} r={6} out={s.panel !== null} />
        <Screw x={41} y={404} r={6} out={s.panel !== null} /><Screw x={259} y={404} r={6} out={s.panel !== null} />

        <rect x="42" y="48" width="216" height="112" rx="8" fill="#0d1417" />
        <rect x="48" y="54" width="204" height="100" rx="4" fill={off && !looking ? '#9aa78c' : '#b6c5a2'} className={css.glass} />
        <g className={css.lcd}>
          <g fontSize="9">
            <text x="56" y="68" data-on={s.file?.simulated || undefined}>SIMULATED</text>
            <text x="133" y="68" data-on={hunting || undefined}>AUTO</text>
            <text x="169" y="68" data-on={showing || undefined}>HOLD</text>
            <g transform="translate(222 60)" className={css.battery}><path d="M0 0h17v9H0zM17 2.6h2.4v3.8H17z" fill="none" stroke="#1d2a1e" /><path d="M2 2h3.4v5H2zM6.6 2H10v5H6.6zM11.2 2h3.4v5h-3.4z" fill="#1d2a1e" /></g>
          </g>
          {lcd.word === null && !looking ? <g transform="translate(74 78) scale(0.88)"><Digits digits={lcd.digits} minus={lcd.minus} /></g> : null}
          {looking && <text x="150" y="112" className={css.word}>looking</text>}
          {lcd.word !== null && <text x="150" y="112" className={css.word} textLength={lcd.word.length > 13 ? 186 : undefined} lengthAdjust="spacingAndGlyphs">{lcd.word}</text>}
          {lcd.word === null && !looking && <text x="244" y="108" textAnchor="end" className={css.unit}>{lcd.unit || (off ? '' : UNIT[s.dial])}</text>}
          <g transform="translate(56 141)">
            {Array.from({ length: 41 }, (_, i) => (
              <path key={i} d={`M${i * 4.65} ${i % 10 === 0 ? 0 : 3}V8`} stroke="#1d2a1e" strokeWidth="2" opacity={i <= bar && showing ? 0.95 : 0.15} />
            ))}
          </g>
        </g>
        <path d="M52 58h84l-44 92H52z" fill="#fff" opacity="0.08" />

        <g transform="translate(150 268)">
          <circle r="80" fill="#1d282e" />
          {DIALS.map((d) => {
            const a = ((ANGLE[d] - 90) * Math.PI) / 180
            const on = d === s.dial
            return (
              <g key={d} transform={`translate(${Math.cos(a) * 87} ${Math.sin(a) * 82})`} className={css.stop} data-on={on || undefined}
                onClick={() => turn(d)}>
                <title>{NAME[d]}</title>
                <circle r="19" fill="transparent" />
                <Mark dial={d} />
                <path d="M0 0" />
              </g>
            )
          })}
          <g role="slider" tabIndex={0} aria-label="Meter dial" aria-valuemin={0} aria-valuemax={4} aria-valuenow={DIALS.indexOf(s.dial)}
            aria-valuetext={NAME[s.dial]} onKeyDown={step} className={css.dial} onClick={() => turn(DIALS[(DIALS.indexOf(s.dial) + 1) % DIALS.length])}>
            <circle r="58" fill="#0d1417" cy="4" opacity="0.6" />
            <g className={css.knob} style={{ transform: `rotate(${ANGLE[s.dial]}deg)` }}>
              <circle r="56" fill="#34444d" stroke="#0d1417" strokeWidth="1.5" />
              {Array.from({ length: 36 }, (_, i) => <path key={i} d="M0 -55.4V-50" stroke="#16211f" strokeWidth="2.6" transform={`rotate(${i * 10})`} />)}
              <circle r="46" fill="#3d4f59" />
              <path d="M-13 -49h26l3 8V38c0 8-7 11-16 11s-16-3-16-11V-41z" fill="#26333b" stroke="#17232a" />
              <path d="M-11 -46h8V44c-6 -1-10 -3-10 -8V-41z" fill="#5a6d77" opacity="0.7" />
              <path d="M0 -47l5 9h-10z" fill="#fff" /><path d="M0 -36V-14" stroke="#fff" strokeWidth="3.4" strokeLinecap="round" />
            </g>
          </g>
        </g>

        <g>
          <path d="M96 380C118 366 182 366 204 380" fill="none" stroke="#8fa1aa" strokeWidth="1.1" />
          <Jack x={86} tone="#12171a" name="COM" lead="black" />
          <Jack x={214} tone="#c2321f" name="V Ω" lead="red" />
          <text x="150" y="392" className={css.small}>max 60 V</text>
          <text x="150" y="405" className={css.small}>low voltage only</text>
        </g>
        <path d="M16 214v96" stroke="#0a1013" strokeWidth="8" strokeLinecap="round" /><path d="M20 216v92" stroke="#ffdf8c" strokeWidth="1.6" strokeLinecap="round" />
      </svg>
      <FreshSlip />
    </section>
  )
}

function Jack({ x, tone, name, lead }: { x: number; tone: string; name: string; lead: string }) {
  return (
    <g transform={`translate(${x} 390)`}>
      <circle r="17" fill={tone} stroke="#0a0e10" strokeWidth="2" />
      <circle r="17" fill="none" stroke="#fff" strokeOpacity="0.28" strokeWidth="1" strokeDasharray="22 90" transform="rotate(190)" />
      <circle r="9.5" fill="#080b0d" />
      <circle r="6.5" fill={tone} stroke="#fff" strokeOpacity="0.35" data-jack={lead} />
      <text x={x < 150 ? -23 : 23} y="4" className={css.small} style={{ textAnchor: x < 150 ? 'end' : 'start', fontSize: 11.5 }}>{name}</text>
    </g>
  )
}

function barLevel(value: number, unit: string): number {
  if (unit === 'V') return Math.min(40, Math.abs(value) * 6)
  return Math.min(40, Math.max(0, Math.log10(Math.max(1, value)) * 6.2))
}
