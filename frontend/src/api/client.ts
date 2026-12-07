import type { EngineName, LookupResponse, RecognizeResponse } from './types'

// 本機開發走 Vite proxy；Docker 由 nginx 轉給後端
const BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? '/api'

/** 和後端 MAX_UPLOAD_BYTES 一致：太大的檔案在前端就擋下，不用等上傳完才知道 */
export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024

export class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

/** FastAPI 的錯誤是 {"detail": "..."}；參數驗證錯誤的 detail 是陣列 */
function detailOf(body: unknown): string | null {
  if (typeof body !== 'object' || body === null || !('detail' in body)) return null
  const detail = (body as { detail: unknown }).detail
  return typeof detail === 'string' ? detail : null
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${BASE_URL}${path}`, init)
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') throw err
    throw new ApiError('連不上伺服器，請確認後端已經啟動。', 0)
  }
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    throw new ApiError(detailOf(body) ?? '服務暫時無法使用，請稍後再試。', response.status)
  }
  return body as T
}

export function recognize(
  image: Blob,
  engine: EngineName,
  signal?: AbortSignal,
): Promise<RecognizeResponse> {
  const form = new FormData()
  form.append('file', image, image instanceof File ? image.name : 'page.jpg')
  form.append('engine', engine)
  return request<RecognizeResponse>('/recognize', { method: 'POST', body: form, signal })
}

/** 查單字；字典裡沒有回傳 null */
export async function lookup(word: string, signal?: AbortSignal): Promise<LookupResponse | null> {
  try {
    return await request<LookupResponse>(`/lookup/${encodeURIComponent(word)}`, { signal })
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null
    throw err
  }
}
