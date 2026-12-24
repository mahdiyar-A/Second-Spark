import { useEffect, useId, useRef, useState, type FormEvent, type RefObject } from 'react'
import type { BoardView, Cite, Notes } from '../api/types'
import { light } from '../board/lit'
import { writtenBy } from '../partner/talk'
import { Close } from '../ui/bits'
import { still } from '../ui/motion'
import css from './Ask.module.css'
import { litOf, pieces, safeUrl, siteOf, type Focus, type Talk } from './logic'

/** An ink stamp in the text. Point at it and what it speaks about lights up on the board. */
export function Stamp({ board, cite, onFly }: { board: BoardView; cite: Cite; onFly: (cite: Cite) => void }) {
  const lit = litOf(board, cite)
  const url = safeUrl(cite.url)
  const say = `Source ${cite.n}: ${cite.label}${cite.detail ? `, ${cite.detail}` : ''}`
  if (!lit && url) return <a className={css.stamp} data-web href={url} target="_blank" rel="noreferrer noopener" title={say} aria-label={`${say}. Opens ${siteOf(url)}`}>{cite.n}</a>
  return (
    <button className={css.stamp} title={say} aria-label={`${say}. ${lit ? 'Show it on the board' : ''}`} onClick={() => onFly(cite)}
      onPointerEnter={() => light(lit)} onPointerLeave={() => light(null)} onFocus={() => light(lit)} onBlur={() => light(null)}>{cite.n}</button>
  )
}

export function Stamped({ board, text, cites, onFly }: { board: BoardView; text: string; cites: Cite[]; onFly: (cite: Cite) => void }) {
  const all = pieces(text, cites)
  // A full stop or comma stays on the line of the stamp in front of it.
  const mark = /^[.,;:)!?]+/
  return <>{all.map((q, i) => {
    if (typeof q === 'string') return i && typeof all[i - 1] !== 'string' ? q.replace(mark, '') : q
    const next = all[i + 1]
    return <span key={i} className={css.keep}><Stamp board={board} cite={q} onFly={onFly} />{typeof next === 'string' && mark.exec(next)?.[0]}</span>
  })}</>
}

/** Two or three things worth knowing about this board, pinned up when it arrives. */
export function Tips({ board, tips, onFly, onDrop }: { board: BoardView; tips: Notes; onFly: (cite: Cite) => void; onDrop: (i: number) => void }) {
  if (!tips.notes.length) return null
  return (
    <section className={css.tips} aria-label="About this board">
      {tips.notes.slice(0, 3).map((q, i) => (
        <article key={q.text}>
          <svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="11" cy="12" r="6" fill="#14212a" opacity="0.25" /><circle cx="10" cy="9" r="6" fill="#a82717" /><circle cx="8.200" cy="7" r="2" fill="#f2a795" /></svg>
          <p><Stamped board={board} text={q.text} cites={q.cites} onFly={onFly} /></p>
          <Close onClick={() => onDrop(i)} label="Take this note down" />
        </article>
      ))}
      <small>{sayAuthor(tips.source)}</small>
    </section>
  )
}

const sayAuthor = (source: string) => { const text = writtenBy(source); return text.charAt(0).toUpperCase() + text.slice(1) }

/** Questions in handwriting, answers typed on slips, in the order they were asked. */
export function Notebook({ board, pinned, talks, asking, problem, onFly, onAsk }: {
  board: BoardView; pinned: boolean; talks: Talk[]; asking: string | null; problem: string; onFly: (cite: Cite) => void; onAsk: (q: string) => void
}) {
  const end = useRef<HTMLDivElement>(null)
  const count = useRef(talks.length)
  const fresh = useRef(false)
  useEffect(() => {
    if (!asking && talks.length <= count.current) { count.current = talks.length; return }
    count.current = talks.length
    fresh.current = true
    const pages = end.current?.querySelectorAll('article')
    const [last, page] = [pages?.[pages.length - 1], end.current?.parentElement] // only the notebook page moves, never the bench behind it
    if (last && page) page.scrollTo({ top: page.scrollTop + last.getBoundingClientRect().top - page.getBoundingClientRect().top - 34, behavior: still() ? 'auto' : 'smooth' })
  }, [talks.length, asking])
  useEffect(() => { // notes that arrive after an answer are pinned above it, so bring the answer back
    const page = end.current?.parentElement
    const last = end.current?.querySelector('article:last-of-type')
    if (pinned && fresh.current && last && page && page.scrollTop < 40) page.scrollTo({ top: last.getBoundingClientRect().top - page.getBoundingClientRect().top - 34 })
  }, [pinned])
  return (
    <div ref={end} className={css.pages} aria-live="polite">
      {talks.map((t, i) => (
        <article key={t.at + i}>
          <h3>{t.part && !t.q.includes(t.part) && <span>{t.part}: </span>}{t.q}</h3>
          <Reply board={board} talk={t} onFly={onFly} onAsk={onAsk} last={i === talks.length - 1 && !asking} />
        </article>
      ))}
      {asking && <article><h3>{asking}</h3><p className={css.busy}>Looking through the board, its circuit and your readings</p></article>}
      {problem && <p className={css.problem} role="alert">{problem}</p>}
    </div>
  )
}

