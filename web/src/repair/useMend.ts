import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, ApiError } from '../api/client'
import type { BoardView, MendPlan, Taken, ToolId } from '../api/types'
import { keepTools, loadJob, saveJob, storedTools, toggleTool, toolsToSend, type Job } from './mendLogic'

interface Ask { board: BoardView; part: string; readings: Taken[]; symptoms: string[]; caseId?: string }
const say = (e: unknown) => (e instanceof ApiError && e.status > 0 ? e.message : 'No answer came back. Check your connection and try again.')

/** The repair plan of one part. The worked out plan comes at once, better wording follows when there is a model. */
export function useMend({ board, part, readings, symptoms, caseId }: Ask) {
  const [job, setJob] = useState<Job>(() => loadJob(board.id, part, readings))
  const [tools, setTools] = useState<ToolId[] | null>(storedTools)
  const [plan, setPlan] = useState<MendPlan | null>(null)
  const [live, setLive] = useState<MendPlan | null>(null) // the same plan with what the last step means
  const [help, setHelp] = useState<MendPlan | null>(null)
  const [stuck, setStuck] = useState<string | null>(null)
  const [problem, setProblem] = useState('')
  const base = useMemo(() => ({
    part, readings: job.before.slice(-80), symptoms, tools: toolsToSend(tools), ...(caseId ? { case: caseId } : {}),
  }), [part, job.before, symptoms, tools, caseId])
  const now = useRef(job)
  useEffect(() => { now.current = job; saveJob(board.id, part, job) }, [job, board.id, part])

  useEffect(() => {
    let here = true
    const ask = (words: boolean) => api.mend(board.id, { ...base, done: now.current.done, again: now.current.again, words })
    void (async () => {
      try {
        const quick = await ask(false)
        if (!here) return
        setPlan(quick); setLive(quick); setProblem('')
        const better = await ask(true)
        if (here) setPlan(better)
      } catch (e) { if (here) setProblem(say(e)) }
    })()
    return () => { here = false }
  }, [board.id, base])

  const { done, again } = job
  const loaded = plan !== null
  useEffect(() => {
    if (!loaded) return
    let here = true
    api.mend(board.id, { ...base, done, again, words: false }).then((got) => { if (here) setLive(got) }, () => undefined)
    return () => { here = false }
  }, [board.id, base, done, again, loaded])

  const tick = useCallback((id: string, on: boolean) => { setHelp(null); setJob((j) => ({ ...j, done: on ? [...new Set([...j.done, id])] : j.done.filter((q) => q !== id) })) }, [])
  const retake = useCallback((id: string, value: number | null) => setJob((j) => ({ ...j, again: [...j.again.filter((q) => q.id !== id), { id, value }] })), [])
  const tool = useCallback((id: ToolId) => setTools((old) => { const next = toggleTool(old, id); keepTools(next); return next }), [])
  const unstick = async (text: string) => {
    setStuck(text); setProblem('')
    try { setHelp(await api.mend(board.id, { ...base, done, again, stuck: text })) }
    catch (e) { setProblem(say(e)) }
    finally { setStuck(null) }
  }
  return { plan, live: live ?? plan, help, stuck, problem, job, tools, tick, retake, tool, unstick }
}
export type Mend = ReturnType<typeof useMend>
