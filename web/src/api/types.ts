export type Mask = 'green' | 'blue' | 'black'
export type Side = 'front' | 'back' | 'both'
export type PartKind =
  | 'resistor' | 'capacitor' | 'led' | 'regulator' | 'chip'
  | 'connector' | 'switch' | 'crystal' | 'ferrite' | 'other'
export type TestType = 'voltage' | 'resistance' | 'continuity' | 'diode' | 'visual' | 'heat' | 'lift'
export type Mode = 'practice' | 'repair'
export type Lead = 'red' | 'black'
export type Value = number | string | null

export interface BoardCard {
  id: string; name: string; blurb: string; difficulty: 1 | 2 | 3
  parts: number; nets: number; mask: Mask; minutes: number
}
export interface Pad {
  number: string; net: string | null; x: number; y: number; w: number; h: number
  angle: number; shape: string; side: Side
}
export interface Part {
  ref: string; kind: PartKind; value: string; x: number; y: number; side: Side
  bbox: [number, number, number, number]; job: string; pads: Pad[]
}
export interface Track { x1: number; y1: number; x2: number; y2: number; w: number; side: Side; net: string | null }
export interface Net { name: string; label: string; role: 'power' | 'ground' | 'signal'; pads: number }
export interface Symptom { id: string; label: string }
export interface BoardView {
  id: string; name: string; blurb: string; width: number; height: number; mask: Mask
  outline: [number, number][][]; tracks: Track[]; vias: [number, number, number][]
  parts: Part[]; nets: Net[]; symptoms: Symptom[]
  source: { url: string; author: string; licence: string; built: string }
  limits: { checks: string[]; outside: string[] }
}
export interface Move { part: string | null; before: number; after: number }
export interface Clue {
  id: string; test_id: string; type: TestType; label: string; value: Value; unit: string
  display: string; healthy: string; ok: boolean; at: string; moves: Move[]
}
export interface Evidence { clue_id: string; label: string; display: string; expected: string; bits: number }
export type Word = 'almost certain' | 'likely' | 'possible' | 'unlikely' | 'cleared'
export interface Suspect {
  part: string | null; kind: PartKind; value: string; job: string; p: number; word: Word
  modes: { mode: string; label: string; p: number }[]; evidence: Evidence[]
}
export interface TestPoint { part: string; pad: string; net: string | null; x: number; y: number; lead: Lead }
export interface Test {
  id: string; type: TestType; label: string; how: string; powered: boolean; cost: number; gain: number
  unit: string; points: TestPoint[]; input: 'number' | 'choice'; choices: { value: string; label: string }[]
  healthy: string; why: string; predictions: { label: string; display: string }[]
}
export interface Coach { text: string; source: string; blocked: { text: string; reasons: string[] }[] }
export interface Verdict {
  state: 'open' | 'solved' | 'not_solved'; part: string | null; mode: string | null
  label: string; p: number; reason: string; remaining: string[]
}
export interface Outcome {
  accepted: boolean; correct: boolean | null; truth: { part: string; mode: string; label: string } | null
  lesson: string; tests_used: number; planner_tests: number | null
}
export interface CaseView {
  id: string; number: string; board: string; mode: Mode; simulated: boolean
  opened_at: string; closed_at: string | null; complaint: string; symptoms: Symptom[]
  clues: Clue[]; suspects: Suspect[]; next: Test[]; tests: Test[]; verdict: Verdict; coach: Coach
  safety: { confirmed: boolean; warnings: string[] }; outcome: Outcome | null
}
export interface ClosedCase {
  id: string; board: string; board_name: string; mode: Mode; simulated: boolean
  label: string; part: string | null; tests: number; closed_at: string
}
export interface Reading { test_id: string; value: Value; unit: string; display: string }
export type Parsed =
  | { ok: true; test_id: string; value: Value; unit: string; label: string; display: string; source: string }
  | { ok: false; problem: string }
export interface Challenge { blocked: boolean; violations: { span: string; rule: string; reason: string }[] }
export interface NewCase { board: string; mode: Mode; symptoms?: string[]; text?: string }
