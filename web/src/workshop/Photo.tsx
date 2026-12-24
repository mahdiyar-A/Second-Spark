import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../api/client'
import type { PhotoRead } from '../api/types'
import { BoardPicture } from '../board/BoardArt'
import { useGame } from '../case/game'
import desk from '../hall/Desk.module.css'
import { Tape } from '../ui/bits'
import { still } from '../ui/motion'
import { sound } from '../ui/sound'
import { draftFrom, shrink } from './photo'
import css from './Photo.module.css'
import type { Draft } from './sketch'

/** An AI reads the print on a board. It finds the board in the drawer, or its markings start the map. */
export function Photo({ file, onAgain, onSketch, onBack }: { file: Blob; onAgain: (file: Blob) => void; onSketch: (draft: Draft) => void; onBack: () => void }) {
  const { work, s, dispatch } = useGame()
  const [picture, setPicture] = useState('')
  const [got, setGot] = useState<PhotoRead | null>(null)
  const [problem, setProblem] = useState('')
  const [turn, setTurn] = useState(0)
  const head = useRef<HTMLHeadingElement>(null)
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => {
    let here = true
    void (async () => {
      setGot(null)
      setProblem('')
      try {
        const small = await shrink(file)
        if (!here) return
        setPicture(small)
        const read = await api.readPhoto(small)
        if (!here) return
        sound.print()
        setGot(read)
        read.matches.forEach((m) => void api.board(m.id).then((view) => dispatch({ type: 'view', view }), () => undefined))
      } catch (error) {
        if (here) setProblem(error instanceof ApiError || error instanceof Error ? error.message : 'That did not work. Try once more.')
      }
    })()
    return () => { here = false }
  }, [file, turn, dispatch])
  useEffect(() => {
    if (!got) return
    head.current?.focus({ preventScroll: true })
    if (innerWidth <= 960) head.current?.scrollIntoView({ block: 'center', behavior: still() ? 'auto' : 'smooth' })
  }, [got])
  const again = useCallback(() => input.current?.click(), [])
  const seen = got?.seen
  const prints = seen ? [...seen.chips.map((c) => c.marking), ...seen.prints.filter((p) => !seen.chips.some((c) => c.marking === p))].slice(0, 9) : []
  const [first, ...rest] = got?.matches ?? []
  return (
    <div className={css.table}>
      <figure className={css.print} data-busy={(!got && !problem) || undefined}>
        <Tape at="top" />
        <div className={css.shot}>{picture && <img src={picture} alt="Your photo" />}<i className={css.beam} aria-hidden="true" /></div>
        <figcaption>
          {!got ? (problem ? 'Your photo' : 'Reading the print on the chips') : prints.length ? <><b>Read from your photo</b><ul>{prints.map((p) => <li key={p}>{p}</li>)}</ul></> : 'No marking could be read.'}
        </figcaption>
      </figure>
      <section className={`${desk.paper} ${css.slip}`} aria-busy={!got && !problem}>
        <Tape at="right" />
        {!got && !problem && <><h2>Looking at your board</h2><p>An AI reads what is printed on it. This takes a few seconds.</p><ul className={css.wait} aria-hidden="true"><li /><li /><li /></ul></>}
        {problem && (
          <>
            <h2>The photo could not be read</h2>
            <p role="alert">{problem}</p>
            <div className={css.row}><button className={desk.go} onClick={() => setTurn(turn + 1)}>Try again</button><button className={desk.plain} onClick={again}>Use another photo</button><button className={desk.link} onClick={onBack}>Back</button></div>
          </>
        )}
        {got && (
          <>
            <h2 ref={head} tabIndex={-1}>{first ? (rest.length ? 'It looks like one of these.' : `This looks like the ${first.name}.`) : prints.length ? 'It is not in the drawer, but this is a start.' : 'The photo is not sharp enough to read.'}</h2>
            {first && (
              <ul className={css.found}>
                {got.matches.map((m) => (
                  <li key={m.id}>
                    <button onClick={() => void work(m.id)}>
                      <span>{s.views[m.id] && <BoardPicture board={s.views[m.id]} />}</span><b>{m.name}</b><small>{m.why}</small><em>Open it</em>
                    </button>
                  </li>
                ))}
              </ul>
            )}
            {!!seen?.marks.length && (
              <div className={css.marks}><h3>Look closer here</h3><ul>{seen.marks.map((m, i) => <li key={i}>{m.what}{m.where ? `, ${m.where}` : ''}</li>)}</ul><p>A photo can mislead. Check with a magnifier.</p></div>
            )}
            <p>{first ? 'Not one of them? The markings can start a map of your own board.' : prints.length ? 'The markings go into a map of your board. You fill in the rest and correct what was misread.' : 'Take it from straight above, in bright light, close enough to read the biggest chip.'}</p>
            <div className={css.row}>
              {prints.length > 0 && <button className={first ? desk.plain : desk.go} onClick={() => onSketch(draftFrom(got))}>Start a map with these</button>}
              <button className={prints.length ? desk.link : desk.go} onClick={again}>Use another photo</button>
              <button className={desk.link} onClick={onBack}>Back</button>
            </div>
            <p className={css.by}>Read by {got.source}. A photo shows what is on a board, not what is joined to what, so compare the markings before you trust a match.</p>
          </>
        )}
      </section>
      <input ref={input} type="file" accept="image/*" hidden aria-label="Photo of your board" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) onAgain(f) }} />
      <p className="sr" role="status">{got ? 'The photo was read.' : problem ? '' : 'Reading the photo'}</p>
    </div>
  )
}
