export type Mask = 'green' | 'blue' | 'black'
export type Side = 'front' | 'back' | 'both' | 'inner'
export type PartKind =
  | 'resistor' | 'capacitor' | 'led' | 'regulator' | 'chip'
  | 'connector' | 'switch' | 'crystal' | 'ferrite' | 'diode' | 'fuse' | 'other'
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
  fix: Fix | null; planted: boolean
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
export interface NewCase { board: string; mode: Mode; symptoms?: string[]; text?: string; readings?: { test_id: string; value: Value }[] }

/* Swapping a part and measuring again */
export interface WorkCard { part: string; action: string; spare: string; tools: string[]; steps: string[]; caution: string }
export interface Retest {
  test_id: string; label: string; how: string; unit: string; before: string; after: string | null; healthy: string
  ok: boolean | null; input: 'number' | 'choice'; choices: { value: string; label: string }[]
  powered: boolean; points: TestPoint[]; type: TestType
}
export interface Fix { part: string; card: WorkCard; rows: Retest[]; result: 'waiting' | 'works' | 'mixed' | 'still_bad' }

/* Breaking a board on purpose */
export interface Breakable { part: string; kind: PartKind; modes: { mode: string; label: string }[] }
export interface BrokenReading {
  test_id: string; type: TestType; label: string; healthy: string; before: string; after: string
  ok: boolean; changed: boolean; points: TestPoint[]
}
export interface Broken {
  part: string; mode: string; label: string; symptoms: { id: string; label: string; on: boolean }[]
  readings: BrokenReading[]; nets: { net: string; label: string; before: number; after: number }[]
  amps: { before: number; after: number }; lights: { part: string; before: boolean; after: boolean }[]; lesson: string
}

/* A board of one's own. The browser keeps the pack; the server only borrows it. */
export interface Feeder { ref: string; into: string; out: string; volts: number }
export interface BoardPlan {
  ground: string; part: string; net: string; volts: number; regulators: Feeder[]; jobs: Record<string, string>; name: string
  values?: Record<string, string>; labels?: Record<string, string>; healthy?: Record<string, [number, number | null]>; about?: Record<string, string>
}
/** A value on a board that is worth a second look. */
export interface Doubt { kind: 'part' | 'net'; id: string; title: string; reason: string }
/** What somebody can see on a board they have no file for. Line 0 is the input, 1 the first regulator. */
export interface Seen {
  name: string; plug: string; volts: number; fuse: boolean
  regulators: { marking: string; into: number; out: number }[]; chips: { name: string; line: number }[]; lights: { name: string; line: number }[]
}
/** What an AI could read on a photo of a board. `marks` are places that look damaged. */
export interface PhotoRead {
  seen: { name: string; prints: string[]; chips: { marking: string; is: 'chip' | 'regulator' }[]; plug: string; colour: string; lights: number; marks: { what: string; where: string }[] }
  matches: { id: string; name: string; why: string }[]
  draft: { name: string; plug: string; makers: { marking: string; into: number; out: number | null }[]; chips: string[]; lights: number }
  source: string
}
/** Somebody's own words, as signs and readings for them to confirm. */
export interface Heard { signs: { id: string; label: string }[]; readings: { id: string; label: string; value: number | null; display: string }[]; about: string; source: string }
export interface Pack { board: Record<string, unknown>; plan: BoardPlan }
export interface BoardRead extends Pack { view: BoardView; notes: string[]; source: string; chips: string[]; kind?: string; doubts?: Doubt[] }
/** `first` is the plan before the person corrected anything, so that every correction can be undone. */
export interface OwnBoard { pack: Pack; view: BoardView; card: BoardCard; first?: BoardPlan }
export interface BoardBuilt extends OwnBoard { suspects: number; tests: number }

/* Two boards side by side. null is OL. */
export type PairKind = 'diode' | 'ohms' | 'volts'
export interface Pair { name: string; kind: PairKind; good: number | null; bad: number | null }
export interface PairRow { name: string; kind: PairKind; state: 'short' | 'open' | 'missing' | 'low' | 'high' | 'same'; note: string }
export interface Compared { rows: PairRow[]; headline: string; next: string[] }

