import { getCurrentInstance, onBeforeUnmount, ref, watch } from 'vue'

export const DRAFT_PREFIX = 'devforge:draft:'

export function draftKey(scope: string): string {
  return scope.startsWith(DRAFT_PREFIX) ? scope : DRAFT_PREFIX + scope
}

function storage(): Storage | null {
  try {
    return typeof localStorage === 'undefined' ? null : localStorage
  } catch {
    return null
  }
}

export function readDraft<T = unknown>(scope: string): T | undefined {
  const ls = storage()
  if (!ls) return undefined
  try {
    const raw = ls.getItem(draftKey(scope))
    return raw === null ? undefined : (JSON.parse(raw) as T)
  } catch {
    return undefined
  }
}

export function writeDraft(scope: string, value: unknown): boolean {
  const ls = storage()
  if (!ls) return false
  try {
    ls.setItem(draftKey(scope), JSON.stringify(value))
    return true
  } catch {
    return false
  }
}

export function removeDraft(scope: string): void {
  const ls = storage()
  if (!ls) return
  try {
    ls.removeItem(draftKey(scope))
  } catch {}
}

type DraftMemoryOptions<T> = {
  key: string | (() => string)
  get: () => T
  set: (value: T) => void
  isEmpty?: (value: T) => boolean
  delay?: number
}

/**
 * Reactive localStorage draft memory.
 * - load() restores synchronously and never writes defaults back during hydration.
 * - edits are debounced; flush()/unmount/beforeunload persist pending changes.
 * - clear() removes the active draft and cancels pending writes (e.g. after submit).
 */
export function useDraftMemory<T>(opts: DraftMemoryOptions<T>) {
  const restored = ref(false)
  let activeKey = ''
  let ready = false
  let dirty = false
  let timer: ReturnType<typeof setTimeout> | undefined

  const keyOf = () => (typeof opts.key === 'function' ? opts.key() : opts.key)
  function cancel() {
    if (timer !== undefined) {
      clearTimeout(timer)
      timer = undefined
    }
  }
  function load(key = keyOf(), prepare?: () => void): boolean {
    cancel()
    activeKey = key || ''
    ready = false
    dirty = false
    prepare?.()
    const saved = readDraft<T>(key)
    restored.value = saved !== undefined
    if (saved !== undefined) {
      try {
        opts.set(saved)
      } catch {
        restored.value = false
      }
    }
    ready = true
    return restored.value
  }
  function writeNow(key = activeKey) {
    cancel()
    if (!ready || !key) return
    const value = opts.get()
    if (opts.isEmpty?.(value)) removeDraft(key)
    else writeDraft(key, value)
    dirty = false
  }
  function flush() {
    if (!ready || !activeKey || !dirty) return
    writeNow(activeKey)
  }
  function clear(key = activeKey) {
    cancel()
    if (key) removeDraft(key)
    if (key === activeKey) {
      restored.value = false
      dirty = false
    }
  }
  function schedule() {
    if (!ready || !activeKey) return
    dirty = true
    cancel()
    timer = setTimeout(() => {
      timer = undefined
      writeNow(activeKey)
    }, opts.delay ?? 160)
  }

  const stop = watch(
    () => JSON.stringify(opts.get()),
    () => {
      if (!ready || !activeKey) return
      schedule()
    },
    { flush: 'sync' },
  )

  const onUnload = () => flush()
  if (typeof window !== 'undefined') window.addEventListener('beforeunload', onUnload)
  if (getCurrentInstance()) {
    onBeforeUnmount(() => {
      flush()
      stop()
      if (typeof window !== 'undefined') window.removeEventListener('beforeunload', onUnload)
    })
  }

  return {
    restored,
    load,
    flush,
    clear,
    key: () => activeKey,
    stop: () => {
      flush()
      cancel()
      stop()
      if (typeof window !== 'undefined') window.removeEventListener('beforeunload', onUnload)
    },
  }
}