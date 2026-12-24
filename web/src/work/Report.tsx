import { useEffect, useMemo, useRef } from 'react'
import type { BoardView } from '../api/types'
import { BoardPicture } from '../board/BoardArt'
import { percent } from '../case/reducer'
import { writtenBy } from '../partner/talk'
import { Close } from '../ui/bits'
import { face, hasBack, safeUrl, sayValue, siteOf, type Side } from './logic'
import { asPage, coverage, marksOn, type Mark } from './report'
import css from './Report.module.css'
import { download, type Bench } from './useWork'

const STATE = { ok: 'Fine', low: 'Too low', high: 'Too high' }
const list = (items: string[]) => items.join(', ')

/** Everything found out about this board, on paper. */
export function Report({ board, bench, onClose }: { board: BoardView; bench: Bench; onClose: () => void }) {
  const box = useRef<HTMLElement>(null)
  const { work, spots, checked } = bench
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null
    box.current?.focus({ preventScroll: true })
    return () => { if (before?.isConnected) before.focus({ preventScroll: true }) }
  }, [])
  const sides = useMemo(() => (['front', 'back'] as Side[]).filter((q) => q === 'front' || hasBack(board)).map((side) => {
    const { view, bare } = face(board, side)
    return { side, view, bare, marks: marksOn(board, view, side, spots, work.readings, checked) }
  }).filter((q) => q.side === 'front' || q.marks.length), [board, spots, work.readings, checked])
  const rows = work.readings.flatMap((r) => { const s = spots.find((q) => q.id === r.id); return s ? [{ ...r, s, row: checked?.rows.find((q) => q.id === r.id) }] : [] })
  const off = rows.filter((r) => r.row && r.row.state !== 'ok')
  const done = coverage(board, spots, work.readings)
  const day = new Date().toLocaleDateString([], { dateStyle: 'long' })
  const [top, ...others] = checked?.suspects ?? []
  const symptoms = board.symptoms.filter((q) => work.symptoms.includes(q.id)).map((q) => q.label)
  const last = work.fixes?.at(-1)
  const cured = last?.works && !off.length ? last : null
  const name = `repair-report-${board.id}`
  return (
    <div className={css.wrap}>
      <article ref={box} className={css.sheet} role="dialog" aria-modal="true" aria-label="Repair report" tabIndex={-1} data-print>
        <div className={css.bar} data-screen>
          <button className={css.main} onClick={() => print()}>Print it</button>
          <button className={css.side} onClick={() => { if (box.current) download(`${name}.html`, asPage(box.current, `Repair report, ${board.name}`), 'text/html') }}>Save it as a file</button>
          <Close onClick={onClose} label="Back to the workbench" />
        </div>
        <header><div><p>Repair report</p><h1>{board.name}</h1></div><p>{day}<br />{rows.length} {rows.length === 1 ? 'reading' : 'readings'}, {off.length} off</p></header>

        <div className={css.top}>
          <div className={css.art} data-two={sides.length > 1 || undefined}>
            {sides.map((q) => (
              <figure key={q.side}>
                <BoardPicture board={q.view} bare={q.bare} title={`${board.name}, ${q.side}, with the measured spots numbered`}><Marks board={board} marks={q.marks} /></BoardPicture>
                {sides.length > 1 && <figcaption>{q.side === 'front' ? 'Front' : 'Back'}</figcaption>}
              </figure>
            ))}
          </div>
          <div>
            <h2>What was wrong with it</h2>
            <p>{symptoms.length ? `${symptoms.join('. ')}.` : 'No complaint was written down.'}</p>
            <h2>{cured ? 'Cause' : 'Likely cause'}</h2>
            {cured ? (
              <>
                <p><b>{cured.title}</b>. The board works again after this repair, so this was the cause.</p>
                <p className={css.small}>The readings before and after are listed below.</p>
              </>
            ) : top ? (
              <>
                <p><b>{top.label}</b>, {percent(top.p)}, {top.word}.</p>
                {others.length > 0 && <p>Also possible: {others.map((q) => `${q.label} (${percent(q.p)})`).join('; ')}.</p>}
                <p className={css.small}>Worked out from the readings and complaints here by simulating each fault. It is an estimate until the part is swapped and the readings come back right.</p>
              </>
            ) : <p>{off.length ? 'The odd readings are on spots the fault finder cannot weigh, so no single part is named.' : 'Nothing points at a part yet.'}</p>}
            {work.notes.length > 0 && <><h2>Seen on the board</h2><ul>{work.notes.map((q) => <li key={q.part}><b>{q.part}</b>: <span className={css.hand}>{q.text}</span></li>)}</ul></>}
          </div>
        </div>

        {(work.fixes?.length ?? 0) > 0 && (
          <section className={css.fixes}>
            <h2>What was repaired</h2>
            {work.fixes!.map((f) => (
              <div key={f.at}>
                <h3>{f.title}. {f.works ? 'It works now.' : 'It did not cure the board.'}</h3>
                {f.done.length > 0 && <p>Done: {f.done.map((q) => q.charAt(0).toLowerCase() + q.slice(1)).join('; ')}.</p>}
                {f.rows.length > 0 && (
                  <table>
                    <thead><tr><th scope="col">Spot</th><th scope="col">Healthy board</th><th scope="col">Before</th><th scope="col">After</th></tr></thead>
                    <tbody>{f.rows.map((r) => <tr key={r.label}><td>{r.label}</td><td>{r.healthy}</td><td>{r.before || 'not measured'}</td><td><b>{r.after || 'not measured'}</b></td></tr>)}</tbody>
                  </table>
                )}
                <p className={css.small}>{new Date(f.at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}</p>
              </div>
            ))}
          </section>
        )}

        <h2>Readings</h2>
        {rows.length ? (
          <table>
            <thead><tr><th scope="col">No.</th><th scope="col">Spot</th><th scope="col">Healthy board</th><th scope="col">This board</th><th scope="col">Verdict</th></tr></thead>
            <tbody>
              {rows.map(({ id, value, s, row }, i) => (
                <tr key={id} data-off={(row && row.state !== 'ok') || undefined}>
                  <td>{i + 1}</td><td>{s.label}{row && row.state !== 'ok' && <small>{row.note}</small>}</td><td>{s.healthy}{!s.sure && ', a chip can move it'}</td><td><b>{sayValue(value, s.unit)}</b></td><td>{row ? STATE[row.state] : 'not checked'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <p>None were taken.</p>}

        <h2>What was checked and what was not</h2>
        <ul>
          <li>{done.done} of {done.spots} spots were measured.</li>
          {done.railsBoth.length > 0 && <li>Power lines measured for volts and for a short: {list(done.railsBoth)}.</li>}
          {done.railsHalf.length > 0 && <li>Power lines measured in part: {list(done.railsHalf)}.</li>}
          {done.railsNone.length > 0 && <li>Power lines not measured: {list(done.railsNone)}.</li>}
          {done.parts.length > 0 && <li>Parts measured directly: {list(done.parts)}.</li>}
          <li>A meter cannot show these at all: {board.limits.outside.map((q) => q.charAt(0).toLowerCase() + q.slice(1)).join('; ')}.</li>
        </ul>

        {work.questions.length > 0 && (
          <section className={css.asked}>
            <h2>Questions asked</h2>
            {work.questions.map((t, i) => (
              <div key={t.at + i}>
                <h3>{t.q}</h3>
                {t.answer.text.split(/\n+/).filter((q) => q.trim()).map((q, k) => <p key={k}>{q}</p>)}
                {t.answer.cites.length > 0 && <ol>{t.answer.cites.map((c) => <li key={c.n}>[{c.n}] {c.label}{c.detail && `, ${c.detail}`}{safeUrl(c.url) && <> <a href={c.url} target="_blank" rel="noreferrer noopener">{siteOf(c.url)}</a></>}</li>)}</ol>}
                <p className={css.small}>{writtenBy(t.answer.source).replace(/^w/, 'W')}.</p>
              </div>
            ))}
          </section>
        )}

        <footer>
          <p>Healthy values are worked out from the published design of this board. They were not measured on a real one.</p>
          <p>Board design: {board.source.author}, {board.source.licence}. {safeUrl(board.source.url) && <a href={board.source.url} target="_blank" rel="noreferrer noopener">{board.source.url}</a>} {board.source.built}</p>
          <p>Made with Second Spark.</p>
        </footer>
      </article>
    </div>
  )
}

function Marks({ board, marks }: { board: BoardView; marks: Mark[] }) {
  const u = Math.max(board.width, board.height) / 46
  return (
    <g>
      {marks.map((m) => {
        const w = Math.max(2.2, 0.9 + m.text.length * 0.82) * u
        return (
          <g key={`${m.x} ${m.y}`} transform={`translate(${m.x} ${m.y})`}>
            <circle r={0.45 * u} fill="none" stroke="#fff" strokeWidth={0.4 * u} /><circle r={0.45 * u} fill="none" stroke="#14212a" strokeWidth={0.2 * u} />
            <g transform={`translate(0 ${m.y < 3.4 * u ? 2.1 * u : -2.1 * u})`}>
              <rect x={-w / 2} y={-1.1 * u} width={w} height={2.2 * u} rx={1.1 * u} fill={m.off ? '#a82717' : '#fff'} stroke={m.off ? '#fff' : '#14212a'} strokeWidth={0.16 * u} />
              <text textAnchor="middle" y={0.52 * u} fontSize={1.45 * u} fontWeight="700" fontFamily="var(--text)" fill={m.off ? '#fff' : '#14212a'}>{m.text}</text>
            </g>
          </g>
        )
      })}
    </g>
  )
}
