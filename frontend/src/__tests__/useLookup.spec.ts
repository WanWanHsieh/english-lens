import { afterEach, describe, expect, it, vi } from 'vitest'
import { effectScope } from 'vue'

import type { LookupResponse } from '@/api/types'
import { useLookup } from '@/composables/useLookup'

const GO: LookupResponse = {
  word: 'went',
  lemma: 'go',
  ipa: 'ɡoʊ',
  ipa_accent: 'uk',
  kk: '[go]',
  kk_approx: true,
  meanings: ['vi. 去'],
  source: 'ecdict',
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function setup() {
  return effectScope().run(() => useLookup())!
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('useLookup', () => {
  it('looks a word up once and reuses the cached answer', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(GO))
    vi.stubGlobal('fetch', fetchMock)
    const lookup = setup()

    await lookup.open('Went')
    expect(fetchMock.mock.calls[0]![0]).toBe('/api/lookup/Went')
    expect(lookup.status.value).toBe('found')
    expect(lookup.entry.value?.lemma).toBe('go')

    await lookup.open('went')
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(lookup.word.value).toBe('went')
  })

  it('reports a word missing from the dictionary and caches that too', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ detail: '查不到' }, 404))
    vi.stubGlobal('fetch', fetchMock)
    const lookup = setup()

    await lookup.open('thefolluwing')
    await lookup.open('thefolluwing')
    expect(lookup.status.value).toBe('missing')
    expect(lookup.entry.value).toBeNull()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('shows server errors without caching them', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ detail: '字典還沒建立' }, 503))
    vi.stubGlobal('fetch', fetchMock)
    const lookup = setup()

    await lookup.open('go')
    expect(lookup.status.value).toBe('error')
    expect(lookup.error.value).toBe('字典還沒建立')
    await lookup.open('go')
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('keeps only the last of several quick clicks', async () => {
    const pending: ((value: Response) => void)[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (_url: string, init: RequestInit) =>
          new Promise<Response>((resolve, reject) => {
            pending.push(resolve)
            init.signal?.addEventListener('abort', () =>
              reject(new DOMException('aborted', 'AbortError')),
            )
          }),
      ),
    )
    const lookup = setup()

    const first = lookup.open('went')
    const second = lookup.open('film')
    pending[1]!(jsonResponse({ ...GO, word: 'film', lemma: 'film' }))
    await Promise.all([first, second])

    expect(lookup.word.value).toBe('film')
    expect(lookup.entry.value?.lemma).toBe('film')
  })

  it('closes the card', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse(GO)))
    const lookup = setup()
    await lookup.open('went')
    lookup.close()
    expect([lookup.word.value, lookup.status.value, lookup.entry.value]).toEqual([
      null,
      'idle',
      null,
    ])
  })
})
