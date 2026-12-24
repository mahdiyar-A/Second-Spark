import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type RefObject } from 'react'
import { flushSync } from 'react-dom'
import { api, ApiError } from '../api/client'
import type { BoardView, Cite } from '../api/types'
import { Leads } from '../bench/Leads'
import { SupplyCable } from '../bench/SupplyCable'
import { BoardStage } from '../board/BoardStage'
import { camera, type Rect } from '../board/camera'
import { centre, findPad } from '../board/geometry'
import { setHover } from '../board/hover'
import { hold } from '../board/lit'
import { useGame } from '../case/game'
import { sound } from '../ui/sound'
import { LiveLines, Signs, VoltFlags } from '../workshop/TinkerArt'
import { TinkerHide } from '../workshop/TinkerHide'
import { flagged, placeFlags } from '../workshop/tinkerLogic'
import type { TestPoint } from '../api/types'
import { PadLights } from '../repair/Guide'
import { Follow, Notebook, Pad, Tips } from './Ask'
import { Cards } from './Cards'
import { Corrections } from './Correct'
import { face, hasBack, ideas, litFor, litOf, mirror, nextSpot, redOf, sideOf, startOrder, unsafe, type Focus, type Side } from './logic'
import { Flags, Readout, Rings, Searching, Stickers } from './Marks'
import { Measure } from './Measure'
import { MendPanel } from './MendPanel'
import { Report } from './Report'
import { Beads, StepsSheet } from './Steps'
import { Tag } from './Tag'
import { useWhatIf } from './useWhatIf'
import { takeQuestion } from './linked'
import { useWork } from './useWork'
import { Break, Changed } from './WhatIf'
import css from './Workbench.module.css'

type Page = 'ask' | 'cards' | 'changed'

