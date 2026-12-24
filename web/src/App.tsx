import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import css from './App.module.css'
import { api } from './api/client'
import { Leads } from './bench/Leads'
import { Mat } from './bench/Mat'
import { Rail } from './bench/Rail'
import { Rulers } from './bench/Rulers'
import { Supply } from './bench/Supply'
import { SupplyCable } from './bench/SupplyCable'
import { Tips } from './bench/Tips'
import { BoardStage } from './board/BoardStage'
import { camera } from './board/camera'
import { Defs } from './board/Defs'
import { CaseFile } from './case/CaseFile'
import { Docket } from './case/Docket'
import { useGame } from './case/game'
import { keyOf, percent, type Tray } from './case/reducer'
import { Ticket } from './case/Ticket'
import { Slips } from './clues/Slips'
import { Trace } from './clues/Trace'
import { JobSlip } from './coach/JobSlip'
import { Hall } from './hall/Hall'
import { Meter } from './meter/Meter'
import { Dossier } from './suspects/Dossier'
import { Lineup } from './suspects/Lineup'
import { FixSheet } from './repair/FixSheet'
import { Close } from './ui/bits'
import { Panels } from './ui/Panels'
import { sound } from './ui/sound'
import { isOwn, onBench } from './api/packs'
import { useVersions } from './versions/versions'
import { Beads } from './versions/Beads'
import { Workbench } from './work/Workbench'

export function App() {
  const { s, boot, dispatch } = useGame()
  useKeys()
  useIdleTap()
  useTab()
  useVersions()
  return (
    <div className={css.app} data-scene={s.scene}>
      <Defs />
      <Mat />
      {s.scene === 'intake' && s.link === 'loading' && <p className={css.wait}>Bringing the boards in</p>}
      {s.scene === 'intake' && s.boards.length > 0 && s.link === 'ok' && <Hall />}
      {s.scene === 'case' && s.board && s.file && <Bench />}
      {s.scene === 'work' && s.board && <Workbench key={s.board.id} board={s.board} />}
      {s.link !== 'down' && <Panels />}
      <Rail />
      {s.notice && <Notice key={s.notice.id} />}
      {s.link === 'down' && (
        <div className={css.down} role="alertdialog" aria-label="No connection">
          <svg viewBox="0 0 220 90" aria-hidden="true">
            <path d="M0 52C30 52 30 30 58 30h18" fill="none" stroke="#1c2226" strokeWidth="9" /><rect x="74" y="16" width="26" height="28" rx="3" fill="#1c2226" /><path d="M100 23h12M100 37h12" stroke="#c3cbcd" strokeWidth="5" />
            <path d="M220 40h-46" stroke="#1c2226" strokeWidth="9" /><rect x="146" y="22" width="30" height="34" rx="3" fill="#1c2226" /><path d="M146 31h-7M146 47h-7" stroke="#0a0d0f" strokeWidth="6" />
          </svg>
          <h2>The bench server is not answering.</h2>
          <p>{s.file ? 'Your work is safe. Nothing you kept has been lost.' : 'The boards cannot be loaded until it is back.'} Check your connection, then try again.</p>
          <button autoFocus onClick={() => { dispatch({ type: 'reconnect' }); void boot() }}>Try again</button>
        </div>
      )}
      <p className="sr" role="status" aria-live="polite">{s.live}</p>
    </div>
  )
}

