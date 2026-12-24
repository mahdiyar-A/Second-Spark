import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import type { BoardView, CaseView, Retest, Taken, TestPoint, Value } from '../api/types'
import { useGame } from '../case/game'
import { readEntry } from '../meter/entry'
import { BoardPicture } from '../board/BoardArt'
import { litOf } from '../work/logic'
import { Close, Key, Plain, Tape } from '../ui/bits'
import css from './FixSheet.module.css'
import { Guide, PadLights, type Leaf } from './Guide'
import { useMend } from './useMend'

/** After a swap: the work card on the left, and the bad readings taken once more on the right. */
export function FixSheet() {
  const { s, dispatch, decide, retest } = useGame()
  const file = s.file!
  const fix = file.fix!
  const [busy, setBusy] = useState<string | null>(null)
  const box = useRef<HTMLDivElement>(null)
  const practice = file.mode === 'practice'
  const row = fix.rows.find((r) => r.after === null)
  const at = row ? fix.rows.indexOf(row) + 1 : 0
  const back = () => dispatch({ type: 'ending', ending: null })
  const works = fix.result === 'works'
  const off = fix.rows.filter((r) => r.ok === false && r.test_id !== 'complaint')

  // The next thing to do holds the focus, so Enter walks through the rows.
  useEffect(() => {
    const next = box.current?.querySelector<HTMLElement>('[data-next]')
    ;(next ?? box.current)?.focus({ preventScroll: true })
    box.current?.querySelector('[data-now]')?.scrollIntoView({ block: 'nearest' })
  }, [row?.test_id, fix.result])

  const take = async (id: string, value?: Value) => {
    if (busy) return
    setBusy(id)
    await retest(id, value)
    setBusy(null)
  }
  const main = row
    ? practice ? { text: busy ? 'Measuring' : row.test_id === 'complaint' ? 'Plug it in and see' : `Measure again, ${at} of ${fix.rows.length}`, run: () => void take(row.test_id) } : null
    : fix.result === 'still_bad' ? { text: 'Back to the bench', run: back }
      : { text: practice ? (works ? 'Confirm and power it up' : 'Close the case anyway') : works ? 'Close the case, it works' : 'Close the case anyway', run: () => void decide(true) }

  return (
    <div className={css.wrap}>
      <div ref={box} className={css.sheet} role="dialog" aria-modal="true" aria-label={`${fix.part} is swapped. Measure again.`} tabIndex={-1}
        onKeyDown={(e) => {
          if (e.key !== 'Enter' || (e.target as Element).closest('button, input, [tabindex="0"]') || !main) return
          e.preventDefault()
          main.run()
        }}>
        {s.board && <Card board={s.board} part={fix.part} practice={practice} file={file} />}
        <section className={css.again} aria-label="Measure again">
          <Tape at="right" />
          <Close onClick={back} label="Back to the bench" />
          <h2>{row ? 'Did it help? Only the meter can say.' : works ? 'It works again.' : fix.result === 'mixed' ? 'It runs, but something is still off.' : `It was not ${fix.part}, or not only ${fix.part}.`}</h2>
          <p className={css.lead}>
            {row ? <>{fix.part} is swapped{practice ? ' for a good one' : ''}. Take {fix.rows.length > 2 ? 'each bad reading' : fix.rows.length === 2 ? 'the bad reading' : 'a last look'} {fix.rows.length > 1 ? 'once more, then see if the complaint is gone.' : 'and see if the complaint is gone.'}</>
              : works ? `Every reading that was off is back in its healthy range with a new ${fix.part}.`
                : fix.result === 'mixed' ? `The complaint is gone, but ${off.length === 1 ? 'one reading is' : `${off.length} readings are`} still out of range. You can close the case, or go back and find out why.`
                  : practice ? `A good ${fix.part} did not cure the board. That proves the fault sits somewhere else, so the swap was not wasted: you never have to doubt that part again.`
                    : `The complaint is still there with a new ${fix.part}. Check your solder joints once more. If they are good, the fault sits somewhere else.`}
          </p>
          <ol className={css.rows}>
            {fix.rows.map((r) => <Row key={r.test_id} row={r} now={r === row} busy={busy === r.test_id} practice={practice} take={take} />)}
          </ol>
          <footer data-result={fix.result}>
            {fix.result !== 'waiting' && <Stamp result={fix.result} />}
            <div className={css.acts}>
              {main && <button data-next className={css.main} disabled={!!busy} onClick={main.run}>{main.text}<Key>Enter</Key></button>}
              {fix.result !== 'still_bad' && <button className={css.plain} onClick={back}>Back to the bench</button>}
            </div>
          </footer>
        </section>
      </div>
    </div>
  )
}

