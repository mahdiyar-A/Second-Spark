import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { api, ApiError } from '../api/client'
import type { Theory } from '../api/types'
import { useGame } from '../case/game'
import { percent } from '../case/reducer'
import { Plain } from '../ui/bits'
import { Sheet } from '../ui/Sheet'
import { keyFor } from '../versions/tree'
import css from './Partner.module.css'
import { book, moved, questions, STAMPS, write, writtenBy, type Line } from './talk'

const LONGEST = 300
let count = 0
const line = (who: Line['who'], text: string, more: Partial<Line> = {}): Line => ({ id: ++count, who, text, ...more })
const sorry = (error: unknown) => (error instanceof ApiError ? error.message : 'No answer came back. Try once more.')

function useBook(sheet: string) {
  const key = keyFor(useGame().s.file!)
  const [lines, setLines] = useState<Line[]>(() => book(sheet, key))
  const say = (l: Line) => setLines((all) => {
    const next = [...all, l]
    write(sheet, key, next)
    return next
  })
  return { lines, say }
}

function Lines({ lines, them, busy, children }: { lines: Line[]; them: string; busy: string; children: ReactNode }) {
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => { box.current?.scrollTo({ top: box.current.scrollHeight }) }, [lines.length, busy])
  return (
    <div className={css.lines} ref={box} role="log" aria-live="polite" tabIndex={0} aria-label="What was said">
      {!lines.length && !busy && children}
      {lines.map((l) => (
        <div key={l.id} className={css.line} data-who={l.who}>
          <b>{l.who === 'you' ? 'You' : them}</b>
          <p>{l.text}</p>
          {l.note && <em>{l.note}</em>}
          {l.blocked?.map((b) => <p key={b.text} className={css.struck}><s>{b.text}</s> <u>Rejected</u> {b.reasons.join(' ')}</p>)}
          {l.source && <small>{writtenBy(l.source)}</small>}
        </div>
      ))}
      {busy && <p className={css.busy}>{busy}</p>}
    </div>
  )
}

function Suggest({ all, onPick, busy }: { all: string[]; onPick: (q: string) => void; busy: boolean }) {
  if (!all.length) return null
  return <ul className={css.ideas} aria-label="Ideas">{all.map((q) => <li key={q}><button type="button" disabled={busy} onClick={() => onPick(q)}>{q}</button></li>)}</ul>
}

function Pen({ label, hint, button, busy, onSend, hand }: { label: string; hint: string; button: string; busy: boolean; onSend: (text: string) => void; hand?: boolean }) {
  const [text, setText] = useState('')
  const send = (e: FormEvent) => {
    e.preventDefault()
    if (!text.trim() || busy) return
    onSend(text.trim())
    setText('')
  }
  return (
    <form className={css.pen} onSubmit={send}>
      <input autoFocus value={text} maxLength={LONGEST} onChange={(e) => setText(e.target.value)} aria-label={label} placeholder={hint} data-hand={hand || undefined} />
      <button disabled={busy || !text.trim()}>{button}</button>
    </form>
  )
}

/** The owner only knows what they saw. When an answer settles something, it counts like a reading. */
export function OwnerSheet() {
  const { s, dispatch, once } = useGame()
  const { lines, say } = useBook('owner')
  const [busy, setBusy] = useState(false)
  const file = s.file!
  const ask = async (text: string) => {
    say(line('you', text))
    setBusy(true)
    let answered = false
    await once(async () => {
      answered = true
      try {
        const got = await api.interview(file.id, text)
        say(line('them', got.text, { source: got.source, blocked: got.blocked, note: got.clue ? moved(got.case, percent) : undefined }))
        if (got.clue) dispatch({ type: 'update', file: got.case, live: `The owner says: ${got.text} ${moved(got.case, percent)}` })
      } catch (error) {
        if (error instanceof ApiError && error.status === 0) throw error
        say(line('them', sorry(error)))
      }
    })
    if (!answered) say(line('them', 'One moment, the meter is still busy. Ask again when it is done.'))
    setBusy(false)
  }
  if (file.closed_at) return <Sheet title="Ask the owner" kind="owner"><p>This one is closed, so there is nobody left to ask.</p></Sheet>
  return (
    <Sheet title="Ask the owner" kind="owner">
      <p className={css.intro}>The owner is simulated. They tell you what they saw, not what broke.</p>
      <Lines lines={lines} them="Owner" busy={busy ? 'Thinking back' : ''}>
        <div className={css.line} data-who="them"><b>Owner</b><p>{file.complaint}</p></div>
      </Lines>
      <Suggest all={questions(s.board!, file)} onPick={(q) => void ask(q)} busy={busy} />
      <Pen label="Your question" hint="Ask what it does, or does not do" button="Ask" busy={busy} onSend={(t) => void ask(t)} />
    </Sheet>
  )
}

