export interface Demo { id: string; name: string; size: string; shows: string }

/** Each demo is there to show one thing the others do not. */
export const DEMOS: Demo[] = [
  { id: 'usbc-power', name: 'USB-C power board', size: '8 parts, about 2 minutes', shows: 'the whole way of working, on a board small enough to see at a glance. Measure, keep the reading, and watch the list of causes shrink.' },
  { id: 'arduino-uno', name: 'Uno-style board', size: '38 parts, about 5 minutes', shows: 'how to follow the power. It goes from USB through a fuse, a diode and a regulator, and one good reading clears many parts at once.' },
  { id: 'esp32-dev', name: 'ESP32 WiFi board', size: '29 parts, about 4 minutes', shows: 'why a light proves little. Its power light runs from 5 V, so it can shine while the 3.3 V side is dead.' },
]
