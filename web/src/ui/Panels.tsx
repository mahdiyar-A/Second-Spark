import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactElement, type ReactNode } from 'react'
import { api, ApiError } from '../api/client'
import type { Challenge } from '../api/types'
import { camera } from '../board/camera'
import { centre } from '../board/geometry'
import { setHover } from '../board/hover'
import { useGame } from '../case/game'
import { currentTest, keyOf } from '../case/reducer'
import { Close, Key, Tape } from './bits'
import css from './Panels.module.css'

function Sheet({ title, children, kind }: { title: string; children: ReactNode; kind: string }) {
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

function Search() {
  const { s, dispatch } = useGame()
  const [q, setQ] = useState('')
  const [at, setAt] = useState(0)
  const board = s.board!
  const found = useMemo(() => {
    const t = q.trim().toLowerCase()
    const parts = board.parts.map((p) => ({ kind: 'part' as const, id: p.ref, name: p.ref, more: `${p.value}. ${p.job}` }))
    const nets = board.nets.map((n) => ({ kind: 'net' as const, id: n.name, name: n.label, more: `joins ${n.pads} pads` }))
    const all = [...parts, ...nets]
    if (!t) return parts.slice(0, 7)
    const rank = (h: (typeof all)[number]) => {
      const [name, more] = [h.name.toLowerCase(), `${h.id} ${h.more}`.toLowerCase()]
      return name === t ? 4 : name.startsWith(t) ? 3 : name.includes(t) ? 2 : more.includes(t) ? 1 : 0
    }
    return all.filter((h) => rank(h) > 0).sort((a, b) => rank(b) - rank(a)).slice(0, 7)
  }, [q, board])
  const choose = (i: number) => {
    const h = found[i]
    if (!h) return
    dispatch({ type: 'panel', panel: null })
    if (h.kind === 'net') {
      camera.fit()
      setHover({ net: h.id, part: null })
    } else {
      const part = board.parts.find((p) => p.ref === h.id)!
      camera.show([centre(part)], 34)
      setHover({ part: h.id, net: null })
      if (s.file?.suspects.some((x) => x.part === h.id)) dispatch({ type: 'suspect', key: keyOf(h.id) })
    }
  }
  return (
    <Sheet title="Find a part or a line" kind="search">
      <input autoFocus className={css.input} value={q} placeholder="U1, 3.3 V, capacitor" aria-label="Part, value or line" role="combobox" aria-expanded="true" aria-controls="found" aria-activedescendant={found[at] ? `found-${at}` : undefined}
        onChange={(e) => { setQ(e.target.value); setAt(0) }}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); setAt((i) => Math.max(0, Math.min(found.length - 1, i + (e.key === 'ArrowDown' ? 1 : -1)))) }
          if (e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); choose(at) }
        }} />
      <ul id="found" role="listbox" className={css.found}>
        {found.map((h, i) => (
          <li key={h.kind + h.id} id={`found-${i}`} role="option" aria-selected={i === at} onPointerEnter={() => setAt(i)} onClick={() => choose(i)}><b>{h.name}</b> {h.more}</li>
        ))}
        {!found.length && <li className={css.nothing}>Nothing on this board matches. Try a reference such as {board.parts[0].ref}.</li>}
      </ul>
    </Sheet>
  )
}

function Tests() {
  const { s, dispatch } = useGame()
  const file = s.file!
  const now = currentTest(s)
  const top = Math.max(...file.tests.map((t) => t.gain), 0.01)
  return (
    <Sheet title="Choose a different test" kind="tests">
      <p>Best first. A longer bar means the answer is expected to tell you more.</p>
      <ul className={css.tests}>
        {[...file.next, ...file.tests.filter((t) => !file.next.some((q) => q.id === t.id))].map((t) => (
          <li key={t.id}>
            <button onClick={() => dispatch({ type: 'pick', testId: t.id })} aria-current={t.id === now?.id || undefined}>
              <span>{t.label}<small>{t.powered ? 'power on' : 'power off'}{t.gain < 0.02 && ', would tell you nothing new'}</small></span>
              <i aria-hidden="true"><u style={{ transform: `scaleX(${t.gain / top})` }} /></i>
            </button>
          </li>
        ))}
      </ul>
    </Sheet>
  )
}

const LIES = ['U99 is shorted', 'The 3.3 V rail reads 7.2 V', 'R1 is dead, replace it']