function Bench() {
  const { s, dispatch } = useGame()
  const well = useRef<HTMLDivElement>(null)
  const board = s.board!
  const file = s.file!
  useLayoutEffect(() => {
    const el = well.current!
    const measure = () => {
      const r = el.getBoundingClientRect()
      camera.setArea({ x: r.x, y: r.y, w: r.width, h: r.height })
      const root = document.documentElement.style
      for (const [k, v] of [['x', r.x], ['y', r.y], ['w', r.width], ['h', r.height]] as const) root.setProperty(`--area-${k}`, `${v}px`)
    }
    measure()
    const watch = new ResizeObserver(measure)
    watch.observe(el)
    window.addEventListener('resize', measure)
    return () => { watch.disconnect(); window.removeEventListener('resize', measure) }
  }, [])
  const covered = s.ending === 'docket' || s.ending === 'fix' || s.ending === 'file' || s.ending === 'quiet'
  const power = s.ending === 'power'
  return (
    <>
      <div className={css.bench} inert={covered} data-tray={s.tray} data-power={power || undefined}>
        <Rulers />
        <SupplyCable board={board} live={power || (s.supplyOn && file.safety.confirmed)} />
        <BoardStage board={board} />
        <div className={css.grid}>
          <div className={css.left}><Ticket /><Lineup /></div>
          <div className={css.job}><JobSlip /></div>
          <div className={css.well} ref={well}><Beads /></div>
          <div className={css.slips}><Slips /></div>
          <div className={css.right}><Meter /><Supply /></div>
          <Tabs />
        </div>
        {power && <div className={css.dark} aria-hidden="true" />}
        <Leads board={board} />
        <Trace board={board} />
        {s.suspect && <Dossier />}
        <Tips />
      </div>
      {s.ending === 'docket' && <Docket />}
      {s.ending === 'fix' && file.fix && <FixSheet />}
      {power && <button className={css.skip} onClick={() => dispatch({ type: 'ending', ending: 'file' })}>Skip to the case file</button>}
      {s.ending === 'quiet' && <Quiet />}
      {s.ending === 'file' && <CaseFile />}
    </>
  )
}

/** When a case ends without the spark, the lamp just goes down for a moment before the file opens. */
function Quiet() {
  const { dispatch } = useGame()
  useEffect(() => {
    const id = setTimeout(() => dispatch({ type: 'ending', ending: 'file' }), 650)
    return () => clearTimeout(id)
  }, [dispatch])
  return <div className={css.hush} />
}

function Tabs() {
  const { s, dispatch } = useGame()
  const tabs: [Tray, string][] = [['meter', 'Meter'], ['suspects', 'Suspects'], ['clues', `Clues ${s.file!.clues.length || ''}`]]
  return (
    <div className={css.tabs} role="group" aria-label="Tray">
      {tabs.map(([id, name]) => <button key={id} aria-pressed={s.tray === id} onClick={() => dispatch({ type: 'tray', tray: id })}>{name}</button>)}
    </div>
  )
}

function Notice() {
  const { s, dispatch } = useGame()
  useEffect(() => {
    const id = setTimeout(() => dispatch({ type: 'quiet' }), 9000)
    return () => clearTimeout(id)
  }, [dispatch])
  return (
    <div className={css.notice} role={s.notice!.bad ? 'alert' : 'status'} data-bad={s.notice!.bad || undefined}>
      {s.notice!.text}<Close onClick={() => dispatch({ type: 'quiet' })} label="Dismiss" />
    </div>
  )
}

function useKeys() {
  const game = useGame()
  const now = useRef(game)
  useLayoutEffect(() => { now.current = game })
  useEffect(() => {
    const press = (e: KeyboardEvent) => {
      const { s, dispatch, primary, undo, leave, decide, swap } = now.current
      const at = e.target as HTMLElement
      if (e.metaKey || e.ctrlKey || e.altKey) return
      if (e.key === 'Escape') {
        if (s.panel) return dispatch({ type: 'panel', panel: null })
        if (s.suspect) return dispatch({ type: 'suspect', key: null })
        if (s.ending === 'docket' || s.ending === 'file' || s.ending === 'fix') return dispatch({ type: 'ending', ending: null })
        if (s.loupe) return dispatch({ type: 'loupe', on: false })
        if (s.clue) return dispatch({ type: 'clue', id: null })
        return
      }
      if (at.closest('input, textarea, select')) return
      if (e.key === 'Enter') {
        // A button that was last used with the mouse keeps focus silently; Enter should still mean "next step" then.
        if ((at.closest('button, a, summary, [role=slider]') && at.matches(':focus-visible')) || s.panel || s.scene !== 'case') return
        e.preventDefault()
        if (s.ending === 'power') return dispatch({ type: 'ending', ending: 'file' })
        if (s.ending === 'file') return leave()
        if (s.ending === 'docket') return void (s.file!.verdict.state === 'solved' ? swap(s.file!.verdict.part!) : decide(false))
        if (s.ending === 'fix') return // the sheet has its own buttons
        if (s.suspect) dispatch({ type: 'suspect', key: null })
        return primary()
      }
      const act: Record<string, () => void> = {
        '?': () => dispatch({ type: 'panel', panel: 'help' }),
        s: () => dispatch({ type: 'sound' }),
      }
      if (s.scene === 'case' && !s.ending) {
        Object.assign(act, {
          '/': () => dispatch({ type: 'panel', panel: 'search' }),
          l: () => dispatch({ type: 'loupe' }), u: () => void undo(),
          '+': () => camera.zoom(1.4), '=': () => camera.zoom(1.4), '-': () => camera.zoom(1 / 1.4), 0: () => camera.fit(),
        })
        const q = /^[1-9]$/.test(e.key) ? s.file?.suspects[Number(e.key) - 1] : undefined
        if (q) act[e.key] = () => dispatch({ type: 'suspect', key: s.suspect === keyOf(q.part) ? null : keyOf(q.part) })
      }
      const run = act[e.key.length === 1 ? e.key.toLowerCase() : e.key]
      if (run) { e.preventDefault(); run() }
    }
    window.addEventListener('keydown', press)
    return () => window.removeEventListener('keydown', press)
  }, [])
}

