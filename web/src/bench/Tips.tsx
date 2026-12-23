import { useEffect, useLayoutEffect, useRef } from 'react'
import { useGame } from '../case/game'
import { useMedia } from '../ui/motion'
import css from './Tips.module.css'

type Side = 'below' | 'right' | 'left' | 'above'
const TIPS: { anchor: string; side: Side; small: Side; text: string }[] = [
  { anchor: 'job', side: 'below', small: 'above', text: 'Start here. This slip always holds the one next step.' },
  { anchor: 'lineup', side: 'right', small: 'above', text: 'The suspects. The taller a part stands, the more likely it failed.' },
  { anchor: 'job', side: 'below', small: 'above', text: 'There is your reading. Keep it, and see which causes become more likely.' },
  { anchor: 'clues', side: 'above', small: 'above', text: 'Readings you keep hang here. Press one to see which part it points at.' },
]

/** Four flags pinned to the things they talk about, for the first case only. */
export function Tips() {
  const { s, tellTips } = useGame()
  const box = useRef<HTMLDivElement>(null)
  const narrow = useMedia('(max-width: 960px)')
  const at = s.tips
  const clues = s.file?.clues.length ?? 0
  useEffect(() => {
    if (at === null) return
    if (at < 2 && (s.step === 'flying' || s.step === 'read')) tellTips(2)
    if (at === 2 && clues > 0 && s.step === 'ready') tellTips(3)
    if (at === 3 && s.step === 'read') tellTips(null)
  }, [at, s.step, clues, tellTips])
  const show = at !== null && !s.ending && !s.panel && !s.suspect && (at < 2 ? s.step === 'ready' : at === 2 ? s.step === 'read' : s.step === 'ready' && (!narrow || s.tray === 'clues'))
    && !(narrow && at === 1 && s.tray !== 'suspects')
  const tip = at === null ? null : TIPS[at]
  const side = tip && (narrow ? tip.small : tip.side)
  useLayoutEffect(() => {
    if (!show || !tip) return
    const put = () => {
      const a = document.querySelector(`[data-tip-anchor="${tip.anchor}"]`)?.getBoundingClientRect()
      const el = box.current
      if (!a || !el) return
      const [w, h] = [el.offsetWidth, el.offsetHeight]
      const [x, y] = side === 'below' ? [a.x + 26, a.bottom + 12] : side === 'above' ? [a.x + 26, a.y - h - 12] : side === 'right' ? [a.right + 13, a.y + 70] : [a.x - w - 13, a.y + 70]
      el.style.transform = `translate(${Math.max(6, Math.min(innerWidth - w - 6, x))}px, ${Math.max(6, Math.min(innerHeight - h - 6, y))}px)`
    }
    put()
    const after = setTimeout(put, 950) // the bench is still sliding into place when a case opens
    const watch = new ResizeObserver(put)
    document.querySelectorAll('[data-tip-anchor]').forEach((el) => watch.observe(el))
    window.addEventListener('resize', put)
    return () => { clearTimeout(after); watch.disconnect(); window.removeEventListener('resize', put) }
  }, [show, tip, side, s.step, clues])
  if (!show || !tip || at === null) return null
  return (
    <div ref={box} className={css.flag} data-side={side} role="note">
      <p>{tip.text}</p>
      <div><button onClick={() => tellTips(at === 3 ? null : at + 1)}>Got it</button>{at < 3 && <button className={css.skip} onClick={() => tellTips(null)}>Skip tips</button>}<span>{at + 1} of 4</span></div>
    </div>
  )
}
