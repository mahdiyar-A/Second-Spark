/** Where the suggested spots sit on the drawing. */
const PLACES: [number, number][] = [[54, 33], [87, 66], [87, 104], [38, 152], [58, 152]]

/** A made-up gadget board: a plug, two big capacitors, a chip and a connector. It stands for whatever the person has. */
export function Gadget({ lit, shown, states = {}, title }: { lit: number | null; shown: number[]; states?: Record<number, 'same' | 'odd'>; title: string }) {
  return (
    <svg viewBox="0 0 220 176" role="img" aria-label={title}>
      <rect x="7" y="9" width="206" height="162" rx="8" fill="#5d5636" /><rect x="6" y="6" width="206" height="162" rx="8" fill="url(#mask-green)" />
      {[[14, 14], [204, 14], [14, 160], [204, 160]].map(([x, y]) => <circle key={`${x} ${y}`} cx={x} cy={y} r="4.5" fill="#7b929d" stroke="#cbd2d3" strokeWidth="1.6" />)}
      <g fill="none" stroke="#2a8a6c" strokeWidth="3" strokeLinejoin="round"><path d="M54 33v18l15 15h18M87 66h22l12 12M87 104h20l12-12M38 146v-22l18-18M58 146v-14l58-20M98 146l30-28M158 84h22v30M156 96h14v40" /></g>
      <rect x="34" y="1" width="42" height="29" rx="3" fill="url(#steel)" stroke="#5b676c" /><path d="M42 9h26M42 22h26" stroke="#7f8b90" strokeWidth="2" />
      {[44, 54, 64].map((x) => <rect key={x} x={x - 2.5} y="28" width="5" height="9" fill="url(#hasl)" />)}
      {[66, 104].map((y) => (
        <g key={y}><circle cx="101" cy={y + 2} r="15.5" fill="#04100d" opacity="0.35" /><circle cx="100" cy={y} r="15" fill="url(#epoxy)" stroke="#10171a" /><circle cx="100" cy={y} r="12" fill="url(#steel)" /><path d={`M106 ${y - 10}a12 12 0 0 1 0 20z`} fill="#262c30" /></g>
      ))}
      <rect x="121" y="72" width="38" height="38" rx="2" fill="url(#epoxy)" /><circle cx="127" cy="78" r="2" fill="#7f8b90" />
      {[0, 1, 2, 3, 4].map((i) => <path key={i} d={`M121 ${77 + i * 7}h-5M159 ${77 + i * 7}h5M${126 + i * 7} 72v-5M${126 + i * 7} 110v5`} stroke="#cbd2d3" strokeWidth="3" />)}
      <rect x="28" y="142" width="100" height="20" rx="1.5" fill="url(#nylon)" stroke="#edf0ea" strokeWidth="0.8" />
      {[38, 58, 78, 98, 118].map((x) => <rect key={x} x={x - 4} y="148" width="8" height="8" fill="url(#gold)" />)}
      <rect x="166" y="134" width="30" height="15" rx="2" fill="url(#mlcc)" /><path d="M169 134h-3v15h3M193 134h3v15h-3" fill="#cbd2d3" /><rect x="176" y="40" width="22" height="12" rx="1" fill="url(#ceramic)" /><rect x="176" y="40" width="4" height="12" fill="#cbd2d3" /><rect x="194" y="40" width="4" height="12" fill="#cbd2d3" />
      {shown.map((i) => {
        const [x, y] = PLACES[i] ?? [0, 0]
        const odd = states[i] === 'odd'
        return (
          <g key={i} transform={`translate(${x} ${y})`}>
            {lit === i && <><circle r="15" fill="none" stroke="#ffcb5c" strokeWidth="3" /><path d="M9 -9L34 -34" stroke="#14212a" strokeWidth="9" strokeLinecap="round" /><path d="M9 -9L34 -34" stroke="#c2321f" strokeWidth="6" strokeLinecap="round" /><path d="M3 -3L10 -10" stroke="#e4e9ea" strokeWidth="2.5" /></>}
            <circle r="9.5" fill={odd ? '#c2321f' : states[i] === 'same' ? '#cfe3d2' : '#fffdf4'} stroke="#14212a" strokeWidth="1.6" />
            <text y="4.6" textAnchor="middle" fontSize="13" fontWeight="700" fontFamily="var(--text)" fill={odd ? '#fff' : '#14212a'}>{i + 1}</text>
          </g>
        )
      })}
    </svg>
  )
}