/* Talking things over */
export interface Interview { case: CaseView; text: string; source: string; symptom: string | null; clue: boolean; blocked: Coach['blocked'] }
export interface Theory {
  part: string | null; mode: string | null; label: string; p: number; state: 'fits' | 'shaky' | 'contradicted' | 'unread'; problem: string
  fits: { clue_id: string; label: string; display: string; expected: string; agrees: boolean }[]
  check: { test_id: string; label: string; why: string } | null; text: string; source: string
}
export interface Debrief {
  steps: { clue_id: string; label: string; gain: number; best: string; best_gain: number; grade: 'sharp' | 'fine' | 'slow' }[]
  text: string; source: string
}

/* The library shelf */
export interface ShelfBoard {
  id: string; name: string; maker: string; kind: string; chip: string; blurb: string; mask: Mask
  parts: number; nets: number; width: number; height: number; volts: number; rails: number[]
  licence: string; url: string; checked: 'hand' | 'auto'; suspects: number
  art: { outline: [number, number][][]; parts: [number, number, number, number, PartKind][] }
}
export interface Found { matches: { id: string; why: string }[]; text: string; source: string }

/* The workbench: what every spot should read, and what somebody's own readings say. A null value is OL. */
export interface Spot {
  id: string; type: TestType; label: string; how: string; powered: boolean; unit: string
  net: string | null; part: string | null; value: number | null; display: string
  low: number | null; high: number | null; healthy: string; why: string
  sure: boolean // false where a chip can also drive the line
  weighs: boolean // the fault finder can use it
  points: TestPoint[]
}
export interface Taken { id: string; value: number | null }
export interface CheckedRow { id: string; label: string; state: 'ok' | 'low' | 'high'; display: string; healthy: string; note: string; weighed: boolean }
export interface Checked {
  rows: CheckedRow[]; off: number; headline: string
  suspects: { part: string | null; kind: PartKind; value: string; p: number; word: Word; label: string }[]
  next: { id: string; label: string } | null
}

/* Questions about one board. The text carries [1] marks that point into `cites`. */
export interface Cite {
  n: number; kind: 'part' | 'line' | 'spot' | 'reading' | 'simulation' | 'board' | 'web'
  label: string; detail: string; url: string; parts: string[]; nets: string[]
}
export interface Asked { q: string; a: string }
export interface Question { question: string; history?: Asked[]; readings?: Taken[]; symptoms?: string[]; part?: string | null; net?: string | null; outside?: boolean }
export interface Answer {
  text: string; source: string; cites: Cite[]; steps: string[]; follow: string[]
  blocked: Coach['blocked']
  alarm?: boolean // a fixed warning about something dangerous
}
/* Mending one part. Texts carry [1] marks that point into `cites`. */
export type ToolId = 'iron' | 'hot_air' | 'tweezers' | 'braid' | 'multimeter' | 'bench_supply'
export interface MendAsk {
  part: string; mode?: string; readings?: Taken[]; symptoms?: string[]; tools?: (ToolId | 'none')[]; done?: string[]; again?: Taken[]; stuck?: string; case?: string; words?: boolean
}
export interface MendStep { id: string; text: string; detail: string; points: TestPoint[]; caution: string; needs: ToolId[]; missing: ToolId[]; then: string }
export interface MendAfter {
  id: string; type: Test['type']; label: string; how: string; powered: boolean; unit: string; net: string | null; part: string | null; points: TestPoint[]; healthy: string; why: string; was: string
}
export interface MendPlan {
  part: string; mode: string; way: string; title: string; why: string; sure: { word: string; percent: number }
  before: { text: string; spot: string | null; points: TestPoint[] }
  order: { value: string; package: string; rating: string; polarity: string; swaps: string[]; text: string; note: string }
  steps: MendStep[]; after: MendAfter[]; if_not: { text: string; parts: { part: string; p: number }[] }
  power_off: string; lacking: { text: string; tools: ToolId[] } | null
  now: { text: string; step: string | null; state: 'go' | 'good' | 'bad' }
  help: { text: string; kind: string; points: TestPoint[] } | null
  blocked: Coach['blocked']; cites: Cite[]; source: string
}
export interface Notes { notes: { text: string; cites: Cite[] }[]; source: string }
