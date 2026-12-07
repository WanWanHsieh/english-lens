import { onScopeDispose, ref, shallowRef } from 'vue'

import { ApiError, lookup } from '@/api/client'
import type { LookupResponse } from '@/api/types'
import { wordKey } from '@/utils/words'

export type LookupStatus = 'idle' | 'loading' | 'found' | 'missing' | 'error'

const MAX_CACHE = 200

/** 點單字查字典：同一個字查過就用快取；連點不同字時只保留最後一個結果 */
export function useLookup() {
  const word = ref<string | null>(null)
  const status = ref<LookupStatus>('idle')
  const entry = shallowRef<LookupResponse | null>(null)
  const error = ref<string | null>(null)
  const cache = new Map<string, LookupResponse | null>()
  let controller: AbortController | null = null

  function show(key: string, found: LookupResponse | null) {
    entry.value = found
    status.value = found ? 'found' : 'missing'
    // 最近用過的放到最後；超過上限丟掉最舊的
    cache.delete(key)
    cache.set(key, found)
    if (cache.size > MAX_CACHE) cache.delete(cache.keys().next().value!)
  }

  async function open(raw: string) {
    controller?.abort()
    controller = null
    const key = wordKey(raw)
    word.value = raw
    error.value = null
    if (cache.has(key)) {
      show(key, cache.get(key)!)
      return
    }
    const current = new AbortController()
    controller = current
    status.value = 'loading'
    entry.value = null
    try {
      const found = await lookup(raw, current.signal)
      if (current.signal.aborted) return
      show(key, found)
    } catch (err) {
      if (current.signal.aborted) return
      status.value = 'error'
      error.value = err instanceof ApiError ? err.message : '查詢失敗，請再試一次。'
    }
  }

  function close() {
    controller?.abort()
    controller = null
    word.value = null
    status.value = 'idle'
    entry.value = null
    error.value = null
  }

  onScopeDispose(close)

  return { word, status, entry, error, open, close }
}
