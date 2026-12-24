import { useMemo, useState } from 'react'
import type { BoardView, Cite, TestPoint } from '../api/types'
import { Guide, type Leaf } from '../repair/Guide'
import css from '../repair/Guide.module.css'
import { dropJob, type Mended } from '../repair/mendLogic'
import { useMend } from '../repair/useMend'
import { sayValue } from './logic'
import type { Bench } from './useWork'

interface Props { board: BoardView; bench: Bench; part: string; onFly: (cite: Cite) => void; onPoints: (points: TestPoint[]) => void; onNext: (part: string) => void; onClose: () => void }

/** The work card beside the board. Readings taken after the repair land on the readings slip, and the outcome in the report. */
export function MendPanel({ board, bench, part, onFly, onPoints, onNext, onClose }: Props) {
  // The plan is made from what was measured before the repair, so it does not change under the iron.
  const [readings] = useState(bench.work.readings)
  const [symptoms] = useState(bench.work.symptoms)
  const mend = useMend({ board, part, readings, symptoms })
  const [leaf, setLeaf] = useState<Leaf>(mend.job.done.length || mend.job.again.length ? 'swap' : 'before')
  const [ended, setEnded] = useState<boolean | null>(null)
  const next = useMemo(() => mend.live?.if_not.parts[0]?.part, [mend.live])

  const end = (works: boolean) => {
    const { plan, job } = mend
    if (!plan) return
    const fix: Mended = {
      part, title: plan.title, works, at: new Date().toISOString(), done: plan.steps.filter((s) => job.done.includes(s.id)).map((s) => s.text),
      rows: plan.after.filter((a) => a.was || job.again.some((r) => r.id === a.id)).map((a) => {
        const mine = job.again.find((r) => r.id === a.id)
        return { label: a.label, healthy: a.healthy, before: a.was, after: mine ? sayValue(mine.value, a.unit) : '' }
      }),
    }
    bench.mended(fix)
    dropJob(board.id, part)
    setEnded(works)
  }

  if (ended !== null) {
    return (
      <section className={css.board} aria-label={`${part}, the outcome`}>
        <div className={css.card}>
          <p className={css.no}><span>Work card</span><b>{part}</b></p>
          <div className={css.page} role="status">
            <p className={css.stamp} data-works={ended || undefined}>{ended ? 'Mended' : 'Not cured'}</p>
            <h3>{ended ? 'It works again.' : `It was not ${part}, or not only ${part}.`}</h3>
            <p>{ended ? 'The repair is in the report, with the readings before and after. Print it and keep it with the board.'
              : `The swap is in the report. Check the new joints of ${part} once more. If they are good, ${next ? `${next} fits best now.` : 'take the next reading and see where it points.'}`}</p>
          </div>
          <footer><div className={css.acts}>
            {!ended && next && <button className={css.main} onClick={() => onNext(next)}>Look at {next}</button>}
            <button className={ended || !next ? css.main : css.side} onClick={onClose}>{ended ? 'Back to the bench' : 'Keep measuring'}</button>
          </div></footer>
        </div>
      </section>
    )
  }
  return <Guide board={board} mend={mend} part={part} leaf={leaf} setLeaf={setLeaf} onFly={onFly} onPoints={onPoints} onClose={onClose} onReading={bench.measure} onEnd={end} />
}
