<script setup lang="ts">
import { NButton } from 'naive-ui'
import { ref, useTemplateRef } from 'vue'

defineProps<{ hasPhoto: boolean }>()
const emit = defineEmits<{ select: [file: File] }>()

const ACCEPT = 'image/jpeg,image/png,image/webp'
const fileInput = useTemplateRef<HTMLInputElement>('fileInput')
const cameraInput = useTemplateRef<HTMLInputElement>('cameraInput')
const dragging = ref(false)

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
    <p v-if="!hasPhoto" class="hint">把整頁印刷英文拍下來，或把照片拖到這裡</p>
    <div class="actions">
      <NButton :type="hasPhoto ? 'default' : 'primary'" round @click="fileInput?.click()">
        {{ hasPhoto ? '換一張照片' : '選擇照片' }}
      </NButton>
      <NButton round secondary @click="cameraInput?.click()">拍照</NButton>
    </div>
    <p v-if="!hasPhoto" class="note">JPG、PNG、WebP，10 MB 以內</p>
    <input ref="fileInput" type="file" :accept="ACCEPT" hidden @change="onChange" />
    <input
      ref="cameraInput"
      type="file"
      :accept="ACCEPT"
      capture="environment"
      hidden
      @change="onChange"
    />
  </div>
</template>

<style scoped>
.picker {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 40px 20px;
  border: 1.5px dashed var(--line-strong);
  border-radius: var(--radius-md);
  background: var(--surface);
  text-align: center;
  transition:
    border-color 0.15s,
    background 0.15s;
}

.picker.compact {
  flex-direction: row;
  justify-content: flex-start;
  padding: 0;
  border: none;
  background: none;
}

.picker.dragging {
  border-color: var(--accent);
  background: var(--accent-tint);
}

.hint {
  margin: 0;
  font-size: 1.05rem;
  color: var(--ink);
}

.note {
  margin: 0;
  font-size: 0.85rem;
  color: var(--ink-muted);
}

.actions {
  display: flex;
  gap: 8px;
}
</style>