/** The same work card as on the workbench, with the board drawn on it so the pads can light up. */
function Card({ board, part, practice, file }: { board: BoardView; part: string; practice: boolean; file: CaseView }) {
  const [leaf, setLeaf] = useState<Leaf>('swap')
  const [points, setPoints] = useState<TestPoint[]>([])
  const [shown, setShown] = useState<string | null>(null)
  const [{ readings, symptoms }] = useState(() => ({
    readings: file.clues.flatMap((c): Taken[] => (typeof c.value === 'number' ? [{ id: c.test_id, value: c.value }] : c.value === null || c.value === 'OL' ? [{ id: c.test_id, value: null }] : [])),
    symptoms: file.symptoms.map((q) => q.id),
  }))
  const mend = useMend({ board, part, readings, symptoms, caseId: file.id })
  const seat = useMemo(() => {
    const at = board.parts.find((p) => p.ref === (shown ?? part))
    if (!at) return undefined
    const [w, h] = [board.width + 3.2, board.height + 3.2] // BoardPicture leaves 1.6 mm round the board
    const span = Math.max(at.bbox[2] - at.bbox[0], (at.bbox[3] - at.bbox[1]) * 2.4, 4) * 2.4
    const zoom = Math.max(1, Math.min(w / span, 7))
    const [cx, cy] = [(at.bbox[0] + at.bbox[2]) / 2 + 1.6, (at.bbox[1] + at.bbox[3]) / 2 + 1.6]
    return { '--zoom': zoom, '--cx': cx / w, '--cy': cy / h, '--ratio': h / w } as React.CSSProperties
  }, [board, part, shown])
  return (
    <div className={css.card}>
      <Guide board={board} mend={mend} part={part} number={file.number} leaf={leaf} setLeaf={setLeaf} onPoints={setPoints}
        onFly={(cite) => setShown(litOf(board, cite)?.parts[0] ?? null)} quiet={practice}
        picture={<figure className={css.close} style={seat}><div><BoardPicture board={board} mark={shown} title={`${shown ?? part} up close, with the pads of this step ringed`}><PadLights points={points} scale={0.45} /></BoardPicture></div><figcaption>{shown && shown !== part ? <button onClick={() => setShown(null)}>Back to {part}</button> : `${part} up close`}</figcaption></figure>}>
        {practice && <p className={css.note}>This board is simulated, so the bench has fitted the part for you. On a real one, this is the job.</p>}
      </Guide>
    </div>
  )
}

function Row({ row, now, busy, practice, take }: { row: Retest; now: boolean; busy: boolean; practice: boolean; take: (id: string, value?: Value) => Promise<void> }) {
  const [text, setText] = useState('')
  const [bad, setBad] = useState(false)
  const complaint = row.test_id === 'complaint'
  const done = row.after !== null
  const send = (e: FormEvent) => {
    e.preventDefault()
    const value = readEntry(text, row.unit)
    if (value === undefined) return setBad(true)
    setBad(false)
    void take(row.test_id, value)
  }
  const id = `again-${row.test_id.replace(/\W/g, '-')}`
  return (
    <li data-now={now || undefined} data-ok={row.ok ?? undefined} className={css.row}>
      <div className={css.what}>
        <h3 id={id}>{row.label}</h3>
        <p>{complaint ? <span className={css.said}>{row.how.replace(/^The complaint was: /, '')}</span> : <>Healthy: {row.healthy}</>}</p>
        {now && !practice && !complaint && <p className={css.how}><Plain text={row.how} /></p>}
        {now && !practice && <p className={css.power} data-on={row.powered || undefined}>{row.powered ? 'Board switched on for this one.' : 'Board unplugged for this one.'}</p>}
      </div>
      <dl>
        <div><dt>Was</dt><dd className={css.was}>{row.before}</dd></div>
        <div>
          <dt>Now</dt>
          <dd className={css.window} data-busy={busy || undefined}>
            {done ? <span key={row.after} className={css.flip}>{row.after}</span> : <span className={css.blank}>{busy ? '' : '?'}</span>}
          </dd>
        </div>
      </dl>
      {!done && practice && !now && <button className={css.small} disabled={busy} onClick={() => void take(row.test_id)} aria-describedby={id}>Measure again</button>}
      {!practice && now && (row.input === 'choice' ? (
        <div className={css.choices} role="group" aria-labelledby={id}>
          {row.choices.map((c, i) => <button key={c.value} data-next={i === 0 || undefined} disabled={busy} onClick={() => void take(row.test_id, c.value)}>{c.label}</button>)}
        </div>
      ) : (
        <form onSubmit={send}>
          <label htmlFor={`${id}-in`}>What does your meter show?</label>
          <span className={css.field}><input id={`${id}-in`} data-next autoComplete="off" value={text} placeholder="3.3 or OL" aria-invalid={bad} onChange={(e) => { setText(e.target.value); setBad(false) }} /><i>{row.unit}</i></span>
          <button className={css.main} disabled={busy || !text.trim()}>Write it down<Key>Enter</Key></button>
          {bad && <p role="alert">Type a number like 3.3 or 4.7k, or OL if the meter shows no path.</p>}
        </form>
      ))}
      {done && <span className="sr">{row.ok ? 'Healthy now.' : 'Still off.'}</span>}
    </li>
  )
}

function Stamp({ result }: { result: 'works' | 'mixed' | 'still_bad' }) {
  return <p className={css.stamp} data-kind={result}>{{ works: 'Repaired', mixed: 'Half way', still_bad: 'Not cured' }[result]}</p>
}
