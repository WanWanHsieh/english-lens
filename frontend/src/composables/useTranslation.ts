import { computed, onScopeDispose, ref, type Ref } from 'vue'

import { ApiError, translate } from '@/api/client'

export type TranslationStatus = 'idle' | 'loading' | 'done' | 'error'

/** 翻譯目前的段落；記住翻的是哪一版文字，段落改過就標示「需要重新翻譯」 */
export function useTranslation(paragraphs: Ref<string[]>) {
  const status = ref<TranslationStatus>('idle')
  const error = ref<string | null>(null)
  const translations = ref<string[]>([])
  /** 上次翻譯用的英文；和目前段落不同時表示譯文過時 */
  const source = ref<string[]>([])
  let controller: AbortController | null = null

  const stale = computed(
    () =>
      status.value === 'done' &&
      (source.value.length !== paragraphs.value.length ||
        source.value.some((text, index) => text !== paragraphs.value[index])),
  )

  function cancel() {
    controller?.abort()
    controller = null
  }

  async function run() {
    cancel()
    const snapshot = [...paragraphs.value]
    const current = new AbortController()
    controller = current
    status.value = 'loading'
    error.value = null
    try {
      const result = snapshot.length > 0 ? await translate(snapshot, current.signal) : []
      if (current.signal.aborted) return
      translations.value = result
      source.value = snapshot
      status.value = 'done'
    } catch (err) {
      if (current.signal.aborted) return
      status.value = 'error'
      error.value = err instanceof ApiError ? err.message : '翻譯失敗，請再試一次。'
    }
  }

  /** 換了辨識結果：清掉舊譯文 */
  function reset() {
    cancel()
    status.value = 'idle'
    error.value = null
    translations.value = []
    source.value = []
  }

  onScopeDispose(cancel)

  return { status, error, translations, source, stale, run, reset }
}