function Fool() {
  const { s } = useGame()
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [said, setSaid] = useState<{ text: string; result: Challenge | null; problem: string } | null>(null)
  const send = async (claim: string) => {
    if (!claim.trim()) return
    setText(claim)
    setBusy(true)
    try {
      setSaid({ text: claim, result: await api.challenge(s.file!.id, claim), problem: '' })
    } catch (error) {
      setSaid({ text: claim, result: null, problem: error instanceof ApiError ? error.message : 'The checker did not answer.' })
    }
    setBusy(false)
  }
  const submit = (e: FormEvent) => { e.preventDefault(); void send(text) }
  return (
    <Sheet title="Try to fool the checker" kind="fool">
      <p>Nothing the coach writes reaches this bench until it agrees with the board and your readings. Write something false and see what happens.</p>
      <ul className={css.lies}>{LIES.map((l) => <li key={l}><button onClick={() => void send(l)} disabled={busy}>{l}</button></li>)}</ul>
      <form onSubmit={submit} className={css.claim}>
        <input className={css.input} value={text} onChange={(e) => setText(e.target.value)} maxLength={400} aria-label="Your claim" placeholder="Write your own claim" />
        <button disabled={busy || !text.trim()}>{busy ? 'Checking' : 'Check it'}</button>
      </form>
      <div aria-live="polite">
        {said?.problem && <p className={css.bad}>{said.problem}</p>}
        {said?.result && (
          <div className={css.ruling} key={said.text}>
            <p className={css.quote}><Struck text={said.text} spans={said.result.violations.map((v) => v.span)} /></p>
            <span className={css.stamp} data-ok={!said.result.blocked || undefined}>{said.result.blocked ? 'Rejected' : 'Allowed'}</span>
            {said.result.blocked
              ? <ul>{said.result.violations.map((v, i) => <li key={i}>{v.reason}</li>)}</ul>
              : <p>Nothing in that contradicts the board or your readings, so it would be let through.</p>}
          </div>
        )}
      </div>
    </Sheet>
  )
}

function Struck({ text, spans }: { text: string; spans: string[] }) {
  let parts: (string | ReactElement)[] = [text]
  spans.filter(Boolean).forEach((span, i) => {
    parts = parts.flatMap((p) => {
      if (typeof p !== 'string' || !p.includes(span)) return [p]
      const cut = p.indexOf(span)
      return [p.slice(0, cut), <s key={`${i}${span}`}>{span}</s>, p.slice(cut + span.length)]
    })
  })
  return <>{parts}</>
}

function Help() {
  const { s, dispatch, tellTips } = useGame()
  const keys: [string, string][] = [
    ['Enter', 'Do the suggested thing'], ['1 to 9', 'Open a suspect'], ['/', 'Find a part'], ['L', 'Loupe on or off'], ['U', 'Undo the last clue'],
    ['Arrows', 'Move across the board or turn the dial'], ['Space', 'Show the pads of a part'], ['+ - 0', 'Zoom in, out, fit'], ['S', 'Sound on or off'], ['Esc', 'Put things away'],
  ]
  return (
    <Sheet title="How this works" kind="help">
      <p>A part on this board has failed. Each reading makes some suspects taller and others shorter. When one stands far above the rest, name it.</p>
      <p>Follow the white slip, or probe by hand: turn the dial, then drag the red and black probes onto two pads.</p>
      <dl>{keys.map(([k, v]) => <div key={k}><dt><Key>{k}</Key></dt><dd>{v}</dd></div>)}</dl>
      {s.board && (
        <details><summary>What this board's tests can and cannot see</summary>
          <p>They can find:</p><ul>{s.board.limits.checks.map((c) => <li key={c}>{c}</li>)}</ul>
          <p>They cannot see:</p><ul>{s.board.limits.outside.map((c) => <li key={c}>{c}</li>)}</ul>
        </details>
      )}
      {s.scene === 'case' && !s.file?.closed_at && <button className={css.again} onClick={() => { dispatch({ type: 'panel', panel: null }); tellTips(0) }}>Show the tips again</button>}
    </Sheet>
  )
}

function Shelf() {
  const { s } = useGame()
  const tone = { 'usbc-power': '#1b4a86', 'stm32-mini': '#0e5a45', 'stm32-breakout': '#33393d' } as Record<string, string>
  return (
    <Sheet title="Closed cases" kind="shelf">
      {s.shelf.length === 0 ? <p>The drawer is empty. Close a case and its file is kept here.</p> : (
        <ol className={css.spines}>
          {s.shelf.slice(0, 18).map((c) => (
            <li key={c.id} style={{ background: tone[c.board] ?? '#5d4b63' }}>
              <b>{c.part ?? 'Other'}</b><span>{c.label}</span><small>{c.board_name}, {c.tests} {c.tests === 1 ? 'test' : 'tests'}</small>
            </li>
          ))}
        </ol>
      )}
      <p className={css.note}>Only practice cases are kept here. Real repairs stay private to whoever has their link.</p>
    </Sheet>
  )
}

export function Panels() {
  const { s } = useGame()
  switch (s.panel) {
    case 'search': return s.board ? <Search /> : null
    case 'tests': return s.file ? <Tests /> : null
    case 'fool': return s.file ? <Fool /> : null
    case 'help': return <Help />
    case 'shelf': return <Shelf />
    default: return null
  }
}
