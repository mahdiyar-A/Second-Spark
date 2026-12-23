import { useGame } from '../case/game'
import { nextMove } from '../case/next'
import { Screw } from '../ui/bits'
import css from './Supply.module.css'

/** The bench supply. Its switch sits under a red guard cover until the warning has been read. */
export function Supply() {
  const { s, cover } = useGame()
  const file = s.file!
  const open = file.safety.confirmed
  const asked = nextMove(s).kind === 'cover'
  const on = open && s.supplyOn && !file.closed_at || s.ending === 'power'
  const say = file.closed_at ? 'Case closed. Supply off.' : !open ? 'Cover closed. Power is off.' : on ? 'On. Do not touch the board.' : 'Off, so ohms are safe to measure.'
  return (
    <section className={css.supply} aria-label={`Bench supply. ${say}`} data-asked={asked || undefined} data-tip-anchor="supply">
      <svg viewBox="0 0 300 176" className={css.body}>
        <rect x="8" y="12" width="288" height="162" rx="9" fill="#0e1a20" opacity="0.28" />
        <rect x="2" y="2" width="290" height="162" rx="8" fill="#a9b7bc" stroke="#55666e" strokeWidth="1.4" />
        <path d="M5 156V10a5 5 0 0 1 5 -5H286" fill="none" stroke="#e3eaec" strokeWidth="2" />
        <Screw x={14} y={15} r={5} out={open} /><Screw x={280} y={15} r={5} out={open} /><Screw x={14} y={151} r={5} out={open} /><Screw x={280} y={151} r={5} out={open} />
        <rect x="28" y="22" width="122" height="54" rx="4" fill="#161d20" />
        <text x="139" y="62" textAnchor="end" className={css.volts} data-on={on || undefined}>{on ? '5.0' : '0.0'}</text>
        <text x="38" y="38" className={css.tiny} fill="#b8c6cb">VOLTS</text>
        <circle cx="42" cy="58" r="5" fill={on ? '#ff5a3c' : '#4d2a25'} stroke="#000" />
        {on && <circle cx="42" cy="58" r="13" fill="url(#glow-red)" />}
        <text x="38" y="105" className={css.plate}>Bench supply</text>
        <text x="38" y="121" className={css.state}>{file.simulated ? (on ? 'Power is on' : 'Power is off') : on ? 'Switch yours on' : 'Keep yours off'}</text>
        <path d="M28 134h122" stroke="#7b8b92" />
        {[40, 52, 64, 76, 88, 100, 112, 124, 136].map((x) => <path key={x} d={`M${x} 140v11`} stroke="#5b6b72" strokeWidth="4" strokeLinecap="round" />)}
        <rect x="172" y="22" width="98" height="120" rx="6" fill="#8c9ca3" stroke="#5b6b72" />
        <g transform="translate(221 84)">
          <circle r="20" fill="url(#steel)" stroke="#5b676c" /><circle r="13" fill="#39444a" />
          <g className={css.lever} data-on={on || undefined}><rect x="-6" y="-34" width="12" height="36" rx="6" fill="url(#tin)" stroke="#6d797e" /><circle cy="-29" r="8" fill="url(#steel)" stroke="#5b676c" /></g>
          <text y="-46" className={css.tiny} fill="#14212a">ON</text><text y="53" className={css.tiny} fill="#14212a">OFF</text>
        </g>
      </svg>
      <button className={css.guard} data-open={open || undefined} disabled={open} onClick={() => void cover()}
        aria-label={open ? 'Guard cover, open' : 'Lift the guard cover and switch the supply on'}>
        <svg viewBox="0 0 98 120" aria-hidden="true">
          <path d="M6 6h86v96c0 8-6 13-14 13H20c-8 0-14-5-14-13z" fill="#c2321f" stroke="#6f190e" strokeWidth="2" />
          <path d="M11 11h76" stroke="#f0836f" strokeWidth="3" strokeLinecap="round" />
          <path d="M0 0L22 0L6 30zM98 92L76 116" fill="none" />
          <rect x="16" y="24" width="66" height="50" rx="4" fill="#a82717" />
          <path d="M49 31L68 64H30z" fill="#ffc247" stroke="#14212a" strokeWidth="2.4" strokeLinejoin="round" /><path d="M50 40l-5 11h8l-5 10" fill="none" stroke="#14212a" strokeWidth="2.6" strokeLinejoin="round" />
          <path d="M24 86h50M24 92h50M24 98h50" stroke="#7e1c10" strokeWidth="3" strokeLinecap="round" />
        </svg>
        {!open && <span>Lift to open</span>}
      </button>
    </section>
  )
}
