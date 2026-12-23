let audio: AudioContext | null = null
let on = false

export function setSound(next: boolean) {
  on = next
  if (on) {
    audio ??= new AudioContext()
    void audio.resume()
  }
}

function tone(freq: number, ms: number, gain: number, type: OscillatorType, delay = 0) {
  if (!on || !audio) return
  const t = audio.currentTime + delay
  const osc = audio.createOscillator()
  const vol = audio.createGain()
  osc.type = type
  osc.frequency.value = freq
  vol.gain.setValueAtTime(gain, t)
  vol.gain.exponentialRampToValueAtTime(0.0001, t + ms / 1000)
  osc.connect(vol).connect(audio.destination)
  osc.start(t)
  osc.stop(t + ms / 1000)
}

export const sound = {
  click: () => tone(1900, 22, 0.08, 'square'),
  touch: () => tone(620, 40, 0.06, 'triangle'),
  beep: () => tone(2350, 420, 0.07, 'square'),
  print: () => { for (let i = 0; i < 7; i++) tone(260 + (i % 2) * 70, 26, 0.03, 'sawtooth', i * 0.045) },
  switchOn: () => { tone(140, 90, 0.16, 'square'); tone(1200, 20, 0.06, 'square', 0.02) },
  stamp: () => tone(85, 160, 0.3, 'triangle'),
  wake: (i: number) => tone(330 * 2 ** ((i % 12) / 12), 240, 0.035, 'sine'),
  tap: () => { tone(420, 45, 0.08, 'triangle'); tone(420, 45, 0.08, 'triangle', 0.16) },
}