/** Your own board on the mat: look at anything, measure, see what is off, try what a fault would do, and ask. */
export function Workbench({ board }: { board: BoardView }) {
  const { s, dispatch, open } = useGame()
  const bench = useWork(board)
  const { spots, work, checked, tips, setTips, learn, measure } = bench
  const [mode, setMode] = useState<'measure' | 'whatif'>('measure')
  const [page, setPage] = useState<Page>('ask')
  const [tray, setTray] = useState<'left' | 'right'>('left') // which half shows on a small screen
  const [side, setSide] = useState<Side>('front')
  const [focus, setFocus] = useState<Focus | null>(null)
  const [dock, setDock] = useState<'left' | 'right'>('right')
  const [picked, setPicked] = useState<string | null>(null)
  const [held, setHeld] = useState<string | null>(null) // half typed, so the next spot must not change under it
  const [close, setClose] = useState(false)
  const [over, setOver] = useState<'report' | 'steps' | 'hide' | null>(null)
  const [mending, setMending] = useState<string | null>(null) // the part whose work card hangs over the notebook
  const [mendAt, setMendAt] = useState<TestPoint[]>([])
  const [asking, setAsking] = useState<string | null>(null)
  const [problem, setProblem] = useState('')
  const [outside, setOutside] = useState(true)
  const [busy, setBusy] = useState(false)
  const well = useRef<HTMLDivElement>(null)
  const area = useArea(well)
  const reading = useRef<HTMLInputElement>(null)
  const finding = useRef<HTMLInputElement>(null)
  const question = useRef<HTMLTextAreaElement>(null)
  const twin = useWhatIf(board, mode === 'whatif')
  const { broken, base, setPart } = twin

  const faces = useMemo(() => ({ front: face(board, 'front'), back: face(board, 'back') }), [board])
  const { view, bare } = faces[side]
  const order = useMemo(() => startOrder(spots, board), [spots, board])
  const spot = useMemo(() => spots.find((q) => q.id === (picked ?? held)) ?? nextSpot(order, board, work.readings, checked), [spots, picked, held, order, board, work.readings, checked])
  const red = spot && redOf(spot)
  const under = !!red && !findPad(view, { part: red.part, pad: red.pad })
  const typing = mode === 'measure' && !focus && !mending

  // The probes lie where the next reading is taken.
  useEffect(() => {
    if (!spot || !typing) return
    dispatch({ type: 'guide', test: { ...spot, cost: 0, gain: 0, input: 'number', choices: [], predictions: [], healthy: spot.healthy } })
  }, [spot, typing, dispatch])

  const choose = useCallback((at: Focus | null, fly = false) => {
    setFocus(at)
    setHover({ part: null, net: null })
    hold(litFor(board, at))
    setClose(false)
    if (!at) return
    let to: Side = side
    if (at.kind === 'part' && !faces[side].view.parts.some((p) => p.ref === at.id && !faces[side].bare.has(p.ref))) to = sideOf(board, at.id)
    if (at.kind === 'net' && !faces[side].view.parts.some((p) => p.pads.some((q) => q.net === at.id))) to = side === 'front' ? 'back' : 'front'
    if (to !== side) setSide(to)
    const seen = faces[to].view
    const spotsOn = at.kind === 'part' ? seen.parts.filter((p) => p.ref === at.id).map(centre) : seen.parts.flatMap((p) => p.pads.filter((q) => q.net === at.id).map((q) => [q.x, q.y] as [number, number]))
    if (!spotsOn.length) return
    const mean = spotsOn.reduce((sum, [x]) => sum + x, 0) / spotsOn.length
    // A card or a stamp was pressed somewhere else, so the eye has to be led to the place.
    if (fly) camera.fit(300)
    setDock((fly ? mean > board.width / 2 : camera.toScreen(mean, 0)[0] > camera.middle[0]) ? 'left' : 'right')
  }, [board, faces, side])

  useEffect(() => () => hold(null), [])

  const toSpot = useCallback((id: string | null) => {
    setPicked(id)
    setMode('measure')
    setTray('left')
    setFocus(null)
    hold(null)
    setClose(false)
    if (id) requestAnimationFrame(() => requestAnimationFrame(() => { reading.current?.focus({ preventScroll: true }); reading.current?.select() }))
  }, [])

  const keepReading = (id: string, value: number | null) => {
    sound.stamp()
    measure(id, value)
    setPicked(null)
    setHeld(null)
    setClose(false)
    if (close) camera.fit()
    requestAnimationFrame(() => requestAnimationFrame(() => reading.current?.focus({ preventScroll: true })))
  }

  const closer = () => {
    if (close || !spot) { setClose(false); return camera.fit() }
    setClose(true)
    camera.show(mirror(board, side, spot.points).map((p) => [p.x, p.y]), 30)
  }

  const pickBroken = useCallback((ref: string) => {
    setPart(ref)
    sound.touch()
    if (faces[side].bare.has(ref) || !faces[side].view.parts.some((p) => p.ref === ref)) setSide(sideOf(board, ref))
  }, [setPart, faces, side, board])
  const whatIf = (ref: string | null) => {
    choose(null)
    setMode('whatif')
    setTray('left')
    setPage('changed')
    if (ref) { twin.mend(); pickBroken(ref) }
  }
  const mend = (ref: string) => {
    choose(null)
    setMode('measure')
    setMending(ref)
    setTray('right')
    const to = sideOf(board, ref)
    if (to !== side) setSide(to)
  }
  const mendLit = useCallback((points: TestPoint[]) => {
    setMendAt(points)
    hold(points.length ? { parts: [...new Set(points.map((p) => p.part))], nets: [] } : null)
  }, [])
  const backToMine = () => { setMode('measure'); setTray('left'); if (page === 'changed') setPage('ask') }

  const ask = async (q: string) => {
    if (asking) return
    setPage('ask')
    setTray('right')
    setProblem('')
    setAsking(q)
    const about = focus
    choose(null) // the light that runs over the board needs the board
    try {
      const answer = await api.askBoard(board.id, {
        question: q, history: work.questions.slice(-4).map((t) => ({ q: t.q, a: t.answer.text.slice(0, 3900) })), readings: work.readings.slice(-80), symptoms: work.symptoms,
        part: about?.kind === 'part' ? about.id : null, net: about?.kind === 'net' ? about.id : null, outside,
      })
      sound.print()
      learn({ q, part: about?.kind === 'part' ? about.id : null, net: about?.kind === 'net' ? about.id : null, answer, at: new Date().toISOString() })
    } catch (error) {
      setProblem(error instanceof ApiError && error.status > 0 ? `${error.message} Your question is still here: “${q}”` : `No answer came back. Check your connection and ask again: “${q}”`)
    } finally {
      setAsking(null)
    }
  }

  const ready = bench.thread !== null
  const first = useRef(ask)
  useLayoutEffect(() => { first.current = ask })
  useEffect(() => {
    const q = ready ? takeQuestion() : ''
    if (q) void first.current(q)
  }, [ready])
  const wanted = ready && !tips
  useEffect(() => {
    if (!wanted) return
    let here = true
    api.notes(board.id).then((got) => { if (here) setTips(got) }, () => undefined) // the bench works without them
    return () => { here = false }
  }, [wanted, board.id, setTips])

  const fly = (cite: Cite) => {
    const lit = litOf(board, cite)
    if (!lit) return
    setTray('right')
    setFocus(null)
    hold(lit)
    const shows = (q: Side) => faces[q].view.parts.filter((p) => (lit.parts.length ? lit.parts.includes(p.ref) && !faces[q].bare.has(p.ref) : p.pads.some((x) => x.net && lit.nets.includes(x.net))))
    const to = shows(side).length ? side : side === 'front' ? 'back' : 'front'
    if (to !== side) setSide(to)
    requestAnimationFrame(() => camera.show(shows(to).map(centre), 22))
  }

  const search = async () => {
    setBusy(true)
    const weighed = work.readings.filter((r) => spots.find((q) => q.id === r.id)?.weighs).map((r) => ({ test_id: r.id, value: r.value }))
    await open({ board: board.id, mode: 'repair', symptoms: work.symptoms, readings: weighed, text: work.notes.map((q) => `${q.part}: ${q.text}`).join('. ').slice(0, 280) }, null)
    setBusy(false)
  }

  const flip = () => { setSide(side === 'front' ? 'back' : 'front'); setHover({ part: null, net: null }) }

  useKeys({
    escape: () => { if (over) setOver(null); else if (focus) choose(null); else { hold(null); camera.fit() } },
    enter: () => { if (!over && typing) { setTray('left'); reading.current?.focus() } },
    find: () => { flushSync(() => { setPage('cards'); setTray('right') }); finding.current?.focus() /* at once, so that a fast typist loses no letter */ },
    flip: () => { if (hasBack(board)) flip() },
    loupe: () => dispatch({ type: 'loupe' }),
    off: s.panel !== null || over !== null,
  })

  const measured = useMemo(() => {
    const map = new Map<string, boolean>()
    for (const r of work.readings) {
      const at = spots.find((q) => q.id === r.id)
      if (!at) continue
      const key = at.part ? `part ${at.part}` : `net ${at.net}`
      const state = checked?.rows.find((q) => q.id === r.id)?.state
      map.set(key, map.get(key) || (!!state && state !== 'ok'))
    }
    return map
  }, [work.readings, spots, checked])
  const noted = useMemo(() => new Set(work.notes.map((q) => q.part)), [work.notes])
  const show = broken ?? base
  const flags = useMemo(() => {
    if (mode !== 'whatif' || !show || !area) return []
    const most = area.w < 500 ? 3 : 6
    const k = Math.max(2, Math.min((area.w - 60) / (board.width + 1), (area.h - 56) / (board.height + 1)))
    return placeFlags(view, flagged(board, broken ? show.nets : show.nets.map((q) => ({ ...q, after: q.before })), most), area, k, broken?.part ?? null)
  }, [mode, show, broken, board, view, area])
  const hot = broken?.readings.find((r) => r.type === 'heat' && r.changed && board.parts.some((p) => p.ref === r.after))?.after ?? null
  const fromCards = useCallback((at: Focus) => choose(at, true), [choose])

  const left = mode === 'measure'
  const card = left && mending !== null
  const tabs: { name: string; on: boolean; go: () => void }[] = [
    { name: 'Measure', on: tray === 'left' && left, go: backToMine },
    { name: 'What if', on: tray === 'left' && !left, go: () => whatIf(null) },
    ...(left ? [] : [{ name: 'Changes', on: tray === 'right' && page === 'changed', go: () => { setPage('changed'); setTray('right') } }]),
    ...(mending !== null ? [{ name: 'Fix', on: tray === 'right' && card, go: () => { setMode('measure'); setTray('right') } }] : [
      { name: 'Ask', on: tray === 'right' && page === 'ask', go: () => { setPage('ask'); setTray('right') } },
      { name: 'Parts', on: tray === 'right' && page === 'cards', go: () => { setPage('cards'); setTray('right') } },
    ]),
  ]

  return (
    <>
      <main className={css.bench} inert={over === 'report' || over === 'hide'} data-tray={tray} data-tag={focus ? true : undefined} data-mend={(mending !== null && mode === 'measure' && tray === 'right') || undefined}>
        <h1 className="sr">{board.name} on the workbench</h1>
        {(!left || (spot?.powered && typing)) && <SupplyCable key={`cable ${side}`} board={view} live />}
        <BoardStage key={side} board={view} bare={bare} trace={{ onNet: (net) => (left ? choose(net ? { kind: 'net', id: net } : null) : hold(net ? { parts: [], nets: [net] } : null)) }}
          onPick={(part) => { sound.touch(); if (left) choose({ kind: 'part', id: part }); else pickBroken(part) }}
          chosen={left ? (focus?.kind === 'part' ? focus.id : null) : twin.part}
          under={<>{!left && show && <LiveLines board={view} nets={show.nets} broken={!!broken} />}{asking && <Searching board={view} />}</>}>
          {left && mending && <PadLights points={mirror(board, side, mendAt)} scale={Math.max(0.55, Math.min(1.4, board.width / 60))} />}
          {!left && <Signs board={view} lit={twin.lit} hot={hot} points={mirror(board, side, twin.look?.points ?? [])} />}
        </BoardStage>

        <div className={css.grid}>
          <div className={css.left}>
            <div className={css.dividers} role="group" aria-label="What to do">
              <button aria-pressed={left} onClick={backToMine}>Measure my board</button>
              <button aria-pressed={!left} onClick={() => whatIf(null)}>What if a part fails</button>
            </div>
            <div className={css.half}>
              {left ? <Measure board={board} bench={bench} spot={spot} first={!work.readings.length} picked={picked !== null} short={unsafe(spots, board, work.readings)} under={under} field={reading}
                onKeep={keepReading} onTyping={setHeld} onSpot={toSpot} onFlip={flip} onClose={closer} close={close} onFocus={fromCards} onSearch={() => void search()} busy={busy} onMend={mend} mending={mending !== null} />
                : <Break board={board} twin={twin} onPick={pickBroken} onHide={() => setOver('hide')} />}
            </div>
          </div>

          <div className={css.well} ref={well} />

          <div className={css.right}>
            {left && mending && <MendPanel key={mending} board={board} bench={bench} part={mending} onFly={fly} onPoints={mendLit} onNext={mend} onClose={() => setMending(null)} />}
            <div className={css.book} hidden={left && mending !== null}>
            <svg className={css.rings} viewBox="0 0 320 26" preserveAspectRatio="xMidYMin slice" aria-hidden="true">
              {Array.from({ length: 16 }, (_, i) => <g key={i} transform={`translate(${14 + i * 19.500} 0)`}><circle cx="0" cy="19" r="4" fill="#26333b" /><path d="M-1.500 19C-6 4 6 -1 3 13" fill="none" stroke="#39464d" strokeWidth="3" /><path d="M-1.500 19C-6 4 6 -1 3 13" fill="none" stroke="#c3cbcd" strokeWidth="1.500" /></g>)}
            </svg>
            <div className={css.dividers} role="group" aria-label="Notebook">
              {!left && <button aria-pressed={page === 'changed'} onClick={() => setPage('changed')}>What changed</button>}
              <button aria-pressed={page === 'ask'} onClick={() => setPage('ask')}>{left ? 'Questions' : 'Ask'}</button>
              <button aria-pressed={page === 'cards'} onClick={() => setPage('cards')}>{left ? 'Parts and lines' : 'Parts'}</button>
            </div>
            <div className={css.page} data-page={page}>
              {page === 'cards' ? <Cards board={board} chosen={focus} measured={measured} noted={noted} field={finding} onFocus={left ? fromCards : (at) => { if (at.kind === 'part') pickBroken(at.id); else hold({ parts: [], nets: [at.id] }) }} />
                : page === 'changed' ? <Changed twin={twin} />
                : (
                  <>
                    {tips && <Tips board={board} tips={tips} onFly={fly} onDrop={(i) => setTips({ ...tips, notes: tips.notes.filter((_, k) => k !== i) })} />}
                    {!work.questions.length && !asking && !problem && !tips?.notes.length && <p className={css.empty}>Ask in plain words. The answer is worked out from this board’s own design, its circuit and your readings, and every claim has a number you can press to see it on the board.</p>}
                    <Notebook board={board} pinned={!!tips} talks={work.questions} asking={asking} problem={problem} onFly={fly} onAsk={(q) => void ask(q)} />
                    {!work.questions.length && !asking && spots.length > 0 && <Follow list={ideas(board, work.symptoms, checked)} onAsk={(q) => void ask(q)} label="Questions to start with" />}
                  </>
                )}
            </div>
            <Pad board={board} about={left ? focus : null} onLoose={() => choose(null)} busy={asking !== null} outside={outside} setOutside={setOutside} onAsk={(q) => void ask(q)} field={question} />
            </div>
          </div>

          <div className={css.tabs} role="group" aria-label="Drawer">{tabs.map((t) => <button key={t.name} aria-pressed={t.on} onClick={t.go}>{t.name}</button>)}</div>
        </div>

        <div className={css.plate}><b>{board.name}</b>{hasBack(board) && <button onClick={flip}>{side === 'front' ? 'Front' : 'Back'}<span>turn it over</span></button>}<Corrections board={board} spots={spots} /></div>
        {left && typing && spot && <Rings board={board} view={view} side={side} spot={spot} />}
        {left && <Flags board={board} view={view} side={side} spots={spots} readings={work.readings} checked={checked} onSpot={toSpot} />}
        {left && <Stickers view={view} notes={work.notes} onPick={(part) => choose({ kind: 'part', id: part })} />}
        {!left && <div className={css.leads}><VoltFlags flags={flags} broken={!!broken} /></div>}
        {typing && <div className={`${css.leads} ${css.probes}`}><Leads board={view} /></div>}
        <Readout board={board} spots={spots} />
        <div className={css.corner}>
          <Beads bench={bench} open={over === 'steps'} onOpen={() => setOver(over === 'steps' ? null : 'steps')} />
          <button className={css.print} onClick={() => setOver('report')}>Print the report</button>
        </div>
        {left && focus && <Tag board={board} view={view} bench={bench} at={focus} dock={dock} onFocus={choose} onSpot={toSpot} onBreak={whatIf} onMend={mend}
          onAsk={() => { setPage('ask'); setTray('right'); if (innerWidth <= 960) setTimeout(() => question.current?.focus(), 50); else question.current?.focus() }} />}
        {over === 'steps' && <StepsSheet bench={bench} onClose={() => setOver(null)} />}
      </main>
      {over === 'report' && <Report board={board} bench={bench} onClose={() => setOver(null)} />}
      {over === 'hide' && broken && <TinkerHide board={board} broken={broken} onClose={() => setOver(null)} />}
    </>
  )
}