export function AskSheet() {
  const { s } = useGame()
  const { lines, say } = useBook('ask')
  const [busy, setBusy] = useState(false)
  const file = s.file!
  const ask = async (text: string) => {
    say(line('you', text))
    setBusy(true)
    try {
      const got = await api.ask(file.id, text)
      say(line('them', got.text, { source: got.source, blocked: got.blocked }))
    } catch (error) {
      say(line('them', sorry(error)))
    }
    setBusy(false)
  }
  const top = file.suspects[0]?.part
  const ideas = file.closed_at ? ['What gave it away?', 'What is a regulator?'] : ['Why this test?', ...(top ? [`What does ${top} do?`] : []), 'What does OL mean?', 'How do I use diode mode?']
  return (
    <Sheet title="Ask the coach" kind="ask">
      <p className={css.intro}>About this case, a part, your meter or how circuits work. Answers go by your readings only.</p>
      <Lines lines={lines} them="Coach" busy={busy ? 'Looking at your readings' : ''}><p className={css.none}>Nothing asked yet.</p></Lines>
      <Suggest all={ideas} onPick={(q) => void ask(q)} busy={busy} />
      <Pen label="Your question" hint="Type a question" button="Ask" busy={busy} onSend={(t) => void ask(t)} />
    </Sheet>
  )
}

const Mark = ({ ok }: { ok: boolean }) => <svg viewBox="0 0 18 18" aria-hidden="true" data-ok={ok || undefined}>{ok ? <path d="M3 10l4 4L15 4" /> : <path d="M4 4l10 10M14 4L4 14" />}</svg>

export function TheorySheet() {
  const { s, dispatch } = useGame()
  const [busy, setBusy] = useState(false)
  const [said, setSaid] = useState<{ text: string; got: Theory | null; problem: string } | null>(null)
  const file = s.file!
  const send = async (text: string) => {
    setBusy(true)
    try {
      setSaid({ text, got: await api.theory(file.id, text), problem: '' })
    } catch (error) {
      setSaid({ text, got: null, problem: sorry(error) })
    }
    setBusy(false)
  }
  const idea = (file.suspects.find((q, i) => i > 0 && q.part && q.word !== 'cleared') ?? file.suspects.find((q) => q.part))?.modes[0]?.label
  const got = said?.got
  const free = s.step === 'ready' && file.verdict.state === 'open' && !file.closed_at && !file.fix
  const listed = got?.check && file.tests.some((t) => t.id === got.check!.test_id)
  return (
    <Sheet title="Test my theory" kind="theory">
      <p className={css.intro}>Say which part you think failed, how, and why. It is held against every reading you have kept.</p>
      <Pen hand label="Your theory" hint="I think C2 is shorted because" button={busy ? 'Checking' : 'Test it'} busy={busy} onSend={(t) => void send(t)} />
      {!said && idea && <Suggest all={[`I think ${idea}`]} onPick={(t) => void send(t)} busy={busy} />}
      <div aria-live="polite">
        {said?.problem && <p className={css.bad} role="alert">{said.problem}</p>}
        {got && (
          <div className={css.ruling} key={said!.text}>
            <p className={css.quote}>{said!.text}</p>
            <span className={css.stamp} data-state={got.state}>{STAMPS[got.state]}</span>
            {got.state === 'unread' ? <p>{got.problem || got.text}</p> : (
              <>
                <p><b>{got.label}</b>: {percent(got.p)} likely by your readings.</p>
                {got.fits.length > 0
                  ? <ul className={css.fits}>{got.fits.map((f) => <li key={f.clue_id}><Mark ok={f.agrees} /><span>{f.label}<small>{f.agrees ? 'agrees' : 'does not agree'}: you got {f.display}, the theory expects {f.expected}</small></span></li>)}</ul>
                  : <p>You have no readings yet, so nothing speaks for it or against it.</p>}
                <p><Plain text={got.text} /> <small>({writtenBy(got.source)})</small></p>
              </>
            )}
            {got.check && got.state !== 'unread' && (
              <div className={css.check}>
                <p><b>To find out: {got.check.label}</b><br />{got.check.why}</p>
                {listed && free && <button onClick={() => dispatch({ type: 'pick', testId: got.check!.test_id })}>Do this test next</button>}
                {listed && s.step !== 'ready' && <small>Keep or throw away the reading on the meter first.</small>}
              </div>
            )}
          </div>
        )}
      </div>
    </Sheet>
  )
}
