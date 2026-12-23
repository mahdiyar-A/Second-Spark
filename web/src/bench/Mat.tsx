import { useEffect } from 'react'
import css from './Mat.module.css'

/** The lamp leans towards the pointer; everything that shows it reads two CSS variables. */
function useLamp() {
  useEffect(() => {
    const root = document.documentElement
    let frame = 0
    const to = { x: 0, y: 0 }
    const at = { x: 0, y: 0 }
    const step = () => {
      at.x += (to.x - at.x) * 0.08
      at.y += (to.y - at.y) * 0.08
      root.style.setProperty('--lamp-x', at.x.toFixed(3))
      root.style.setProperty('--lamp-y', at.y.toFixed(3))
      frame = Math.abs(to.x - at.x) + Math.abs(to.y - at.y) > 0.01 ? requestAnimationFrame(step) : 0
    }
    const move = (e: PointerEvent) => {
      if (e.pointerType !== 'mouse') return
      // Shadows fall away from the lamp, so they move against it.
      to.x = 0.5 - e.clientX / innerWidth
      to.y = 0.5 - e.clientY / innerHeight
      if (!frame) frame = requestAnimationFrame(step)
    }
    window.addEventListener('pointermove', move)
    return () => {
      window.removeEventListener('pointermove', move)
      cancelAnimationFrame(frame)
    }
  }, [])
}

const coil = Array.from({ length: 17 }, (_, i) => `M${34 + i * 11} ${44 + Math.sin(i / 3) * 7}c-9 -22 12 -26 11 -2 c-1 22 -14 18 -7 2`).join('')

function Stud({ className }: { className: string }) {
  return (
    <svg className={className} viewBox="0 0 48 48" aria-hidden="true">
      <circle cx="25" cy="27" r="19" fill="#14212a" opacity="0.28" />
      <circle cx="24" cy="24" r="18" fill="url(#steel)" stroke="#5b676c" strokeWidth="1" />
      <circle cx="24" cy="24" r="11" fill="none" stroke="#7f8b90" strokeWidth="2" />
      <circle cx="24" cy="24" r="6" fill="#8c979b" stroke="#5b676c" />
      <path d="M13 17a13 13 0 0 1 9 -6" stroke="#fff" strokeWidth="2.4" fill="none" strokeLinecap="round" opacity="0.8" />
    </svg>
  )
}

export function Mat() {
  useLamp()
  return (
    <div className={css.bench} aria-hidden="true">
      <div className={css.mat}>
        <div className={css.lamp} />
        <svg className={css.marks} viewBox="0 0 1440 860" preserveAspectRatio="xMidYMid slice">
          <g fill="none" stroke="#4c626d" strokeWidth="1.6" opacity="0.5" strokeLinecap="round">
            <path d="M402 792c14-6 28 3 44-2M1040 118l38 22M1052 112l30 18M690 806c30 6 44-4 78 2" />
            <circle cx="1068" cy="782" r="19" /><circle cx="1068" cy="782" r="16.5" opacity="0.5" />
          </g>
          <g fill="#5a3f22">
            <ellipse cx="388" cy="140" rx="9" ry="7" opacity="0.22" /><ellipse cx="388" cy="140" rx="4" ry="3" opacity="0.5" />
            <ellipse cx="1090" cy="560" rx="13" ry="8" opacity="0.13" /><ellipse cx="1092" cy="561" rx="5" ry="4" opacity="0.3" />
          </g>
          <g fill="#d9a441" opacity="0.32"><circle cx="1080" cy="664" r="5" /><circle cx="1091" cy="671" r="2.5" /><circle cx="384" cy="640" r="3.5" /></g>
          <g fill="#e8eded" stroke="#7f8b90" strokeWidth="0.8"><circle cx="396" cy="818" r="3.4" /><circle cx="407" cy="811" r="2" /><path d="M1020 92l14 3 1 2-14-3z" /></g>
        </svg>
        <p className={css.print}>static dissipative / 1 MΩ to ground</p>
      </div>
      <Stud className={css.studA} />
      <svg className={css.cord} viewBox="0 0 250 80">
        <path d="M20 40C28 40 28 44 36 44" stroke="#1b2427" strokeWidth="5" fill="none" />
        <path d={coil} stroke="#0f1517" strokeWidth="6" fill="none" transform="translate(2 4)" opacity="0.3" />
        <path d={coil} stroke="#1f3f66" strokeWidth="5.4" fill="none" /><path d={coil} stroke="#4f7fb5" strokeWidth="1.4" fill="none" transform="translate(-1 -1)" />
        <path d="M221 46h30" stroke="#1f3f66" strokeWidth="5.4" />
      </svg>
      <div className={css.scribble}>measure first.<br />guess never.</div>
      <div className={css.corner} />
    </div>
  )
}
