/** Small drawings of the tools a work card asks for, matched by name. */
export function Tool({ name }: { name: string }) {
  return <svg viewBox="0 0 44 44" aria-hidden="true">{art(name.toLowerCase())}</svg>
}

const Ink = '#14212a'

function art(name: string) {
  if (/hot air/.test(name))
    return (
      <>
        <path d="M5 13h22v13H5z" fill="#2f5f93" stroke={Ink} /><path d="M27 15h11v9H27z" fill="url(#steel)" stroke={Ink} /><path d="M10 26h9l-2 14h-8z" fill="#24384a" stroke={Ink} />
        <path d="M8 17h10M8 20h10" stroke="#9cc3ea" strokeWidth="1.500" /><path d="M40 16c3 1.500-1 3 2 4.500" stroke="#c2321f" strokeWidth="1.800" fill="none" />
      </>
    )
  if (/iron/.test(name))
    return (
      <>
        <path d="M4 40L13 31" stroke={Ink} strokeWidth="2.600" /><path d="M11 29l13-13 5 5-13 13z" fill="#e2a21c" stroke={Ink} /><path d="M24 16l3-3 5 5-3 3z" fill="#24384a" />
        <path d="M28.500 15.500L38 6l1 -1-.5 1.500L30.500 17z" fill="url(#steel)" stroke={Ink} strokeWidth="1" />
      </>
    )
  if (/flux/.test(name))
    return <><path d="M9 17h26v20q0 3-3 3H12q-3 0-3-3z" fill="#c9762f" stroke={Ink} /><path d="M7 8h30v9H7z" fill="url(#steel)" stroke={Ink} /><path d="M12 8v9M17 8v9M22 8v9M27 8v9M32 8v9" stroke="#7f8b90" /><path d="M13 23h18v10H13z" fill="#f4f6f2" /><path d="M16 27h12M16 30h8" stroke={Ink} strokeWidth="1.300" /></>
  if (/tweezer/.test(name))
    return <path d="M39 4C28 12 16 23 5 40M39 4C33 16 22 28 9 41" fill="none" stroke="url(#steel)" strokeWidth="4" strokeLinecap="round" style={{ filter: 'drop-shadow(0 0 0.7px #14212a)' }} />
  if (/magnif|loupe/.test(name))
    return <><path d="M27 27l12 12" stroke={Ink} strokeWidth="6" strokeLinecap="round" /><circle cx="18" cy="18" r="13" fill="#d5e6ea" stroke={Ink} strokeWidth="2.600" /><path d="M10 17a8 8 0 0 1 7-7" stroke="#fff" strokeWidth="3" fill="none" strokeLinecap="round" /></>
  if (/tape/.test(name))
    return <><path d="M22 36h18v-6" fill="#d48a17" /><circle cx="20" cy="21" r="16" fill="#d48a17" stroke={Ink} /><circle cx="20" cy="21" r="8.500" fill="#f4f6f2" stroke={Ink} /><path d="M20 37h20v-6H32" fill="#d48a17" stroke={Ink} /></>
  if (/meter/.test(name))
    return <><path d="M10 3h24v38H10z" fill="#e3a51d" stroke={Ink} /><path d="M14 7h16v9H14z" fill="#b6c5a2" stroke={Ink} /><path d="M17 13.500h2M21 10v4h3v-4h-3M26 10v4" stroke={Ink} strokeWidth="1.200" fill="none" /><circle cx="22" cy="26" r="6.500" fill="#24384a" stroke={Ink} /><path d="M22 26l3-4" stroke="#fff" strokeWidth="1.800" /><circle cx="17" cy="37" r="1.800" fill={Ink} /><circle cx="27" cy="37" r="1.800" fill="#c2321f" /></>
  if (/supply/.test(name))
    return <><path d="M4 10h36v26H4z" fill="#dfe6e7" stroke={Ink} /><path d="M8 14h17v9H8z" fill="#1c2428" /><path d="M11 21v-4M15 21v-4h3v4zM22 21v-4" stroke="#8ff0b8" strokeWidth="1.300" fill="none" /><circle cx="33" cy="18" r="4" fill="#24384a" /><path d="M33 18v-3" stroke="#fff" strokeWidth="1.400" /><circle cx="13" cy="30" r="2.600" fill={Ink} /><circle cx="22" cy="30" r="2.600" fill="#c2321f" /></>
  if (/sucker|braid|wick/.test(name))
    return <><path d="M6 34L30 10l5 5L11 39z" fill="#2f5f93" stroke={Ink} /><path d="M32 12l5-6 2 2-5 6z" fill="#f4f6f2" stroke={Ink} /><path d="M14 28l4 4M20 22l4 4" stroke="#9cc3ea" strokeWidth="2" /></>
  return <><path d="M8 12h28v26H8z" fill="#c2321f" stroke={Ink} /><path d="M16 12V7h12v5M8 22h28" stroke={Ink} strokeWidth="2.400" fill="none" /><path d="M19 19h6v6h-6z" fill="url(#steel)" stroke={Ink} /></>
}
