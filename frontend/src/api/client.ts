import type { Box, EngineName, LookupResponse, RecognizeResponse, TranslateResponse } from './types'

// 本機開發走 Vite proxy；Docker 由 nginx 轉給後端
const BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? '/api'

/** 和後端 MAX_UPLOAD_BYTES 一致：太大的檔案在前端就擋下，不用等上傳完才知道 */
export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024

// 雲端的免費主機閒置會睡著，第一次連線可能要等它醒來
const CONNECT_ERROR =
  '連不上伺服器。伺服器可能剛被喚醒，請等一兩分鐘再試；本機開發時請確認後端已經啟動。'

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
    throw new ApiError(CONNECT_ERROR, 0)
  }
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    throw new ApiError(detailOf(body) ?? '服務暫時無法使用，請稍後再試。', response.status)
  }
  return body as T
}

export interface RecognizeOptions {
  /** 只辨識這些框（原圖像素座標），依順序接成段落；空的就辨識整張 */
  regions?: readonly Box[]
  /** 整張辨識時保留所有欄（預設只留主欄） */
  allColumns?: boolean
  /** 依原書斷行：每一行自成一段（預設依行距分段） */
  lineBreaks?: boolean
}

export function recognize(
  image: Blob,
  engine: EngineName,
  options: RecognizeOptions = {},
  signal?: AbortSignal,
): Promise<RecognizeResponse> {
  const form = new FormData()
  form.append('file', image, image instanceof File ? image.name : 'page.jpg')
  form.append('engine', engine)
  if (options.regions && options.regions.length > 0) {
    form.append('regions', JSON.stringify(options.regions))
  }
  if (options.allColumns) form.append('all_columns', 'true')
  if (options.lineBreaks) form.append('line_breaks', 'true')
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

/** 找出照片裡的書頁並拉正；找不到書頁回傳 null（請用原圖） */
export async function flattenPage(image: Blob, signal?: AbortSignal): Promise<Blob | null> {
  const form = new FormData()
  form.append('file', image, image instanceof File ? image.name : 'page.jpg')
  let response: Response
  try {
    response = await fetch(`${BASE_URL}/flatten`, { method: 'POST', body: form, signal })
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') throw err
    throw new ApiError(CONNECT_ERROR, 0)
  }
  if (response.status === 204) return null
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null)
    throw new ApiError(detailOf(body) ?? '服務暫時無法使用，請稍後再試。', response.status)
  }
  return response.blob()
}

/** 一段英文翻成一段繁體中文 */
export async function translate(paragraphs: string[], signal?: AbortSignal): Promise<string[]> {
  const body = await request<TranslateResponse>('/translate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ paragraphs }),
    signal,
  })
  return body.translations
}
