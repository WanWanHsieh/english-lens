import { computed, onScopeDispose, ref, shallowRef } from 'vue'

import { ApiError, flattenPage, MAX_UPLOAD_BYTES, recognize } from '@/api/client'
import type { Box, EngineName, RecognizeResponse } from '@/api/types'

export type RecognitionStatus = 'idle' | 'loading' | 'done' | 'error'
/** 拉正書頁：找中、拉正了、沒找到書頁、失敗（都改用原圖） */
export type FlattenStatus = 'idle' | 'loading' | 'flattened' | 'not-found' | 'error'

/** 選照片 → 自動拉正書頁 → 送後端辨識 → 保留可手動修正的段落文字 */
export function useRecognition() {
  const original = shallowRef<File | null>(null)
  const flattened = shallowRef<Blob | null>(null)
  const originalUrl = ref<string | null>(null)
  const flattenedUrl = ref<string | null>(null)
  const flattenStatus = ref<FlattenStatus>('idle')
  /** 有拉正的版本時預設用它；使用者可以切回原圖 */
  const useFlattened = ref(true)

  const showingFlattened = computed(() => useFlattened.value && flattened.value !== null)
  /** 實際送去辨識、顯示在畫面上的圖 */
  const photo = computed<Blob | null>(() =>
    showingFlattened.value ? flattened.value : original.value,
  )
  const photoUrl = computed(() => (showingFlattened.value ? flattenedUrl.value : originalUrl.value))

  const engine = ref<EngineName>('auto')
  /** 使用者框的範圍（目前顯示那張圖的像素座標），依框的順序辨識 */
  const regions = ref<Box[]>([])
  /** 沒框時辨識所有欄；預設只留主欄 */
  const allColumns = ref(false)
  /** 依原書斷行：每一行自成一段（對話、童書、詩）；預設依行距分段 */
  const lineBreaks = ref(false)
  const status = ref<RecognitionStatus>('idle')
  const error = ref<string | null>(null)
  const result = shallowRef<RecognizeResponse | null>(null)
  /** 使用者修正後的段落；和 result.paragraphs 同樣長度 */
  const paragraphs = ref<string[]>([])

  let controller: AbortController | null = null
  let flattenController: AbortController | null = null
  let flattening: Promise<void> = Promise.resolve()
  /** 換照片或切換原圖／拉正圖就加一：等拉正時如果換了圖，這次辨識作廢 */
  let generation = 0

  const edited = computed(
    () =>
      result.value !== null &&
      paragraphs.value.some((text, index) => text !== result.value?.paragraphs[index]),
  )

  function revokePhotos() {
    if (originalUrl.value) URL.revokeObjectURL(originalUrl.value)
    if (flattenedUrl.value) URL.revokeObjectURL(flattenedUrl.value)
    originalUrl.value = null
    flattenedUrl.value = null
  }

  function cancel() {
    controller?.abort()
    controller = null
  }

  /** 換了要辨識的圖：舊的框、結果的座標都對不上了 */
  function clearResult() {
    generation += 1
    cancel()
    regions.value = []
    result.value = null
    paragraphs.value = []
    error.value = null
    status.value = 'idle'
  }

  async function findPage(file: File, current: AbortController) {
    flattenStatus.value = 'loading'
    try {
      const page = await flattenPage(file, current.signal)
      if (current.signal.aborted) return
      if (page) {
        flattened.value = page
        flattenedUrl.value = URL.createObjectURL(page)
        flattenStatus.value = 'flattened'
      } else {
        flattenStatus.value = 'not-found'
      }
    } catch {
      if (current.signal.aborted) return
      flattenStatus.value = 'error'
    }
  }

  function selectPhoto(file: File) {
    clearResult()
    flattenController?.abort()
    revokePhotos()
    original.value = file
    flattened.value = null
    originalUrl.value = URL.createObjectURL(file)
    useFlattened.value = true
    flattenStatus.value = 'idle'
    if (file.size > MAX_UPLOAD_BYTES) return // 太大：按辨識時再提示
    const current = new AbortController()
    flattenController = current
    flattening = findPage(file, current)
  }

  function setUseFlattened(value: boolean) {
    if (value === useFlattened.value) return
    useFlattened.value = value
    clearResult()
  }

  async function run() {
    // 還在找書頁：等它做完，才知道要送哪一張
    const started = generation
    status.value = 'loading' // 等拉正時按鈕就顯示載入中，避免連按
    error.value = null
    await flattening
    if (started !== generation) return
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
        { regions: regions.value, allColumns: allColumns.value, lineBreaks: lineBreaks.value },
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
    flattenController?.abort()
    revokePhotos()
  })

  return {
    photo,
    photoUrl,
    flattenStatus,
    useFlattened,
    showingFlattened,
    setUseFlattened,
    engine,
    regions,
    allColumns,
    lineBreaks,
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
