import { useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../api/client'
import { isOwn } from '../api/packs'
import type { BoardView, Broken } from '../api/types'
import { useGame } from '../case/game'
import { Close } from '../ui/bits'
import { sound } from '../ui/sound'
import { shortLink } from './tinkerLogic'
import css from './TinkerHide.module.css'

/** Seals the fault in an envelope. The link opens it as a case with nothing given away. */
export function TinkerHide({ board, broken, onClose }: { board: BoardView; broken: Broken; onClose: () => void }) {
  const { play } = useGame()
  const [words, setWords] = useState('')
  const [code, setCode] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')
  const [copied, setCopied] = useState<'no' | 'yes' | 'failed'>('no')
  const box = useRef<HTMLElement>(null)
  const own = isOwn(board.id)
  const link = code ? `${location.origin}/#play=${code}` : ''
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null
    box.current?.focus({ preventScroll: true })
    return () => { if (before?.isConnected) before.focus({ preventScroll: true }) }
  }, [])
  useEffect(() => { if (code) box.current?.querySelector<HTMLElement>('[data-first]')?.focus({ preventScroll: true }) }, [code])

  const seal = async () => {
    if (busy) return
    setBusy(true)
    setProblem('')
    try {
      const got = await api.plant(board.id, broken.part, broken.mode, words.trim())
      sound.stamp()
      setCode(got.code)
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : 'That did not work. Try again.')
    } finally {
      setBusy(false)
    }
  }
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link)
      setCopied('yes')
    } catch {
      setCopied('failed')
    }
  }
  const share = () => { navigator.share({ title: 'Second Spark', text: `I broke a ${board.name}. Can you find out how?`, url: link }).catch(() => undefined) }
  const seen = broken.symptoms.filter((q) => q.on)

  return (
    <div className={css.wrap} onPointerDown={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <section ref={box} className={css.envelope} data-sealed={code ? true : undefined} role="dialog" aria-modal="true" aria-label={own ? 'Hide this fault' : 'Hide this fault for somebody else'} tabIndex={-1}
        onKeyDown={(e) => { if (e.key === 'Escape') { e.stopPropagation(); onClose() } }}>
        <svg className={css.flap} viewBox="0 0 520 96" preserveAspectRatio="none" aria-hidden="true">
          <path d="M0 0H520L292 84q-32 11 -64 0z" fill="#c9a869" /><path d="M0 0L228 84q32 11 64 0L520 0" fill="none" stroke="#8d6f39" strokeWidth="1.500" />
        </svg>
        <svg className={css.wax} viewBox="0 0 60 60" aria-hidden="true">
          <path d="M30 3c7-2 11 4 16 6s9 6 9 13 4 9 1 16-8 7-11 12-10 6-16 5-13 1-17-5S5 41 4 34s1-10 3-16S15 11 19 7s6-3 11-4z" fill="#a82717" /><circle cx="30" cy="30" r="17" fill="#8a1c10" /><path d="M33 17l-9 15h8l-4 12 10-16h-8z" fill="#e0745f" />
        </svg>
        <Close onClick={onClose} label="Put the envelope away" />
        {!code ? (
          <form onSubmit={(e) => { e.preventDefault(); void seal() }}>
            <h2>{own ? 'Hide this fault for later' : 'Hide this fault for somebody else'}</h2>
            <p>{own
              ? 'A link cannot carry your own board to somebody else, because only this browser has it. You can still seal the fault and look for it yourself.'
              : `They get a dead ${board.name}, a meter and your words. The link does not give the answer away.`}</p>
            <label htmlFor="hide-words">What is wrong with it, in the owner’s words? <small>Optional</small></label>
            <textarea id="hide-words" rows={2} maxLength={160} value={words} placeholder={seen[0]?.label ?? 'It worked yesterday.'} onChange={(e) => setWords(e.target.value)} />
            {problem && <p className={css.problem} role="alert">{problem}</p>}
            <button className={css.main} disabled={busy}>{busy ? 'Sealing' : 'Seal it'}</button>
          </form>
        ) : (
          <div>
            <h2>{own ? 'Sealed.' : 'Sealed. Send this link.'}</h2>
            {!own && (
              <>
                <p className={css.link} title={link.length < 300 ? link : undefined}>{shortLink(link)}</p>
                <div className={css.row}>
                  <button className={css.main} data-first onClick={() => void copy()}>{copied === 'yes' ? 'Copied' : 'Copy the link'}</button>
                  {typeof navigator.share === 'function' && <button className={css.second} onClick={share}>Send it</button>}
                </div>
                <p role="status" className={copied === 'failed' ? css.problem : css.quiet}>
                  {copied === 'failed' ? 'This browser did not allow copying. Select the link below and copy it by hand.' : copied === 'yes' ? 'Paste it to anyone. It opens in their browser, no account needed.' : ''}
                </p>
                {copied === 'failed' && <textarea className={css.raw} aria-label="The whole link" readOnly rows={3} value={link} onFocus={(e) => e.target.select()} />}
              </>
            )}
            <div className={css.self}>
              <p>{own ? 'The bench clears and the board comes in dead. You find the part with the meter.' : 'Or try it yourself: the bench clears and the board comes in dead.'}</p>
              <button className={own ? css.main : css.second} data-first={own || undefined} onClick={() => void play(code, 'You hid this fault yourself. Now prove it with the meter.')}>{own ? 'Solve it yourself' : 'Try to solve it yourself'}</button>
            </div>
          </div>
        )}
      </section>
    </div>
  )
}
