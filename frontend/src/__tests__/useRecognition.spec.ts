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
    {
      box: { left: 0, top: 0, width: 90, height: 20 },
      text: 'Hello world',
      paragraph: 0,
      engine: 'crnn',
    },
    {
      box: { left: 0, top: 40, width: 50, height: 20 },
      text: 'Second',
      paragraph: 1,
      engine: 'crnn',
    },
  ],
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

/** 拉正書頁的請求一律回 204（沒找到書頁），其他請求交給 handler */
function withFlatten(handler: (url: string, init: RequestInit) => Promise<Response>) {
  return (url: string, init: RequestInit) =>
    url.endsWith('/flatten')
      ? Promise.resolve(new Response(null, { status: 204 }))
      : handler(url, init)
}

/** 讓排隊中的 promise 都跑完 */
const settle = () => new Promise((resolve) => setTimeout(resolve, 0))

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
    vi.stubGlobal('fetch', withFlatten(fetchMock))
    const { state } = setup()

    expect(state.engine.value).toBe('auto')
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

  it('sends regions, all-columns and line-breaks flags only when set', async () => {
    const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(jsonResponse(RESPONSE)))
    vi.stubGlobal('fetch', withFlatten(fetchMock))
    const { state } = setup()

    state.selectPhoto(photo)
    await state.run()
    let form = (fetchMock.mock.calls[0] as [string, RequestInit])[1].body as FormData
    expect(form.has('regions')).toBe(false)
    expect(form.has('all_columns')).toBe(false)
    expect(form.has('line_breaks')).toBe(false)

    state.allColumns.value = true
    state.lineBreaks.value = true
    state.regions.value = [{ left: 1, top: 2, width: 30, height: 40 }]
    await state.run()
    form = (fetchMock.mock.calls[1] as [string, RequestInit])[1].body as FormData
    expect(JSON.parse(form.get('regions') as string)).toEqual([
      { left: 1, top: 2, width: 30, height: 40 },
    ])
    expect(form.get('all_columns')).toBe('true')
    expect(form.get('line_breaks')).toBe('true')

    state.selectPhoto(photo)
    expect(state.regions.value).toEqual([])
  })

  it('shows the backend error message', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.resolve(jsonResponse({ detail: '圖片太大' }, 413))),
    )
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
      withFlatten(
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
    await settle()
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
      withFlatten(() => new Promise<Response>((res) => resolvers.push(res))),
    )
    const { state } = setup()
    const second = { ...RESPONSE, paragraphs: ['Newer'] }

    state.selectPhoto(photo)
    const first = state.run()
    const latest = state.run()
    await settle() // 兩次辨識都等拉正做完才送出
    resolvers[1]!(jsonResponse(second))
    await latest
    resolvers[0]!(jsonResponse(RESPONSE)) // 舊請求即使沒被 fetch 中斷，回來也要丟掉
    await first

    expect(state.paragraphs.value).toEqual(['Newer'])
    expect(state.status.value).toBe('done')
  })

  it('uses the flattened page by default and can switch back to the original', async () => {
    const fetchMock = vi.fn((url: string) =>
      Promise.resolve(
        url.endsWith('/flatten')
          ? // jsdom 的 FormData 只收 jsdom 的 Blob：自己做一個只有 blob() 的回應
            ({ status: 200, ok: true, blob: () => Promise.resolve(new Blob(['flat'])) } as Response)
          : jsonResponse(RESPONSE),
      ),
    )
    vi.stubGlobal('fetch', fetchMock)
    const { state } = setup()

    state.selectPhoto(photo)
    await state.run() // 會先等拉正做完
    expect(state.flattenStatus.value).toBe('flattened')
    expect(state.showingFlattened.value).toBe(true)
    const sent = (fetchMock.mock.calls[1] as unknown as [string, RequestInit])[1].body as FormData
    expect((sent.get('file') as File).name).toBe('page.jpg')
    expect(state.result.value).not.toBeNull()

    state.regions.value = [{ left: 0, top: 0, width: 10, height: 10 }]
    state.setUseFlattened(false)
    expect(state.showingFlattened.value).toBe(false)
    expect(state.photo.value).toBe(photo)
    expect(state.result.value).toBeNull() // 座標對不上：清掉結果和框
    expect(state.regions.value).toEqual([])
  })

  it('falls back to the original photo when flattening fails', async () => {
    const fetchMock = vi.fn((url: string) =>
      Promise.resolve(
        url.endsWith('/flatten') ? jsonResponse({ detail: 'boom' }, 500) : jsonResponse(RESPONSE),
      ),
    )
    vi.stubGlobal('fetch', fetchMock)
    const { state } = setup()

    state.selectPhoto(photo)
    await state.run()
    expect(state.flattenStatus.value).toBe('error')
    expect(state.photo.value).toBe(photo)
    expect(state.status.value).toBe('done')
  })

  it('drops a flattened page that arrives after another photo was picked', async () => {
    const resolvers: ((value: Response) => void)[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (_url: string, init: RequestInit) =>
          new Promise<Response>((res, rej) => {
            resolvers.push(res)
            init.signal?.addEventListener('abort', () =>
              rej(new DOMException('aborted', 'AbortError')),
            )
          }),
      ),
    )
    const createObjectURL = vi.fn(() => 'blob:x')
    vi.stubGlobal('URL', { ...URL, createObjectURL, revokeObjectURL: vi.fn() })
    const { state } = setup()

    state.selectPhoto(photo)
    state.selectPhoto(new File(['other'], 'other.png', { type: 'image/png' }))
    resolvers[0]!({
      status: 200,
      ok: true,
      blob: () => Promise.resolve(new Blob(['x'])),
    } as Response)
    await settle()

    expect(state.flattenStatus.value).toBe('loading') // 第二張還在找
    expect(createObjectURL).toHaveBeenCalledTimes(2) // 只有兩張原圖，沒有舊的拉正圖
  })

  it('falls back to the original photo when no page is found', async () => {
    const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(jsonResponse(RESPONSE)))
    vi.stubGlobal('fetch', withFlatten(fetchMock))
    const { state } = setup()

    state.selectPhoto(photo)
    await state.run()
    expect(state.flattenStatus.value).toBe('not-found')
    expect(state.photo.value).toBe(photo)
    expect(state.status.value).toBe('done')
  })
})
