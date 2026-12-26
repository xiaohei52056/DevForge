import { describe, it, expect, vi, afterEach } from 'vitest'
import { uid } from '../src/store'

const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/

afterEach(() => vi.unstubAllGlobals())

describe('uid', () => {
  it('uses crypto.randomUUID when available', () => {
    vi.stubGlobal('crypto', { randomUUID: () => '11111111-2222-4333-8444-555555555555' })
    expect(uid()).toBe('11111111-2222-4333-8444-555555555555')
  })

  it('still returns a UUID v4 on plain HTTP where randomUUID is missing', () => {
    vi.stubGlobal('crypto', {
      getRandomValues: (arr: Uint8Array) => { arr.set(Array.from({ length: 16 }, (_, i) => i + 1)); return arr },
    })
    expect(uid()).toMatch(UUID_V4)
  })

  it('falls back to Math.random when crypto is unavailable entirely', () => {
    vi.stubGlobal('crypto', undefined)
    const a = uid(), b = uid()
    expect(a).toMatch(UUID_V4)
    expect(b).toMatch(UUID_V4)
    expect(a).not.toBe(b)
  })
})