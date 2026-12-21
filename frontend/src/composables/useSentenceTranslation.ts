import { onScopeDispose, ref, watch, type Ref } from 'vue'

import { translate } from '@/api/client'

/**
 * 逐句翻譯（照片下方的句子卡用）：念到哪句才翻那句，順便先翻下一句；翻過的記住不重翻。
 * 快速跳句時，不再需要的句子（不是目前這句也不是下一句）就取消，避免後端排一長串。
 */
export function useSentenceTranslation(current: Ref<string | null>, next: Ref<string | null>) {
  const cache = ref(new Map<string, string>())
  const failed = ref(new Set<string>())
  const pending = new Set<string>()
  /** 送出中的請求：句子文字 → 取消用的 controller */
  const controllers = new Map<string, AbortController>()

  async function fetchOne(text: string) {
    if (cache.value.has(text) || pending.has(text)) return
    pending.add(text)
    failed.value.delete(text)
    const controller = new AbortController()
    controllers.set(text, controller)
    try {
      const [chinese] = await translate([text], controller.signal)
      if (chinese !== undefined) cache.value.set(text, chinese)
    } catch {
      if (!controller.signal.aborted) failed.value.add(text)
    } finally {
      // 換照片後同一句可能已重新送出：只清自己的標記
      if (controllers.get(text) === controller) {
        pending.delete(text)
        controllers.delete(text)
      }
    }
  }

  watch(
    [current, next],
    async ([text, following]) => {
      for (const [queued, controller] of controllers) {
        if (queued !== text && queued !== following) {
          controller.abort()
          controllers.delete(queued)
          pending.delete(queued)
        }
      }
      if (!text) return
      await fetchOne(text)
      if (following && current.value === text) void fetchOne(following)
    },
    { immediate: true },
  )

  /** 換照片：清掉記住的翻譯 */
  function reset() {
    for (const controller of controllers.values()) controller.abort()
    controllers.clear()
    pending.clear()
    cache.value = new Map()
    failed.value = new Set()
  }

  onScopeDispose(reset)

  return {
    /** 這句的中文；還沒翻好是 undefined */
    get: (text: string) => cache.value.get(text),
    loading: (text: string) => !cache.value.has(text) && !failed.value.has(text),
    failed: (text: string) => failed.value.has(text),
    retry: (text: string) => void fetchOne(text),
    reset,
  }
}
