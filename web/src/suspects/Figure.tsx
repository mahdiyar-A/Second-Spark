import type { PartKind } from '../api/types'
import { marking } from '../board/geometry'
import { ledTint } from '../board/PartArt'
import { useGame } from '../case/game'

/**
 * Each suspect stands facing you on its own metal legs, 44 by 44 with the legs starting at the bottom edge.
 * `ghost` is the outline left behind once a suspect is cleared.
 */
export function Figure({ kind, value, name, ghost }: { kind: PartKind; value: string; name: string; ghost?: boolean }) {
  const { s } = useGame()
  const own = s.board?.parts.find((p) => p.ref === name)
  return (
    <svg viewBox="0 0 44 44" aria-hidden="true" data-ghost={ghost || undefined}>
      <Body kind={kind} value={value} name={name} tint={ledTint(own ?? { value, job: '' })} />
    </svg>
  )
}

/** Where the legs come out, so the long legs line up with each body. */
export const LEGS: Record<PartKind | 'unknown', number[]> = {
  chip: [6, 14, 22, 30, 38], regulator: [11, 22, 33], resistor: [9, 35], capacitor: [12, 32], led: [16, 28],
  connector: [10, 34], switch: [9, 35], crystal: [15, 29], ferrite: [9, 35], diode: [9, 35], fuse: [9, 35], other: [12, 32], unknown: [],
}

const Ink = '#14212a'

