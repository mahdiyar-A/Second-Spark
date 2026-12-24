/** A link can bring a question along: #board=<id>&ask=<question>. It is asked once, in plain sight. */
let waiting = /^#board=[\w-]+&ask=/.test(globalThis.location?.hash ?? '') ? new URLSearchParams(location.hash.slice(1)).get('ask')?.trim().slice(0, 400) ?? '' : ''

export const takeQuestion = () => { const q = waiting; waiting = ''; return q }