/** Tells the camera and the styles which part of the screen the board may use. */
function useArea(ref: RefObject<HTMLDivElement | null>): Rect | null {
  const [area, setArea] = useState<Rect | null>(null)
  useLayoutEffect(() => {
    const el = ref.current!
    const measure = () => {
      const r = el.getBoundingClientRect()
      const next = { x: r.x, y: r.y, w: r.width, h: r.height }
      camera.setArea(next)
      setArea(next)
      const root = document.documentElement.style
      for (const [k, v] of Object.entries(next)) root.setProperty(`--area-${k}`, `${v}px`)
    }
    measure()
    const watch = new ResizeObserver(measure)
    watch.observe(el)
    window.addEventListener('resize', measure)
    return () => { watch.disconnect(); window.removeEventListener('resize', measure) }
  }, [ref])
  return area
}

interface Keys { escape: () => void; enter: () => void; find: () => void; flip: () => void; loupe: () => void; off: boolean }

function useKeys(keys: Keys) {
  const now = useRef(keys)
  useLayoutEffect(() => { now.current = keys })
  useEffect(() => {
    const press = (e: KeyboardEvent) => {
      const at = e.target as HTMLElement
      const k = now.current
      if (e.metaKey || e.ctrlKey || e.altKey || e.defaultPrevented) return
      if (e.key === 'Escape') {
        if (at.closest('input, textarea')) return at.blur()
        // The shared key handler closes the sheets of the rail.
        return document.querySelector('[role="dialog"][data-kind]') ? undefined : k.escape()
      }
      if (k.off || at.closest('input, textarea, select')) return
      if (e.key === 'Enter') { if (!at.closest('button, a, summary')) { e.preventDefault(); k.enter() } return }
      const act: Record<string, () => void> = { '/': k.find, f: k.flip, l: k.loupe, '+': () => camera.zoom(1.4), '=': () => camera.zoom(1.4), '-': () => camera.zoom(1 / 1.4), 0: () => camera.fit() }
      const run = act[e.key.length === 1 ? e.key.toLowerCase() : e.key]
      if (run) { e.preventDefault(); run() }
    }
    window.addEventListener('keydown', press)
    return () => window.removeEventListener('keydown', press)
  }, [])
}
