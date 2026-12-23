import { useEffect, useRef, type ReactNode } from 'react'
import { useGame } from '../case/game'
import { Close, Tape } from './bits'
import css from './Panels.module.css'

/** A slip that slides up from the rail. `kind` picks its look. */
export function Sheet({ title, children, kind }: { title: string; children: ReactNode; kind: string }) {
  const { dispatch } = useGame()
  const box = useRef<HTMLElement>(null)
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null
    if (!box.current?.contains(document.activeElement)) box.current?.focus({ preventScroll: true })
    return () => { if (before?.isConnected) before.focus({ preventScroll: true }) }
  }, [])
  return (
    <section ref={box} className={css.sheet} data-kind={kind} role="dialog" aria-label={title} tabIndex={-1}>
      <Tape at="top" />
      <Close onClick={() => dispatch({ type: 'panel', panel: null })} label="Put this away" />
      <h2>{title}</h2>
      {children}
    </section>
  )
}