function Reply({ board, talk, onFly, onAsk, last }: { board: BoardView; talk: Talk; onFly: (cite: Cite) => void; onAsk: (q: string) => void; last: boolean }) {
  const { answer } = talk
  const web = answer.cites.filter((c) => safeUrl(c.url) && c.kind === 'web')
  const rest = answer.cites.filter((c) => !web.includes(c))
  return (
    <div className={css.slip} data-alarm={answer.alarm || undefined}>
      {answer.alarm && <strong className={css.alarm}><svg viewBox="0 0 24 22" aria-hidden="true"><path d="M12 1.500 23 20.500H1Z" /><path d="M12 8v6M12 16.500v1" /></svg>Safety first</strong>}
      {answer.text.split(/\n+/).filter((q) => q.trim()).map((q, i) => <p key={i}><Stamped board={board} text={q} cites={answer.cites} onFly={onFly} /></p>)}
      {answer.blocked.map((b, i) => <p key={i} className={css.struck}><s>{b.text}</s> <u>struck out</u> {b.reasons.join(' ')}</p>)}
      {rest.length > 0 && (
        <details><summary>What the numbers point to</summary>
          <ol>{rest.map((c) => <li key={c.n}><Stamp board={board} cite={c} onFly={onFly} /><span><b>{c.label}</b> {c.detail}</span></li>)}</ol>
        </details>
      )}
      {web.length > 0 && <ol className={css.web} aria-label="From the web">{web.map((c) => <li key={c.n}><b>{c.n}</b><a href={safeUrl(c.url)} target="_blank" rel="noreferrer noopener">{c.label}<small>{siteOf(c.url)}</small></a></li>)}</ol>}
      {answer.steps.length > 0 && <ul className={css.steps} aria-label="What was looked up">{answer.steps.map((q, i) => <li key={i}><svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2 6.500l3 3 5-7" /></svg>{q}</li>)}</ul>}
      <small className={css.by}>{sayAuthor(answer.source)}</small>
      {last && answer.follow.length > 0 && <Follow list={answer.follow.slice(0, 3)} onAsk={onAsk} label="Ask next" />}
    </div>
  )
}

export function Follow({ list, onAsk, label }: { list: string[]; onAsk: (q: string) => void; label: string }) {
  return <ul className={css.follow} aria-label={label}>{list.map((q) => <li key={q}><button onClick={() => onAsk(q)}>{q}</button></li>)}</ul>
}

/** The pad that is always there. It knows which part or line is in your hand. */
export function Pad({ board, about, onLoose, busy, outside, setOutside, onAsk, field }: {
  board: BoardView; about: Focus | null; onLoose: () => void; busy: boolean; outside: boolean; setOutside: (on: boolean) => void
  onAsk: (q: string) => void; field: RefObject<HTMLTextAreaElement | null>
}) {
  const [text, setText] = useState('')
  const id = useId()
  const name = about && (about.kind === 'part' ? about.id : board.nets.find((q) => q.name === about.id)?.label ?? about.id)
  const send = (e?: FormEvent) => {
    e?.preventDefault()
    if (busy || !text.trim()) return
    onAsk(text.trim())
    setText('')
  }
  return (
    <form className={css.pad} onSubmit={send} aria-label="Ask about this board">
      <div className={css.top}>
        <label htmlFor={id}>{name ? 'Ask about' : 'Ask anything about this board'}</label>
        {name && <span className={css.clip}>{name}<button type="button" onClick={onLoose} aria-label={`Ask about the whole board, not ${name}`}><svg viewBox="0 0 10 10" aria-hidden="true"><path d="M2 2l6 6M8 2L2 8" /></svg></button></span>}
      </div>
      <textarea ref={field} id={id} rows={2} maxLength={400} value={text} onChange={(e) => setText(e.target.value)}
        placeholder={name ? 'What does it do, and how do I test it?' : 'Why would the regulator get hot?'} onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() } }} />
      <div className={css.row}>
        <label className={css.web2}><input type="checkbox" checked={outside} onChange={(e) => setOutside(e.target.checked)} /><span>Also look on the web<small>{outside ? 'Part names go to an outside site' : 'Nothing leaves this bench server'}</small></span></label>
        <button disabled={busy || !text.trim()}>{busy ? 'Looking' : 'Ask'}</button>
      </div>
    </form>
  )
}
