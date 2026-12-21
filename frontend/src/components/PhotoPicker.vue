<script setup lang="ts">
import { NButton } from 'naive-ui'
import { ref, useTemplateRef } from 'vue'

import CameraCapture from './CameraCapture.vue'

defineProps<{ hasPhoto: boolean }>()
const emit = defineEmits<{ select: [file: File] }>()

const ACCEPT = 'image/jpeg,image/png,image/webp'
const fileInput = useTemplateRef<HTMLInputElement>('fileInput')
const cameraInput = useTemplateRef<HTMLInputElement>('cameraInput')
const dragging = ref(false)
const cameraOpen = ref(false)

// 網頁內即時取景要 HTTPS（或 localhost）和 getUserMedia；不行就用系統相機
function canUseLiveCamera(): boolean {
  return (
    typeof window !== 'undefined' &&
    window.isSecureContext &&
    typeof navigator.mediaDevices?.getUserMedia === 'function'
  )
}

function openCamera() {
  if (canUseLiveCamera()) cameraOpen.value = true
  else cameraInput.value?.click()
}

function onCapture(file: File) {
  cameraOpen.value = false
  emit('select', file)
}

function openSystemCamera() {
  cameraOpen.value = false
  cameraInput.value?.click()
}

function pick(files: FileList | null | undefined) {
  const file = files?.[0]
  if (file && file.type.startsWith('image/')) emit('select', file)
}

function onChange(event: Event) {
  const input = event.target as HTMLInputElement
  pick(input.files)
  input.value = '' // 同一張照片再選一次也要觸發
}

function onDrop(event: DragEvent) {
  dragging.value = false
  pick(event.dataTransfer?.files)
}
</script>

<template>
  <div
    class="picker"
    :class="{ dragging, compact: hasPhoto }"
    @dragover.prevent="dragging = true"
    @dragleave="dragging = false"
    @drop.prevent="onDrop"
  >
    <template v-if="!hasPhoto">
      <span class="corners" aria-hidden="true"><i /><i /><i /><i /></span>
      <span class="sample" aria-hidden="true"><i /><i /><i class="m" /><i /></span>
      <h2 class="hint">把整頁印刷英文拍下來</h2>
    </template>
    <div class="actions">
      <NButton
        :type="hasPhoto ? 'default' : 'primary'"
        round
        :size="hasPhoto ? 'medium' : 'large'"
        class="pick"
        @click="fileInput?.click()"
      >
        <template #icon>
          <svg viewBox="0 0 24 24" class="icon" aria-hidden="true">
            <rect x="4" y="5" width="16" height="14" rx="2" />
            <circle cx="9" cy="10" r="1.5" />
            <path d="M5 17l4.5-4.5L13 16l2.5-2.5L19 17" />
          </svg>
        </template>
        <span class="label">{{ hasPhoto ? '換一張照片' : '選擇照片' }}</span>
      </NButton>
      <NButton round :size="hasPhoto ? 'medium' : 'large'" class="camera" @click="openCamera">
        <template #icon>
          <svg viewBox="0 0 24 24" class="icon" aria-hidden="true">
            <path
              d="M4 8.5A1.5 1.5 0 0 1 5.5 7h2.2l1.1-1.8A1.5 1.5 0 0 1 10.1 4.5h3.8a1.5 1.5 0 0 1 1.3.7L16.3 7h2.2A1.5 1.5 0 0 1 20 8.5v9a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17.5z"
            />
            <circle cx="12" cy="13" r="3.2" />
          </svg>
        </template>
        <span class="label">拍照</span>
      </NButton>
    </div>
    <p v-if="!hasPhoto" class="note">或把照片拖到這裡 ・ JPG、PNG、WebP，10 MB 以內</p>
    <input ref="fileInput" type="file" :accept="ACCEPT" hidden @change="onChange" />
    <input
      ref="cameraInput"
      type="file"
      :accept="ACCEPT"
      capture="environment"
      hidden
      @change="onChange"
    />
    <CameraCapture
      v-if="cameraOpen"
      @capture="onCapture"
      @cancel="cameraOpen = false"
      @fallback="openSystemCamera"
    />
  </div>
</template>

<style scoped>
.picker {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
  padding: 48px 24px;
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
  background: var(--surface);
  text-align: center;
  transition: background 0.15s;
}

.picker:not(.compact):hover,
.picker.dragging {
  background: var(--accent-tint);
}

.picker.compact {
  flex-direction: row;
  justify-content: flex-start;
  padding: 0;
  border: none;
  background: none;
}

/* 取景框四角：和標誌、照片同一個形狀 */
.corners {
  position: absolute;
  inset: 14px;
  pointer-events: none;
  --c: var(--ink-muted);
}

.picker:hover .corners,
.dragging .corners {
  --c: var(--accent);
}

.corners i {
  position: absolute;
  width: 22px;
  height: 22px;
  border: 2px solid var(--c);
  transition: border-color 0.15s;
}

.corners i:nth-child(1) {
  left: 0;
  top: 0;
  border-right: 0;
  border-bottom: 0;
  border-top-left-radius: 8px;
}

.corners i:nth-child(2) {
  right: 0;
  top: 0;
  border-left: 0;
  border-bottom: 0;
  border-top-right-radius: 8px;
}

.corners i:nth-child(3) {
  left: 0;
  bottom: 0;
  border-right: 0;
  border-top: 0;
  border-bottom-left-radius: 8px;
}

.corners i:nth-child(4) {
  right: 0;
  bottom: 0;
  border-left: 0;
  border-top: 0;
  border-bottom-right-radius: 8px;
}

/* 示意紙張：一行朱紅，就是「正在念」 */
.sample {
  display: grid;
  gap: 7px;
  width: 92px;
  padding: 14px 12px;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: var(--bg);
}

.sample i {
  display: block;
  height: 4px;
  border-radius: 2px;
  background: var(--line-strong);
}

.sample i:nth-child(2) {
  width: 70%;
}

.sample i.m {
  width: 85%;
  background: var(--reading-mark);
}

.hint {
  margin: 0;
  font-family: var(--font-display);
  font-size: 1.25rem;
  font-weight: 600;
  color: var(--ink);
}

.note {
  margin: 0;
  font-size: 0.82rem;
  color: var(--ink-muted);
}

.actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 12px;
}

.icon {
  width: 18px;
  height: 18px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

/* 手機：拍照才是主要動作，放前面 */
@media (pointer: coarse) {
  .picker:not(.compact) .camera {
    order: -1;
  }
}

@media (width <= 900px) {
  .picker:not(.compact) {
    padding: 32px 16px;
  }

  /* 頁首空間小：只留圖示 */
  .compact .actions {
    flex-wrap: nowrap;
    gap: 8px;
  }

  .compact .label {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }

  .compact :deep(.n-button) {
    width: 44px;
    height: 44px;
    padding: 0;
  }

  .compact :deep(.n-button__icon) {
    margin: 0;
  }
}
</style>
