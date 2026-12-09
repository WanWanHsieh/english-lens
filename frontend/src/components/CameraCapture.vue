<script setup lang="ts">
import { NButton } from 'naive-ui'
import { onBeforeUnmount, onMounted, ref, useTemplateRef } from 'vue'

const emit = defineEmits<{ capture: [file: File]; cancel: []; fallback: [] }>()

type Status = 'starting' | 'live' | 'error'

const root = useTemplateRef<HTMLElement>('root')
const video = useTemplateRef<HTMLVideoElement>('video')
const status = ref<Status>('starting')
const message = ref('')
const busy = ref(false)
// 影像的寬高比：對準框要貼著實際畫面，不能蓋到上下或左右的黑邊
const ratio = ref(3 / 4)
let stream: MediaStream | null = null
let disposed = false

// 文字要清楚才辨識得準：要求高解析度，手機會給它支援的最接近值
const CONSTRAINTS: MediaStreamConstraints = {
  audio: false,
  video: {
    facingMode: { ideal: 'environment' },
    // 手機感光元件是 4:3；要 16:9 會被裁成直立 9:16，框太長太窄，也不像書頁
    width: { ideal: 4032 },
    height: { ideal: 3024 },
    aspectRatio: { ideal: 4 / 3 },
  },
}

function fail(text: string) {
  stop()
  message.value = text
  status.value = 'error'
}

function stop() {
  stream?.getTracks().forEach((track) => track.stop())
  stream = null
}

function describe(error: unknown): string {
  const name = error instanceof DOMException ? error.name : ''
  if (name === 'NotAllowedError' || name === 'SecurityError') {
    return '沒有相機權限。可以在瀏覽器設定允許相機，或改用系統相機拍照。'
  }
  if (name === 'NotFoundError' || name === 'OverconstrainedError') {
    return '找不到可用的相機，可以改用系統相機或選擇照片。'
  }
  if (name === 'NotReadableError') {
    return '相機正被其他程式使用，關掉後再試，或改用系統相機。'
  }
  return '相機無法啟動，可以改用系統相機拍照。'
}

onMounted(async () => {
  root.value?.focus() // 讓 Esc 可以直接關掉
  try {
    const opened = await navigator.mediaDevices.getUserMedia(CONSTRAINTS)
    if (disposed) {
      opened.getTracks().forEach((track) => track.stop())
      return
    }
    stream = opened
    const el = video.value
    if (!el) throw new Error('no video element')
    // 相機中途被別的 App 拿走或切到背景時，串流會結束
    opened.getVideoTracks().forEach((track) =>
      track.addEventListener('ended', () => {
        if (!disposed && stream === opened) fail('相機中斷了。可以關掉再開一次，或改用系統相機。')
      }),
    )
    el.srcObject = opened
    await el.play()
    // play 期間相機若已中斷，fail() 已經切成錯誤，不要再改回 live
    if (disposed || stream !== opened) return
    measure()
    status.value = 'live'
  } catch (error) {
    if (disposed) return
    fail(describe(error))
  }
})

onBeforeUnmount(() => {
  disposed = true
  stop()
})

function measure() {
  const el = video.value
  if (el?.videoWidth && el.videoHeight) ratio.value = el.videoWidth / el.videoHeight
}

async function shoot() {
  const el = video.value
  if (!el || status.value !== 'live' || busy.value) return
  const width = el.videoWidth
  const height = el.videoHeight
  if (!width || !height) return
  busy.value = true
  try {
    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    const context = canvas.getContext('2d')
    if (!context) throw new Error('no canvas')
    context.drawImage(el, 0, 0, width, height)
    const blob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob(resolve, 'image/jpeg', 0.92),
    )
    if (!blob) throw new Error('no blob')
    stop()
    emit('capture', new File([blob], 'camera.jpg', { type: 'image/jpeg' }))
  } catch {
    fail('拍照失敗。可以關掉相機再開一次，或改用系統相機。')
  } finally {
    busy.value = false
  }
}

function onKey(event: KeyboardEvent) {
  if (event.key === 'Escape') emit('cancel')
}
</script>

<template>
  <Teleport to="body">
    <div
      ref="root"
      class="camera"
      role="dialog"
      aria-modal="true"
      aria-label="相機取景"
      tabindex="-1"
      @keydown="onKey"
    >
      <div class="viewport">
        <div class="frame" :style="{ '--ratio': ratio }">
          <video ref="video" class="feed" playsinline muted autoplay @resize="measure"></video>
          <div v-if="status === 'live'" class="guide" aria-hidden="true"></div>
        </div>
        <p v-if="status === 'starting'" class="status">開啟相機中…</p>
        <div v-else-if="status === 'error'" class="status error">
          <p>{{ message }}</p>
          <NButton type="primary" round @click="emit('fallback')">改用系統相機</NButton>
        </div>
      </div>
      <p v-if="status === 'live'" class="tip">整頁放進框裡、拿穩，再按快門</p>
      <div class="bar">
        <NButton round quaternary class="cancel" @click="emit('cancel')">取消</NButton>
        <button
          type="button"
          class="shutter"
          aria-label="拍照"
          :disabled="status !== 'live' || busy"
          @click="shoot"
        ></button>
        <span class="spacer"></span>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.camera {
  position: fixed;
  inset: 0;
  z-index: 3000;
  display: flex;
  flex-direction: column;
  background: #000;
  color: #fff;
}

.viewport {
  position: relative;
  flex: 1;
  min-height: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  container-type: size;
}

/* 依影像比例放到最大：看到的範圍就是拍下來的範圍 */
.frame {
  position: relative;
  width: min(100cqw, 100cqh * var(--ratio));
  aspect-ratio: var(--ratio);
}

.feed {
  display: block;
  width: 100%;
  height: 100%;
}

.guide {
  position: absolute;
  inset: 6% 8%;
  border: 2px solid rgb(255 255 255 / 0.85);
  border-radius: 6px;
  box-shadow: 0 0 0 9999px rgb(0 0 0 / 0.25);
  pointer-events: none;
}

.status {
  position: absolute;
  inset: auto 24px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
  margin: 0;
  text-align: center;
  line-height: 1.6;
}

.status p {
  margin: 0;
}

.tip {
  margin: 0;
  padding: 8px 16px 0;
  text-align: center;
  font-size: 0.95rem;
  color: rgb(255 255 255 / 0.85);
}

.bar {
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  padding: 16px 24px calc(20px + env(safe-area-inset-bottom));
}

.cancel {
  justify-self: start;
  color: #fff;
}

.shutter {
  width: 72px;
  height: 72px;
  border: 4px solid #fff;
  border-radius: 50%;
  background: rgb(255 255 255 / 0.9);
  box-shadow: inset 0 0 0 4px #000;
  cursor: pointer;
}

.shutter:disabled {
  opacity: 0.4;
  cursor: default;
}

.shutter:not(:disabled):active {
  transform: scale(0.94);
}
</style>
