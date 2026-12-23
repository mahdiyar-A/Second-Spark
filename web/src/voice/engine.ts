import { useSyncExternalStore } from 'react'
import { aloud } from './words'

/** The parts of the browser's speech recogniser that are used here. Not every browser has one. */
interface Recogniser {
  lang: string; continuous: boolean; interimResults: boolean
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null
  onerror: ((e: { error: string }) => void) | null
  onend: (() => void) | null
  start(): void; abort(): void
}
const Maker = () => {
  const w = window as unknown as Record<string, (new () => Recogniser) | undefined>
  return w.SpeechRecognition ?? w.webkitSpeechRecognition
}

export interface Voice { on: boolean; phase: 'speaking' | 'listening' | 'thinking' | 'idle'; heard: string; deaf: string }
const off: Voice = { on: false, phase: 'idle', heard: '', deaf: '' }
let now = off
const listeners = new Set<() => void>()
const set = (next: Partial<Voice>) => { now = { ...now, ...next }; listeners.forEach((fn) => fn()) }
const subscribe = (fn: () => void) => { listeners.add(fn); return () => { listeners.delete(fn) } }
export const useVoice = () => useSyncExternalStore(subscribe, () => now)

let ear: Recogniser | null = null
let onHeard: (text: string) => void = () => undefined
let turn = 0 // the newest thing said; anything older that ends late is ignored
let missed = 0

const DEAF: Record<string, string> = {
  'not-allowed': 'The microphone is not allowed, so this only reads aloud',
  'service-not-allowed': 'This browser does not allow listening, so this only reads aloud',
  'audio-capture': 'No microphone was found, so this only reads aloud',
  network: 'Listening needs a connection, so this only reads aloud',
}

function hush() {
  const old = ear
  ear = null
  if (old) { old.onend = old.onresult = old.onerror = null; old.abort() }
}

function listen() {
  const Made = Maker()
  if (!now.on || now.deaf || ear || !Made) return set({ phase: 'idle' })
  const mine = new Made()
  ear = mine
  mine.lang = 'en-US'
  mine.continuous = mine.interimResults = false
  mine.onresult = (e) => {
    const text = e.results[e.results.length - 1]?.[0]?.transcript.trim()
    if (!text) return
    missed = 0
    set({ heard: text })
    onHeard(text)
  }
  mine.onerror = ({ error }) => {
    if (error === 'network' && ++missed < 3) return
    if (DEAF[error]) set({ deaf: DEAF[error], phase: 'idle' })
  }
  mine.onend = () => {
    if (ear === mine) ear = null
    if (now.on && now.phase === 'listening') setTimeout(() => { if (now.phase === 'listening') listen() }, 300)
  }
  set({ phase: 'listening' })
  try { mine.start() } catch { ear = null }
}

/** Reads a sentence aloud. The microphone is shut while it talks, so it never hears itself. */
export function say(text: string) {
  if (!now.on || !text) return
  const mine = ++turn
  hush()
  set({ phase: 'speaking' })
  const words = aloud(text)
  const done = () => {
    if (mine !== turn) return
    turn++
    clearTimeout(late)
    setTimeout(() => { if (now.on && now.phase === 'speaking') listen() }, 250)
  }
  // Some browsers never report the end of a sentence.
  const late = setTimeout(done, 3000 + words.length * 95)
  speechSynthesis.cancel()
  const voice = new SpeechSynthesisUtterance(words)
  voice.lang = 'en-US'
  voice.onend = voice.onerror = done
  speechSynthesis.speak(voice)
}

export const think = () => { hush(); set({ phase: 'thinking' }) }
export const canListen = () => !!Maker()
export const canSpeak = () => 'speechSynthesis' in window

export function begin(heard: (text: string) => void) {
  onHeard = heard
  missed = 0
  set({ on: true, phase: 'idle', heard: '', deaf: canListen() ? '' : 'This browser cannot listen, so this only reads aloud' })
}
export function end() {
  turn++
  set(off)
  hush()
  if (canSpeak()) speechSynthesis.cancel()
}