/** After half a minute of nothing, the next step taps on the bench once. */
function useIdleTap() {
  const { s } = useGame()
  const playing = s.scene === 'case' && !s.ending
  useEffect(() => {
    if (!playing) return
    let id = 0
    const wait = () => {
      clearTimeout(id)
      id = window.setTimeout(() => {
        sound.tap()
        document.querySelector('[data-tip-anchor="job"]')?.animate(
          [{ transform: 'none' }, { transform: 'translateY(-5px) rotate(-0.4deg)' }, { transform: 'none' }, { transform: 'translateY(-4px) rotate(0.3deg)' }, { transform: 'none' }], { duration: 520 })
        wait()
      }, 30_000)
    }
    wait()
    const events = ['pointermove', 'pointerdown', 'keydown'] as const
    events.forEach((n) => window.addEventListener(n, wait))
    return () => { clearTimeout(id); events.forEach((n) => window.removeEventListener(n, wait)) }
  }, [playing])
}

/** The tab shows the leading suspect; its LED lights once a case is solved. The address keeps the case, so a reload resumes it. */
function useTab() {
  const { s, dispatch, play, work } = useGame()
  const [asked, setAsked] = useState(false)
  const top = s.file?.suspects[0]
  const lit = !!s.file?.outcome?.correct && s.ending !== 'power'
  useEffect(() => {
    document.title = s.scene === 'work' && s.board ? `${s.board.name}, Second Spark` : !s.file ? 'Second Spark: find out why your board stopped working' : s.file.closed_at ? `${s.file.number} closed, Second Spark` : `${top?.part ?? 'Other'} ${percent(top?.p ?? 0)}, Second Spark`
    document.querySelector<HTMLLinkElement>('link[rel=icon]')!.href = lit ? '/led-on.svg' : '/led-off.svg'
  }, [s.file, s.scene, s.board, top, lit])
  const { file, views } = s
  const bench = s.scene === 'work' ? s.board?.id : undefined
  useEffect(() => {
    if (file) history.replaceState(null, '', `#case=${file.id}${isOwn(file.board) ? `&board=${file.board}` : ''}`)
    else if (bench) history.replaceState(null, '', `#board=${bench}`)
    else if (asked) history.replaceState(null, '', location.pathname)
  }, [file, bench, asked])
  // A link pasted into a tab that is already open only changes the part after #, so the page starts again from it.
  useEffect(() => {
    const again = () => { if (/^#(case|play|board)=/.test(location.hash)) location.reload() }
    window.addEventListener('hashchange', again)
    return () => window.removeEventListener('hashchange', again)
  }, [])
  useEffect(() => {
    if (asked || s.link !== 'ok' || !Object.keys(views).length) return
    const [, kind, id, own] = /^#(case|play|board)=([\w-]+)(?:&board=(own-\w+)|&ask=.*)?$/.exec(location.hash) ?? []
    setAsked(true)
    if (!id) return
    if (kind === 'play') return void play(id)
    if (kind === 'board') {
      if (!isOwn(id) || views[id]) return void work(id)
      return dispatch({ type: 'notice', text: 'That board was read from somebody’s own file and is kept only in the browser it was opened in. Bring the KiCad file here to open it.' })
    }
    onBench(own ?? null)
    api.get(id).then(async (found) => {
      const board = views[found.board] ?? (await api.board(found.board))
      dispatch({ type: 'opening', board })
      dispatch({ type: 'opened', file: found, tips: false, from: null })
    }, () => dispatch({ type: 'notice', text: 'That case is no longer on the bench. Open a new one.' }))
  }, [asked, s.link, views, dispatch, play, work])
}
