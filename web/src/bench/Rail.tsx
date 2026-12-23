import type { ReactNode } from 'react'
import { camera } from '../board/camera'
import { useGame } from '../case/game'
import { HandsFree } from '../voice/HandsFree'
import { useVoice } from '../voice/engine'
import { carry } from '../work/saved'
import css from './Rail.module.css'

const I = ({ children }: { children: ReactNode }) => <svg viewBox="0 0 20 20" aria-hidden="true">{children}</svg>

/** The steel tool rail along the front of the bench. Each tool has its key stamped beside it. */
export function Rail() {
  const { s, dispatch, leave, work } = useGame()
  const voice = useVoice()
  const playing = s.scene === 'case'
  const working = s.scene === 'work'
  // A repair starts on the workbench, so that is where it goes back to, with the readings taken on the way.
  const mine = playing && s.file?.mode === 'repair' ? s.file : null
  const panel = (p: 'search' | 'help' | 'shelf' | 'versions') => () => dispatch({ type: 'panel', panel: p })
  return (
    <nav className={css.rail} aria-label="Tools">
      {(playing || working) && (
        <>
          <button onClick={() => { if (mine) { carry(mine); void work(mine.board) } else leave() }} className={css.back}><I><path d="M12 4l-6 6 6 6" /></I><span>{mine ? 'Back to the workbench' : 'All boards'}</span></button>
          <i className={css.gap} />
          {playing && <button onClick={panel('search')} aria-pressed={s.panel === 'search'}><I><circle cx="8.5" cy="8.5" r="5" /><path d="M12.5 12.5L17 17" /></I><span>Find a part</span><kbd>/</kbd></button>}
          <button onClick={() => dispatch({ type: 'loupe' })} aria-pressed={s.loupe}><I><circle cx="10" cy="10" r="7.5" /><circle cx="10" cy="10" r="4" /></I><span>Loupe</span><kbd>L</kbd></button>
          <span className={css.zoom} role="group" aria-label="Zoom">
            <button onClick={() => camera.zoom(1 / 1.4)} aria-label="Zoom out"><I><path d="M4 10h12" /></I></button>
            <button onClick={() => camera.fit()} aria-label="Fit the whole board" title="Fit the whole board"><I><path d="M3 7V3h4M13 3h4v4M17 13v4h-4M7 17H3v-4" /></I></button>
            <button onClick={() => camera.zoom(1.4)} aria-label="Zoom in"><I><path d="M4 10h12M10 4v12" /></I></button>
          </span>
        </>
      )}
      {!voice.on && <span className={css.name}>Second Spark</span>}
      {playing && <button onClick={panel('versions')} aria-pressed={s.panel === 'versions'} className={css.small}><I><circle cx="5" cy="6" r="2.600" /><circle cx="15" cy="6" r="2.600" /><circle cx="12" cy="15" r="2.600" /><path d="M7.600 6h4.800M6.500 8.200l3.700 4.900" /></I><span>Versions</span></button>}
      {playing && <HandsFree />}
      <button onClick={panel('shelf')} data-playing={playing || undefined} aria-pressed={s.panel === 'shelf'}><I><path d="M3 4h14v12H3zM3 10h14M8.5 7h3M8.5 13h3" /></I><span>Closed cases</span></button>
      <button onClick={() => dispatch({ type: 'sound' })} aria-pressed={s.sound}>
        <I><path d="M3 8v4h3l4 3V5L6 8z" />{s.sound ? <path d="M13 7a4 4 0 0 1 0 6M15 4.5a8 8 0 0 1 0 11" /> : <path d="M13 8l4 4M17 8l-4 4" />}</I><span>{s.sound ? 'Sound on' : 'Sound off'}</span><kbd>S</kbd>
      </button>
      <button onClick={panel('help')} aria-pressed={s.panel === 'help'}><I><path d="M7 7.5a3 3 0 1 1 4.4 2.6C10.300 10.700 10 11.300 10 12.500M10 15.500v.3" /></I><span>Help</span><kbd>?</kbd></button>
    </nav>
  )
}
