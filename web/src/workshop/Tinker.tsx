import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { api, ApiError } from '../api/client'
import type { BoardView, Breakable, Broken, BrokenReading } from '../api/types'
import { SupplyCable } from '../bench/SupplyCable'
import { BoardStage } from '../board/BoardStage'
import { camera, type Rect } from '../board/camera'
import { setHover } from '../board/hover'
import { useGame } from '../case/game'
import { Figure } from '../suspects/Figure'
import { Plain, Screw, Tape } from '../ui/bits'
import { isOwn } from '../api/packs'
import { sound } from '../ui/sound'
import { Ammeter, Damage, LiveLines, Roll, Signs, VoltFlags } from './TinkerArt'
import { TinkerHide } from './TinkerHide'
import { faultWords, flagged, litWhenHealthy, placeFlags, sayAmps, surprise } from './tinkerLogic'
import css from './Tinker.module.css'

const lightsNow = (lights: Broken['lights']) => lights.filter((l) => l.after).map((l) => l.part)

/** A healthy board to break on purpose. Every number comes from the same circuit model that runs the cases. */
export function Tinker({ board }: { board: BoardView }) {
  const { dispatch, leave } = useGame()
  const [faults, setFaults] = useState<Breakable[]>([])
  const [base, setBase] = useState<Broken | null>(null)
  const [part, setPart] = useState<string | null>(null)
  const [broken, setBroken] = useState<Broken | null>(null)
  const [hiding, setHiding] = useState(false)
  const [look, setLook] = useState<BrokenReading | null>(null)
  const [tray, setTray] = useState<'break' | 'watch'>('break')
  const [area, setArea] = useState<Rect | null>(null)
  const well = useRef<HTMLDivElement>(null)
  const tags = useRef<HTMLElement>(null)
  const wanted = useRef(0)
  const last = useRef<string | null>(null)
  const done = useRef(new Map<string, Broken>())

  const fail = useCallback((error: unknown) => {
    if (error instanceof ApiError && error.status > 0) dispatch({ type: 'notice', text: error.message, bad: true })
    else dispatch({ type: 'down' })
  }, [dispatch])

  const load = useCallback(async (ref: string, mode: string) => {
    const key = `${ref}/${mode}`
    const got = done.current.get(key) ?? (await api.breakIt(board.id, ref, mode))
    done.current.set(key, got)
    return got
  }, [board.id])

  useEffect(() => {
    let gone = false
    api.faults(board.id).then(async (list) => {
      if (gone) return
      setFaults(list)
      // Any fault carries the healthy numbers beside its own, so the first one tells how the board normally runs.
      if (list.length) setBase(await load(list[0].part, list[0].modes[0].mode))
    }).catch((e: unknown) => { if (!gone) fail(e) })
    return () => { gone = true }
  }, [board.id, load, fail])

  useLayoutEffect(() => {
    const el = well.current!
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
  }, [])

  const breakIt = useCallback(async (ref: string, mode: string) => {
    const turn = ++wanted.current
    setPart(ref)
    setLook(null)
    try {
      const got = await load(ref, mode)
      if (turn !== wanted.current) return
      last.current = `${ref}/${mode}`
      sound.click()
      setBroken(got)
      setTray('watch')
      camera.fit()
    } catch (error) {
      if (turn === wanted.current) fail(error)
    }
  }, [load, fail])

  const mend = () => {
    wanted.current++
    sound.stamp()
    setBroken(null)
    setPart(null)
    setLook(null)
    setTray('break')
    camera.fit()
  }
  const pick = useCallback((ref: string, byKey: boolean) => {
    setPart(ref)
    setTray('break')
    sound.touch()
    if (byKey) requestAnimationFrame(() => tags.current?.querySelector<HTMLElement>('button')?.focus({ preventScroll: true }))
  }, [])
  const chance = () => {
    const only = part && !broken ? faults.filter((f) => f.part === part) : []
    const got = surprise(only.length ? only : faults, last.current)
    if (got) void breakIt(got.part, got.mode)
  }

  const show = broken ?? base
  const flags = useMemo(() => {
    if (!show || !area) return []
    const most = area.w < 500 ? 3 : 6
    const list = broken ? flagged(board, show.nets, most) : flagged(board, show.nets.map((q) => ({ ...q, after: q.before })), most)
    const k = Math.max(2, Math.min((area.w - 60) / (board.width + 1), (area.h - 56) / (board.height + 1)))
    return placeFlags(board, list, area, k, broken?.part ?? null)
  }, [show, broken, board, area])
  const lit = useMemo(() => (broken ? lightsNow(broken.lights) : base ? [...litWhenHealthy(board, base.nets)] : []), [broken, base, board])
  const wasLit = useMemo(() => (base ? litWhenHealthy(board, base.nets) : new Set<string>()), [base, board])
  const hot = broken?.readings.find((r) => r.type === 'heat' && r.changed && board.parts.some((p) => p.ref === r.after))?.after ?? null
  const picked = board.parts.find((p) => p.ref === part)
  const ways = faults.find((f) => f.part === part)
  const moved = broken?.readings.filter((r) => r.changed) ?? []
  const still = broken ? broken.readings.length - moved.length : base?.readings.length ?? 0
  const noticed = broken?.symptoms.filter((q) => q.on) ?? []
  const lightWords = broken ? sayLights([...wasLit], lit) : null
  const said = !broken ? (picked ? `${picked.ref} picked. ${ways ? `${ways.modes.length} ${ways.modes.length === 1 ? 'way' : 'ways'} to break it.` : 'It cannot be broken here.'}` : 'The board is healthy.')
    : `${broken.label}. ${moved.length} readings changed. The board draws ${sayAmps(broken.amps.after)}. ${noticed.length ? `The owner would say: ${noticed.map((q) => q.label).join('. ')}.` : 'Nobody would notice.'}`

  return (
    <>
      <div className={css.bench} inert={hiding} data-tray={tray}>
        <SupplyCable board={board} live />
        <div className={css.left}>
          <section ref={tags} className={css.tags} aria-label="Ways to break it">
            <Tape at="top" />
            {picked ? (
              <>
                <header>
                  <Figure kind={picked.kind} value={picked.value} name={picked.ref} />
                  <div><h2>How should {picked.ref} fail?</h2><p><code>{picked.value}</code></p></div>
                </header>
                {ways ? (
                  <ul key={picked.ref}>
                    {ways.modes.map((m) => {
                      const on = broken?.part === picked.ref && broken.mode === m.mode
                      return (
                        <li key={m.mode}>
                          <button aria-pressed={on} onClick={() => (on ? mend() : void breakIt(picked.ref, m.mode))}>
                            <Damage mode={m.mode} /><span>{faultWords(m.label, picked.ref)}</span>
                          </button>
                        </li>
                      )
                    })}
                  </ul>
                ) : <p className={css.none}>The bench has no believable way to break {picked.ref}. Pick one of the parts in the box.</p>}
              </>
            ) : <p className={css.none}><b>Pick a part first.</b> Click one on the board, or take it from the box. Its damage tags hang here.</p>}
          </section>
          <section className={css.box} aria-label="Parts you can break">
            <svg className={css.hinge} aria-hidden="true"><Screw x={12} y={12} r={5} /></svg>
            <h2>Parts box <span>{faults.length} parts can fail</span></h2>
            <ul>
              {faults.map((f) => {
                const own = board.parts.find((p) => p.ref === f.part)
                return (
                  <li key={f.part}>
                    <button aria-pressed={part === f.part} data-broken={broken?.part === f.part || undefined} aria-label={`${f.part}, ${f.kind}, ${own?.value ?? ''}. ${f.modes.length} ${f.modes.length === 1 ? 'way' : 'ways'} to break it`}
                      onClick={(e) => pick(f.part, e.detail === 0)} onPointerEnter={() => setHover({ part: f.part })} onPointerLeave={() => setHover({ part: null })}
                      onFocus={() => setHover({ part: f.part })} onBlur={() => setHover({ part: null })}>
                      <Figure kind={f.kind} value={own?.value ?? ''} name={f.part} /><b>{f.part}</b>
                    </button>
                  </li>
                )
              })}
            </ul>
          </section>
        </div>

        <section className={css.slip} aria-label="What to do now">
          <Tape at="left" /><Tape at="right" />
          <div className={css.words} key={broken?.label ?? part ?? ''}>
            <h2>{broken ? `${broken.label}.` : picked && ways ? `Now choose how ${picked.ref} fails.` : 'Pick a part and break it.'}</h2>
            <p>{broken ? <Plain text={sentence(broken.lesson, broken.part)} /> : picked && ways ? picked.job || 'Its damage tags hang on the left.' : `This ${board.name} is healthy and running. It is a simulated board, so you can break it as often as you like and watch what changes.`}</p>
          </div>
          <div className={css.acts}>
            {broken ? <button className={css.main} onClick={mend}>Mend it</button> : <button className={css.main} disabled={!faults.length} onClick={chance}>{picked && ways ? 'Choose for me' : 'Break something for me'}</button>}
            {broken && <button className={css.second} onClick={() => setHiding(true)}>{isOwn(board.id) ? 'Hide it for later' : 'Hide it for a friend'}</button>}
            <div className={css.small}>
              {broken && <button className={css.plain} onClick={chance}>Another fault</button>}
              <button className={css.plain} onClick={leave}>{broken ? 'All boards' : 'Back to all boards'}</button>
            </div>
          </div>
        </section>

        <div className={css.well} ref={well} />
        <BoardStage board={board} onPick={pick} chosen={part}
          under={show && <LiveLines board={board} nets={show.nets} broken={!!broken} />}>
          <Signs board={board} lit={lit} hot={hot} points={look?.points ?? []} />
        </BoardStage>
        <VoltFlags flags={flags} broken={!!broken} />

        <section className={css.owner} data-quiet={(broken && !noticed.length) || undefined} aria-label="What the owner would notice">
          <i aria-hidden="true" />
          <h2>What the owner would tell you</h2>
          {!broken ? <p className={css.fine}>Nothing. It works.</p>
            : noticed.length ? <ul data-many={noticed.length > 2 || undefined}>{noticed.map((q) => <li key={q.id}>{q.label}</li>)}</ul>
              : <p>Nothing at all. This fault hides: the board still does its job, and only the meter can tell. Real boards carry faults like this for years.</p>}
        </section>

        <div className={css.right}>
          <Ammeter before={show?.amps.before ?? 0} now={(broken ? show?.amps.after : show?.amps.before) ?? 0} />
          <section className={css.roll2} aria-label="What a meter would read">
            <h2>What a meter would read</h2>
            {lightWords && <p className={css.lights}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 18V11a6 6 0 0 1 12 0v7z" fill={`url(#dome-${lit.length ? 'red' : 'blue'})`} opacity={lit.length ? 1 : 0.35} stroke="#14212a" strokeWidth="1.500" /><path d="M4 18h16M9 18v5M15 18v5" stroke="#14212a" strokeWidth="1.800" /></svg>{lightWords}</p>}
            {broken ? (
              <table>
                <thead><tr><th scope="col">Reading</th><th scope="col">Was</th><th scope="col">Now</th></tr></thead>
                <tbody>
                  {moved.map((r) => (
                    <tr key={r.test_id} data-bad={!r.ok || undefined} onPointerEnter={() => setLook(r)} onPointerLeave={() => setLook(null)}>
                      <th scope="row">{r.points.length ? <button onFocus={() => setLook(r)} onBlur={() => setLook(null)} onClick={() => setLook(r)} title="Show where the probes go">{r.label}</button> : r.label}</th>
                      <td data-say={isWords(r.before) || undefined}>{r.before}</td>
                      <td data-say={isWords(r.after) || undefined}><Roll now={r.after} was={r.before} /><span className="sr">{r.ok ? ', still in the healthy range' : ', out of range'}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : <p>{still ? `All ${still} readings are healthy. Break a part and the ones that move are printed here.` : 'Warming up.'}</p>}
            {broken && <p className={css.rest}>{moved.length ? `The other ${still} stay the same.` : `None of the ${still} readings moved.`}</p>}
          </section>
        </div>
        <div className={css.tabs} role="group" aria-label="Tray">
          <button aria-pressed={tray === 'break'} onClick={() => setTray('break')}>Break it</button>
          <button aria-pressed={tray === 'watch'} onClick={() => setTray('watch')}>What changed{broken ? ` ${moved.length}` : ''}</button>
        </div>
      </div>
      {hiding && broken && <TinkerHide board={board} broken={broken} onClose={() => setHiding(false)} />}
      <p className="sr" role="status" aria-live="polite">{said}</p>
    </>
  )
}

const isWords = (text: string) => /[a-z]{3}/i.test(text)

/** The heading already names the part, so the lesson does not start with it again. */
const sentence = (lesson: string, part: string) => (lesson.startsWith(`${part}: `) ? lesson.slice(part.length + 2) : lesson)

function sayLights(before: string[], after: string[]): string | null {
  const off = before.filter((q) => !after.includes(q))
  const on = after.filter((q) => !before.includes(q))
  const one = (list: string[], end: string) => `${list.join(' and ')} ${list.length > 1 ? 'have' : 'has'} ${end}.`
  if (off.length || on.length) return [off.length && one(off, 'gone dark'), on.length && one(on, 'come on')].filter(Boolean).join(' ')
  return after.length ? `${after.join(' and ')} still ${after.length > 1 ? 'light' : 'lights'} up.` : null
}
