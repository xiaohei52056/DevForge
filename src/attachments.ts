const DB_NAME = 'devforge-drafts'
const STORE = 'attachments'
const LS_PREFIX = 'devforge:attachment:'
let dbPromise: Promise<IDBDatabase> | null = null

function openDB(): Promise<IDBDatabase> {
  if (dbPromise) return dbPromise
  dbPromise = new Promise<IDBDatabase>((resolve, reject) => {
    if (typeof indexedDB === 'undefined') {
      reject(new Error('IndexedDB unavailable'))
      return
    }
    const request = indexedDB.open(DB_NAME, 1)
    request.onupgradeneeded = () => {
      const db = request.result
      if (!db.objectStoreNames.contains(STORE)) db.createObjectStore(STORE)
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error || new Error('IndexedDB open failed'))
    request.onblocked = () => reject(new Error('IndexedDB blocked'))
  })
  dbPromise.catch(() => {
    dbPromise = null
  })
  return dbPromise
}

function run<T = unknown>(mode: IDBTransactionMode, action: (store: IDBObjectStore) => IDBRequest | void): Promise<T> {
  return openDB().then(
    (db) =>
      new Promise<T>((resolve, reject) => {
        const tx = db.transaction(STORE, mode)
        const req = action(tx.objectStore(STORE))
        tx.oncomplete = () => resolve((req ? req.result : undefined) as T)
        tx.onerror = () => reject(tx.error || new Error('IndexedDB transaction failed'))
        tx.onabort = () => reject(tx.error || new Error('IndexedDB transaction aborted'))
      }),
  )
}

export async function readAttachmentDraft<T = unknown>(key: string): Promise<T | undefined> {
  try {
    const value = await run<T | undefined>('readonly', (store) => store.get(key))
    if (value !== undefined) return value
  } catch {}
  try {
    const raw = typeof localStorage === 'undefined' ? null : localStorage.getItem(LS_PREFIX + key)
    return raw ? (JSON.parse(raw) as T) : undefined
  } catch {
    return undefined
  }
}

export async function writeAttachmentDraft(key: string, value: unknown): Promise<boolean> {
  try {
    await run('readwrite', (store) => store.put(value, key))
    try {
      localStorage.removeItem(LS_PREFIX + key)
    } catch {}
    return true
  } catch {}
  try {
    localStorage.setItem(LS_PREFIX + key, JSON.stringify(value))
    return true
  } catch {
    return false
  }
}

export async function removeAttachmentDraft(key: string): Promise<void> {
  try {
    await run('readwrite', (store) => store.delete(key))
  } catch {}
  try {
    localStorage.removeItem(LS_PREFIX + key)
  } catch {}
}