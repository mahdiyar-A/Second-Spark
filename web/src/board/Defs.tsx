/** Paint shared by every drawing of a board or part. Rendered once. */
export function Defs() {
  const metal = (id: string, a: string, b: string, c: string) => (
    <linearGradient id={id} x1="0" y1="0" x2="0.35" y2="1">
      <stop offset="0" stopColor={a} />
      <stop offset="0.45" stopColor={b} />
      <stop offset="1" stopColor={c} />
    </linearGradient>
  )
  return (
    <svg data-defs width="0" height="0" aria-hidden="true" style={{ position: 'absolute' }}>
      <defs>
        {metal('hasl', '#f2f5f4', '#cbd2d3', '#9ea8ab')}
        {metal('tin', '#fafcfb', '#c3cbcd', '#879296')}
        {metal('steel', '#e4e9ea', '#b3bdc0', '#7f8b90')}
        {metal('gold', '#f7dc93', '#d3a348', '#94692a')}
        {metal('epoxy', '#3d454a', '#262c30', '#171c1f')}
        {metal('ceramic', '#4a4d52', '#2b2e33', '#1b1d21')}
        {metal('mlcc', '#c69a6b', '#a67748', '#7c5430')}
        {metal('ferrite', '#6d6f74', '#4b4d52', '#333539')}
        {metal('nylon', '#3a4045', '#22272b', '#14181b')}
        {metal('mask-green', '#176a53', '#0e5a45', '#0a4a39')}
        {metal('mask-blue', '#245a9c', '#1b4a86', '#143a6c')}
        {metal('mask-black', '#31373b', '#23282b', '#191d20')}
        <radialGradient id="dome-red" cx="0.36" cy="0.32" r="0.8">
          <stop offset="0" stopColor="#ffb7a6" /><stop offset="0.35" stopColor="#d9553f" /><stop offset="1" stopColor="#8a2418" />
        </radialGradient>
        <radialGradient id="dome-blue" cx="0.36" cy="0.32" r="0.8">
          <stop offset="0" stopColor="#d3ecff" /><stop offset="0.35" stopColor="#5d9cd6" /><stop offset="1" stopColor="#22507f" />
        </radialGradient>
        <radialGradient id="dome-green" cx="0.36" cy="0.32" r="0.8">
          <stop offset="0" stopColor="#d9ffe2" /><stop offset="0.35" stopColor="#4fd07a" /><stop offset="1" stopColor="#0f7a3a" />
        </radialGradient>
        <radialGradient id="glow-green"><stop offset="0" stopColor="#f1fff4" /><stop offset="0.16" stopColor="#7ff0a0" stopOpacity="0.9" /><stop offset="0.5" stopColor="#2fbf62" stopOpacity="0.28" /><stop offset="1" stopColor="#2fbf62" stopOpacity="0" /></radialGradient>
        <radialGradient id="glow-red"><stop offset="0" stopColor="#fff3d6" /><stop offset="0.16" stopColor="#ff8a5c" stopOpacity="0.9" /><stop offset="0.5" stopColor="#ff5a3c" stopOpacity="0.28" /><stop offset="1" stopColor="#ff5a3c" stopOpacity="0" /></radialGradient>
        <radialGradient id="glow-blue"><stop offset="0" stopColor="#f2faff" /><stop offset="0.16" stopColor="#7cc4ff" stopOpacity="0.9" /><stop offset="0.5" stopColor="#3f8fe0" stopOpacity="0.28" /><stop offset="1" stopColor="#3f8fe0" stopOpacity="0" /></radialGradient>
        <radialGradient id="glow-warm"><stop offset="0" stopColor="#fffaf0" /><stop offset="0.16" stopColor="#ffd98a" stopOpacity="0.9" /><stop offset="0.5" stopColor="#ffc247" stopOpacity="0.28" /><stop offset="1" stopColor="#ffc247" stopOpacity="0" /></radialGradient>
      </defs>
    </svg>
  )
}
