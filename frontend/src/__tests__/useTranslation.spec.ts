import { afterEach, describe, expect, it, vi } from 'vitest'
import { effectScope, ref } from 'vue'

import { useTranslation } from '@/composables/useTranslation'

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function setup(initial: string[]) {
  const paragraphs = ref(initial)
  const scope = effectScope()
  const state = scope.run(() => useTranslation(paragraphs))!
  return { paragraphs, state, scope }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('useTranslation', () => {
  it('posts the paragraphs and marks the result stale after edits', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ translations: ['你好。'] }))
    vi.stubGlobal('fetch', fetchMock)
    const { paragraphs, state } = setup(['Hello.'])

    await state.run()

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('/api/translate')
    expect(JSON.parse(init.body as string)).toEqual({ paragraphs: ['Hello.'] })
    expect(state.translations.value).toEqual(['你好。'])
    expect(state.source.value).toEqual(['Hello.'])
    expect(state.stale.value).toBe(false)

    paragraphs.value = ['Hello!']
    expect(state.stale.value).toBe(true)
  })

  it('skips the request when there is nothing to translate', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    const { state } = setup([])
    await state.run()
    expect(fetchMock).not.toHaveBeenCalled()
    expect(state.status.value).toBe('done')
  })

  it('shows the backend error, e.g. when the model is missing', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(jsonResponse({ detail: '找不到翻譯模型檔' }, 503)),
    )
    const { state } = setup(['Hello.'])
    await state.run()
    expect(state.status.value).toBe('error')
    expect(state.error.value).toBe('找不到翻譯模型檔')
  })

  it('drops a response that arrives after reset', async () => {
    let resolve: (value: Response) => void = () => {}
    vi.stubGlobal('fetch', vi.fn().mockReturnValue(new Promise<Response>((r) => (resolve = r))))
    const { state } = setup(['Hello.'])
    const pending = state.run()
    state.reset()
    resolve(jsonResponse({ translations: ['你好。'] }))
    await pending
    expect(state.status.value).toBe('idle')
    expect(state.translations.value).toEqual([])
  })
})
