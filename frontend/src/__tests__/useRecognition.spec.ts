import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope } from 'vue'

import type { RecognizeResponse } from '@/api/types'
import { useRecognition } from '@/composables/useRecognition'

const RESPONSE: RecognizeResponse = {
  engine: 'crnn',
  width: 100,
  height: 80,
  text: 'Hello world\n\nSecond',
  paragraphs: ['Hello world', 'Second'],
  lines: [
    { box: { left: 0, top: 0, width: 90, height: 20 }, text: 'Hello world', paragraph: 0 },
    { box: { left: 0, top: 40, width: 50, height: 20 }, text: 'Second', paragraph: 1 },
  ],
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function setup() {
  const scope = effectScope()
  const state = scope.run(() => useRecognition())!
  return { state, scope }
}

const photo = new File(['fake'], 'page.png', { type: 'image/png' })

beforeEach(() => {
  vi.stubGlobal('URL', { ...URL, createObjectURL: () => 'blob:photo', revokeObjectURL: vi.fn() })
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('useRecognition', () => {
  it('sends the photo and engine, then keeps editable paragraphs', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(RESPONSE))
    vi.stubGlobal('fetch', fetchMock)
    const { state } = setup()

    state.selectPhoto(photo)
    state.engine.value = 'tesseract'
    await state.run()

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('/api/recognize')
    const form = init.body as FormData
    expect(form.get('engine')).toBe('tesseract')
    expect((form.get('file') as File).name).toBe('page.png')
    expect(state.status.value).toBe('done')
    expect(state.paragraphs.value).toEqual(['Hello world', 'Second'])
    expect(state.edited.value).toBe(false)

    state.paragraphs.value = ['Hello World', 'Second']
    expect(state.edited.value).toBe(true)
    state.resetEdits()
    expect(state.paragraphs.value).toEqual(['Hello world', 'Second'])
  })

  it('sends regions and the all-columns flag only when set', async () => {
    const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(jsonResponse(RESPONSE)))
    vi.stubGlobal('fetch', fetchMock)
    const { state } = setup()

    state.selectPhoto(photo)
    await state.run()
    let form = (fetchMock.mock.calls[0] as [string, RequestInit])[1].body as FormData
    expect(form.has('regions')).toBe(false)
    expect(form.has('all_columns')).toBe(false)

    state.allColumns.value = true
    state.regions.value = [{ left: 1, top: 2, width: 30, height: 40 }]
    await state.run()
    form = (fetchMock.mock.calls[1] as [string, RequestInit])[1].body as FormData
    expect(JSON.parse(form.get('regions') as string)).toEqual([
      { left: 1, top: 2, width: 30, height: 40 },
    ])
    expect(form.get('all_columns')).toBe('true')

    state.selectPhoto(photo)
    expect(state.regions.value).toEqual([])
  })

  it('shows the backend error message', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ detail: '圖片太大' }, 413)))
    const { state } = setup()

    state.selectPhoto(photo)
    await state.run()

    expect(state.status.value).toBe('error')
    expect(state.error.value).toBe('圖片太大')
  })

  it('explains when the server is unreachable', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    const { state } = setup()

    state.selectPhoto(photo)
    await state.run()

    expect(state.error.value).toContain('連不上伺服器')
  })

  it('rejects files over 10 MB without uploading', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    const { state } = setup()
    const big = new File(['x'], 'big.jpg', { type: 'image/jpeg' })
    Object.defineProperty(big, 'size', { value: 11 * 1024 * 1024 })

    state.selectPhoto(big)
    await state.run()

    expect(fetchMock).not.toHaveBeenCalled()
    expect(state.error.value).toContain('10 MB')
  })

  it('drops a stale result after a new photo is selected', async () => {
    let resolve: (value: Response) => void = () => {}
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (_url: string, init: RequestInit) =>
          new Promise<Response>((res, rej) => {
            resolve = res
            init.signal?.addEventListener('abort', () =>
              rej(new DOMException('aborted', 'AbortError')),
            )
          }),
      ),
    )
    const { state } = setup()

    state.selectPhoto(photo)
    const pending = state.run()
    state.selectPhoto(new File(['other'], 'other.png', { type: 'image/png' }))
    resolve(jsonResponse(RESPONSE))
    await pending

    expect(state.result.value).toBeNull()
    expect(state.status.value).toBe('idle')
  })

  it('ignores a response that arrives after a newer run started', async () => {
    const resolvers: ((value: Response) => void)[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(() => new Promise<Response>((res) => resolvers.push(res))),
    )
    const { state } = setup()
    const second = { ...RESPONSE, paragraphs: ['Newer'] }

    state.selectPhoto(photo)
    const first = state.run()
    const latest = state.run()
    resolvers[1]!(jsonResponse(second))
    await latest
    resolvers[0]!(jsonResponse(RESPONSE)) // 舊請求即使沒被 fetch 中斷，回來也要丟掉
    await first

    expect(state.paragraphs.value).toEqual(['Newer'])
    expect(state.status.value).toBe('done')
  })
})
