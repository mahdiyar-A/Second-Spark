/** A small keep-safe in this browser. If storage is blocked, everything still works until the page is closed. */
export type Drawer = 'boards' | 'versions'

let opened: Promise<IDBDatabase | null> | null = null

function database(): Promise<IDBDatabase | null> {
  opened ??= new Promise((done) => {
    try {
      const ask = indexedDB.open('second-spark', 1)
      ask.onupgradeneeded = () => {
        ask.result.createObjectStore('boards')
        ask.result.createObjectStore('versions')
      }
      ask.onsuccess = () => done(ask.result)
      ask.onerror = ask.onblocked = () => done(null)
    } catch {
      done(null)
    }
  })
  return opened
}

async function run<T>(drawer: Drawer, mode: IDBTransactionMode, work: (store: IDBObjectStore) => IDBRequest<T>): Promise<T | undefined> {
  const db = await database()
  if (!db) return undefined
  return new Promise((done) => {
    try {
      const ask = work(db.transaction(drawer, mode).objectStore(drawer))
      ask.onsuccess = () => done(ask.result)
      ask.onerror = () => done(undefined)
    } catch {
      done(undefined)
    }
  })
}

export const put = (drawer: Drawer, key: string, value: unknown) => run(drawer, 'readwrite', (s) => s.put(value, key))
export const get = <T>(drawer: Drawer, key: string) => run<T>(drawer, 'readonly', (s) => s.get(key) as IDBRequest<T>)
export const drop = (drawer: Drawer, key: string) => run(drawer, 'readwrite', (s) => s.delete(key))
export const all = async <T>(drawer: Drawer) => (await run<T[]>(drawer, 'readonly', (s) => s.getAll() as IDBRequest<T[]>)) ?? []
