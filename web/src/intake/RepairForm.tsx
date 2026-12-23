import { useState, type FormEvent } from 'react'
import { useGame } from '../case/game'
import { BoardPicture } from '../board/BoardArt'
import { Tape } from '../ui/bits'
import css from './RepairForm.module.css'

/** A blank job ticket for a board the player really has. */
export function RepairForm() {
  const { s, open } = useGame()
  const [id, setId] = useState(s.boards[0]?.id ?? '')
  const [ticked, setTicked] = useState<string[]>([])
  const [text, setText] = useState('')
  const [problem, setProblem] = useState('')
  const board = s.views[id]
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!ticked.length && !text.trim()) return setProblem('Tick what is wrong, or describe it, so there is somewhere to start.')
    setProblem('')
    void open({ board: id, mode: 'repair', symptoms: ticked, text: text.trim() || undefined }, null)
  }
  return (
    <form className={css.form} onSubmit={submit}>
      <Tape at="left" /><Tape at="right" />
      <fieldset className={css.pick}>
        <legend>Your board</legend>
        {s.boards.map((b) => (
          <label key={b.id}>
            <input type="radio" name="board" checked={id === b.id} onChange={() => { setId(b.id); setTicked([]) }} />
            <span className={css.pic}>{s.views[b.id] && <BoardPicture board={s.views[b.id]} />}</span>
            <span>{b.name}</span>
          </label>
        ))}
      </fieldset>
      <div className={css.rest}>
        <fieldset className={css.signs}>
          <legend>What is wrong with it?</legend>
          {board?.symptoms.map((q) => (
            <label key={q.id}><input type="checkbox" checked={ticked.includes(q.id)} onChange={(e) => setTicked(e.target.checked ? [...ticked, q.id] : ticked.filter((x) => x !== q.id))} />{q.label}</label>
          ))}
        </fieldset>
        <label className={css.say}>Anything else you noticed
          <textarea rows={2} maxLength={400} value={text} onChange={(e) => setText(e.target.value)} placeholder="It worked until I dropped it" />
        </label>
        {problem && <p role="alert" className={css.bad}>{problem}</p>}
        <button className={css.go} disabled={!board || s.opening}>{s.opening ? 'Opening the case' : 'Open the case'}</button>
      </div>
      <p className={css.data}>
        Only work on boards fed by USB or a low-voltage supply, never mains. Your notes and readings can only be opened with this case's private link, and never join the closed cases drawer.
        Unfinished cases are deleted after about two days. If a language model is switched on, your words are sent to it to be read.
      </p>
    </form>
  )
}
