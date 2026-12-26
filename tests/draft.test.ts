import { afterEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import { draftKey, readDraft, useDraftMemory, writeDraft } from '../src/draft'

function mockStorage() {
  const data = new Map<string, string>()
  const storage = {
    getItem: (key: string) => (data.has(key) ? data.get(key)! : null),
    setItem: (key: string, value: string) => { data.set(key, String(value)) },
    removeItem: (key: string) => { data.delete(key) },
    clear: () => { data.clear() },
    key: (index: number) => Array.from(data.keys())[index] ?? null,
    get length() { return data.size },
  }
  vi.stubGlobal('localStorage', storage)
  return data
}

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('draft memory', () => {
  it('restores a saved draft without overwriting it with defaults', () => {
    const data = mockStorage()
    data.set(draftKey('form:test'), JSON.stringify({ title: '已保存草稿', notes: '继续写' }))
    const form = ref({ title: '', notes: '' })
    const memory = useDraftMemory({
      key: 'form:test',
      get: () => form.value,
      set: value => { form.value = value },
      isEmpty: value => !value.title.trim() && !value.notes.trim(),
    })
    expect(memory.load()).toBe(true)
    expect(memory.restored.value).toBe(true)
    expect(form.value).toEqual({ title: '已保存草稿', notes: '继续写' })
    memory.flush()
    expect(JSON.parse(data.get(draftKey('form:test'))!)).toEqual({ title: '已保存草稿', notes: '继续写' })
  })

  it('debounces edits, flushes pending changes and removes drafts when cleared', () => {
    vi.useFakeTimers()
    const data = mockStorage()
    const form = ref({ title: '', notes: '' })
    const memory = useDraftMemory({
      key: 'form:edit',
      get: () => form.value,
      set: value => { form.value = value },
      isEmpty: value => !value.title.trim() && !value.notes.trim(),
      delay: 200,
    })
    memory.load()
    form.value.title = '新输入'
    expect(data.has(draftKey('form:edit'))).toBe(false)
    vi.advanceTimersByTime(199)
    expect(data.has(draftKey('form:edit'))).toBe(false)
    vi.advanceTimersByTime(1)
    expect(JSON.parse(data.get(draftKey('form:edit'))!)).toEqual({ title: '新输入', notes: '' })

    form.value.notes = '待提交'
    memory.clear()
    vi.advanceTimersByTime(500)
    expect(data.has(draftKey('form:edit'))).toBe(false)
    memory.flush()
    expect(data.has(draftKey('form:edit'))).toBe(false)
  })

  it('keeps separate drafts for dynamic keys', () => {
    vi.useFakeTimers()
    const data = mockStorage()
    const form = ref({ title: '', notes: '' })
    const memory = useDraftMemory({
      key: 'dynamic',
      get: () => form.value,
      set: value => { form.value = value },
      delay: 50,
    })
    memory.load('item:a', () => { form.value = { title: '', notes: '' } })
    form.value.title = 'A 草稿'
    memory.flush()
    memory.load('item:b', () => { form.value = { title: '', notes: '' } })
    expect(form.value.title).toBe('')
    form.value.title = 'B 草稿'
    memory.flush()
    expect(readDraft<{ title: string }>('item:a')?.title).toBe('A 草稿')
    expect(readDraft<{ title: string }>('item:b')?.title).toBe('B 草稿')
    memory.load('item:a', () => { form.value = { title: '', notes: '' } })
    expect(form.value.title).toBe('A 草稿')
    expect(data.size).toBe(2)
  })

  it('fails safely when storage is unavailable or full', () => {
    vi.stubGlobal('localStorage', {
      getItem: () => { throw new Error('blocked') },
      setItem: () => { throw new Error('quota exceeded') },
      removeItem: () => { throw new Error('blocked') },
    })
    expect(readDraft('form:blocked')).toBeUndefined()
    expect(writeDraft('form:blocked', { title: 'x' })).toBe(false)
    const form = ref({ title: '' })
    const memory = useDraftMemory({ key: 'form:blocked', get: () => form.value, set: value => { form.value = value } })
    expect(() => memory.load()).not.toThrow()
    form.value.title = 'still usable'
    expect(() => memory.flush()).not.toThrow()
  })
})