function Body({ kind, value, name, tint }: { kind: PartKind; value: string; name: string; tint: string }) {
  switch (name === '?' ? 'unknown' : kind) {
    case 'unknown':
      return (
        <g>
          <path d="M22 5C32 5 34 13 34 19c0 6 5 14 6 25l-5 -3 -4 3 -5 -3 -4 3 -4 -3 -5 3 -4 -3 -5 3C5 33 10 25 10 19 10 13 12 5 22 5z" fill="#8d6b8e" stroke="#4b3350" strokeWidth="1.6" strokeLinejoin="round" />
          <path d="M14 15c0 8-2 15-3 23M30 15c0 8 2 14 3 22M22 34v9" stroke="#6b4d6e" strokeWidth="1.8" fill="none" strokeLinecap="round" />
          <path d="M17.5 18c0-6 9-6 9 0 0 4-4.6 3.6-4.6 8" stroke="#fff" strokeWidth="3.2" fill="none" strokeLinecap="round" /><circle cx="22" cy="31" r="2" fill="#fff" />
        </g>
      )
    case 'chip':
      return (
        <g>
          <rect x="2" y="8" width="40" height="36" rx="2.5" fill="url(#epoxy)" stroke={Ink} />
          <path d="M4 40V10H40" stroke="#6a767c" fill="none" /><path d="M17 8a5 5 0 0 0 10 0" fill="#0f1416" stroke="#58636a" />
          <text x="22" y="27" fontSize="7.4" textAnchor="middle" fill="#c9d2d4" className="laser">{value.slice(0, 7)}</text>
          <text x="22" y="36" fontSize="6" textAnchor="middle" fill="#8f9ca0" className="laser">{value.slice(7, 14)}</text>
        </g>
      )
    case 'regulator':
      return (
        <g>
          <rect x="7" y="2" width="30" height="16" rx="1.5" fill="url(#tin)" stroke="#5b676c" /><circle cx="22" cy="9" r="3.6" fill="#c3cdce" stroke="#5b676c" />
          <rect x="4" y="16" width="36" height="28" rx="2" fill="url(#epoxy)" stroke={Ink} /><path d="M6 41V18H38" stroke="#6a767c" fill="none" />
          <text x="22" y="29" fontSize="7" textAnchor="middle" fill="#c9d2d4" className="laser">{value.split(/[-_]/)[0].slice(0, 7)}</text>
          <text x="22" y="38" fontSize="7" textAnchor="middle" fill="#8f9ca0" className="laser">{value.split(/[-_]/)[1] ?? ''}</text>
        </g>
      )
    case 'resistor':
      return (
        <g>
          <rect x="2" y="16" width="40" height="28" rx="1.5" fill="url(#tin)" stroke="#5b676c" />
          <rect x="9" y="15" width="26" height="30" fill="url(#ceramic)" stroke={Ink} /><path d="M9 17h26" stroke="#83898f" strokeWidth="1.6" />
          <text x="22" y="34" fontSize="11" textAnchor="middle" fill="#f0f2ee" className="laser">{marking('resistor', value)}</text>
        </g>
      )
    case 'diode':
      return (
        <g>
          <rect x="1" y="26" width="42" height="12" rx="1.5" fill="url(#tin)" stroke="#5b676c" />
          <rect x="6" y="14" width="32" height="30" rx="2" fill="url(#epoxy)" stroke={Ink} /><path d="M12 14v30" stroke="#dfe5e4" strokeWidth="4" />
          <path d="M31 21v14L20 28zM20 21v14M31 28h4M16.5 28h3.5" fill="none" stroke="#c9d2d4" strokeWidth="1.7" strokeLinejoin="round" />
        </g>
      )
    case 'fuse':
      return (
        <g>
          <rect x="2" y="16" width="40" height="28" rx="1.5" fill="url(#tin)" stroke="#5b676c" />
          <rect x="9" y="15" width="26" height="30" fill="#2f6b4a" stroke={Ink} /><path d="M9 17h26" stroke="#7fb394" strokeWidth="1.6" />
          <path d="M12 31c3.5-8 7-8 10 0s6.5 8 10 0" fill="none" stroke="#e8f2ea" strokeWidth="2" strokeLinecap="round" />
        </g>
      )
    case 'capacitor':
      return (
        <g>
          <rect x="4" y="10" width="36" height="34" rx="2" fill="url(#tin)" stroke="#5b676c" />
          <rect x="11" y="9" width="22" height="36" fill="url(#mlcc)" stroke="#54361b" /><path d="M14 13v28" stroke="#e2bd92" strokeWidth="2.4" strokeLinecap="round" opacity="0.7" />
          <text x="23" y="30" fontSize="6.4" textAnchor="middle" fill="#2b1a0b" className="laser">{value}</text>
        </g>
      )
    case 'led': {
      return (
        <g>
          <path d="M9 37V20a13 13 0 0 1 26 0v17z" fill={`url(#dome-${tint})`} stroke={Ink} />
          <path d="M16 37v-9l5 -4v13M28 37V24l-4 -2" stroke="#fff" opacity="0.5" fill="none" strokeWidth="1.6" />
          <rect x="6" y="36" width="32" height="7" rx="1.5" fill={`url(#dome-${tint})`} stroke={Ink} /><path d="M14 17a9 9 0 0 1 6 -6" stroke="#fff" strokeWidth="2.6" fill="none" strokeLinecap="round" opacity="0.85" />
        </g>
      )
    }
    case 'connector':
      return /usb/i.test(value + name) ? (
        <g>
          <rect x="2" y="16" width="40" height="22" rx="10" fill="url(#steel)" stroke="#5b676c" strokeWidth="1.2" /><rect x="6" y="20" width="32" height="14" rx="7" fill="#11181b" />
          <rect x="11" y="25" width="22" height="4" rx="1" fill="#39444a" /><path d="M13 27h18" stroke="#d3a348" strokeWidth="1.8" strokeDasharray="1.6 1.4" />
          <path d="M8 38h6v6H8zM30 38h6v6h-6z" fill="url(#tin)" stroke="#5b676c" strokeWidth="0.8" />
        </g>
      ) : (
        <g>
          {[8, 18, 28].map((x) => <rect key={x} x={x + 2.4} y="4" width="3.4" height="22" fill="url(#gold)" stroke="#7a5520" strokeWidth="0.7" />)}
          <path d="M5 24h34l2 3v14l-2 3H5l-2 -3V27z" fill="url(#nylon)" stroke={Ink} /><path d="M15 24v20M28 24v20" stroke="#59646a" /><path d="M6 26h32" stroke="#59646a" />
        </g>
      )
    case 'switch':
      return (
        <g>
          <rect x="15" y="8" width="14" height="13" rx="2" fill="url(#nylon)" stroke={Ink} /><path d="M18 11h8" stroke="#8a969c" strokeWidth="1.6" strokeLinecap="round" />
          <rect x="3" y="20" width="38" height="24" rx="2" fill="url(#steel)" stroke="#5b676c" /><circle cx="9" cy="26" r="2" fill="#4d585d" /><circle cx="35" cy="26" r="2" fill="#4d585d" /><path d="M7 38h30" stroke="#8c979b" strokeWidth="1.5" />
        </g>
      )
    case 'crystal':
      return (
        <g>
          <path d="M7 40V18a10 10 0 0 1 10 -10h10a10 10 0 0 1 10 10v22z" fill="url(#steel)" stroke="#5b676c" /><path d="M5 40h34v4H5z" fill="#8c979b" stroke="#5b676c" />
          <path d="M12 34V20a7 7 0 0 1 5 -7" stroke="#fff" strokeWidth="2" fill="none" strokeLinecap="round" /><text x="22" y="28" fontSize="7" textAnchor="middle" fill="#39444a" className="laser">{/mhz/i.test(value) ? value : 'XTAL'}</text>
        </g>
      )
    case 'ferrite':
      return (
        <g>
          <rect x="2" y="17" width="40" height="27" rx="1.5" fill="url(#tin)" stroke="#5b676c" /><rect x="9" y="16" width="26" height="29" fill="url(#ferrite)" stroke={Ink} />
          <path d="M13 24c3 -4 6 4 9 0s6 4 9 0M13 34c3 -4 6 4 9 0s6 4 9 0" stroke="#a9adb3" fill="none" strokeWidth="1.8" />
        </g>
      )
    default:
      return <g><rect x="5" y="10" width="34" height="34" rx="2" fill="url(#epoxy)" stroke={Ink} /><text x="22" y="30" fontSize="7" textAnchor="middle" fill="#c9d2d4" className="laser">{value.slice(0, 7)}</text></g>
  }
}
