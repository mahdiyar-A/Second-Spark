import { useState, type FormEvent } from 'react'
import { useGame } from '../case/game'
import { Tape } from '../ui/bits'
import desk from '../hall/Desk.module.css'
import css from './OrderSlip.module.css'

const IDEAS = ['a short on an Uno', 'an easy dead light', 'a hard one on an ESP32']

/** Describe a case in one line and get one like it. */
export function OrderSlip() {
  const { s, order } = useGame()
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!text.trim() || busy) return
    setBusy(true)
    void order(text.trim()).finally(() => setBusy(false))
  }
  return (
    <form className={`${desk.paper} ${css.slip}`} onSubmit={submit}>
      <Tape at="right" />
      <label htmlFor="order">Or order a case in your own words</label>
      <div className={css.line}>
        <input id="order" value={text} maxLength={300} onChange={(e) => setText(e.target.value)} placeholder="something tricky with a short" autoComplete="off" />
        <button className={desk.plain} disabled={!text.trim() || busy || s.opening}>{busy ? 'Looking for one' : 'Order it'}</button>
      </div>
      <p className={css.ideas}><span>Try</span>{IDEAS.map((idea) => <button key={idea} type="button" onClick={() => setText(idea)}>{idea}</button>)}</p>
    </form>
  )
}
