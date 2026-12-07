import { computed, onScopeDispose, ref, shallowRef } from 'vue'

import { ApiError, MAX_UPLOAD_BYTES, recognize } from '@/api/client'
import type { Box, EngineName, RecognizeResponse } from '@/api/types'

export type RecognitionStatus = 'idle' | 'loading' | 'done' | 'error'

/** 選照片 → 送後端辨識 → 保留可手動修正的段落文字 */
export function useRecognition() {
  const photo = shallowRef<File | null>(null)
  const photoUrl = ref<string | null>(null)
  const engine = ref<EngineName>('crnn')
  /** 使用者框的範圍（原圖像素座標），依框的順序辨識 */
  const regions = ref<Box[]>([])
  /** 沒框時辨識所有欄；預設只留主欄 */
  const allColumns = ref(false)
  const status = ref<RecognitionStatus>('idle')
  const error = ref<string | null>(null)
  const result = shallowRef<RecognizeResponse | null>(null)
  /** 使用者修正後的段落；和 result.paragraphs 同樣長度 */
  const paragraphs = ref<string[]>([])

  let controller: AbortController | null = null

  const edited = computed(
    () =>
      result.value !== null &&
      paragraphs.value.some((text, index) => text !== result.value?.paragraphs[index]),
  )

  function revokePhoto() {
    if (photoUrl.value) URL.revokeObjectURL(photoUrl.value)
    photoUrl.value = null
  }

  function cancel() {
    controller?.abort()
    controller = null
  }

  function selectPhoto(file: File) {
    cancel()
    revokePhoto()
    photo.value = file
    photoUrl.value = URL.createObjectURL(file)
    regions.value = []
    result.value = null
    paragraphs.value = []
    error.value = null
    status.value = 'idle'
  }

  async function run() {
    const file = photo.value
    if (!file) return
    cancel()
    if (file.size > MAX_UPLOAD_BYTES) {
      status.value = 'error'
      error.value = '檔案太大，請上傳 10 MB 以內的圖片。'
      return
    }
    const current = new AbortController()
    controller = current
    status.value = 'loading'
    error.value = null
    try {
      const response = await recognize(
        file,
        engine.value,
        { regions: regions.value, allColumns: allColumns.value },
        current.signal,
      )
      // 期間換了照片或重新辨識：丟掉舊結果（回應已收到才 abort 也要擋）
      if (current.signal.aborted) return
      result.value = response
      paragraphs.value = [...response.paragraphs]
      status.value = 'done'
    } catch (err) {
      if (current.signal.aborted) return
      status.value = 'error'
      error.value = err instanceof ApiError ? err.message : '辨識失敗，請再試一次。'
    }
  }

  function resetEdits() {
    if (result.value) paragraphs.value = [...result.value.paragraphs]
  }

  onScopeDispose(() => {
    cancel()
    revokePhoto()
  })

  return {
    photo,
    photoUrl,
    engine,
    regions,
    allColumns,
    status,
    error,
    result,
    paragraphs,
    edited,
    selectPhoto,
    run,
    resetEdits,
  }
}
