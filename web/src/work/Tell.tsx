import { useId, useState, type FormEvent } from 'react'
import { api, ApiError } from '../api/client'
import type { BoardView, Heard } from '../api/types'
import css from './Tell.module.css'
import type { Bench } from './useWork'

/** Say what happened in plain words. What was understood comes back as slips, and only the ones left ticked count. */
export function Tell({ board, bench, onDone }: { board: BoardView; bench: Bench; onDone: () => void }) {
  const { work, tick, measure } = bench
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [heard, setHeard] = useState<Heard | null>(null)
  const [off, setOff] = useState<string[]>([])
  const [problem, setProblem] = useState('')
  const id = useId()
  const send = async () => {
    if (busy) return
    if (text.trim().length < 4) return setProblem('Say a little more, like “it got hot, and now no light comes on”.')
    setBusy(true)
    setProblem('')
    try {
      const got = await api.listen(board.id, text.trim())
      setHeard(got)
      setOff([])
      if (!got.signs.length && !got.readings.length) setProblem('No sign or reading could be made out. Tick what fits below, or say it another way.')
    } catch (error) { setProblem(error instanceof ApiError ? error.message : 'That did not work. Try once more.') } finally { setBusy(false) }
  }
  const submit = (e: FormEvent) => { e.preventDefault(); void send() }
  const flip = (key: string) => setOff(off.includes(key) ? off.filter((k) => k !== key) : [...off, key])
  const take = () => {
    if (!heard) return
    heard.signs.forEach((s) => { if (!off.includes(s.id) && !work.symptoms.includes(s.id)) tick(s.id) })
    heard.readings.forEach((r) => { if (!off.includes(r.id)) measure(r.id, r.value) })
    setHeard(null)
    setText('')
    onDone()
  }
  const found = heard ? [...heard.signs.map((s) => ({ key: s.id, label: s.label, value: '' })), ...heard.readings.map((r) => ({ key: r.id, label: r.label, value: r.display }))] : []
  const left = found.filter((f) => !off.includes(f.key)).length
  return (
    <div className={css.tell}>
      <form onSubmit={submit}>
        <label htmlFor={id}>Say it in your own words</label>
        <textarea id={id} rows={2} maxLength={600} value={text} placeholder="I dropped it. No light now, and 3.3 V only reads 0.4 V" onChange={(e) => { setText(e.target.value); setProblem('') }}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void send() } }} />
        {!found.length && <button disabled={busy}>{busy ? 'Listening' : 'Note it down'}</button>}
      </form>
      {problem && <p role="alert">{problem}</p>}
      {found.length > 0 && (
        <div className={css.heard} role="group" aria-label="What was understood">
          <b>Is this right?</b>
          <ul>{found.map((f) => <li key={f.key}><label><input type="checkbox" checked={!off.includes(f.key)} onChange={() => flip(f.key)} /><span>{f.label}</span>{f.value && <em>{f.value}</em>}</label></li>)}</ul>
          <div><button type="button" disabled={!left} onClick={take}>{left === 1 ? 'Put it down' : `Put these ${left || ''} down`}</button><button type="button" onClick={() => { setHeard(null) }}>Say it again</button></div>
        </div>
      )}
      <span className="sr" role="status">{busy ? 'Listening' : found.length ? `${found.length} things understood` : ''}</span>
    </div>
  )
}
