<script setup lang="ts">
import { NButton, NInput, NTag } from 'naive-ui'

import type { EngineName } from '@/api/types'

defineProps<{ activeParagraph: number | null; edited: boolean; engine: EngineName }>()
const emit = defineEmits<{ hover: [paragraph: number | null]; reset: [] }>()
const paragraphs = defineModel<string[]>({ required: true })

const ENGINE_LABELS: Record<EngineName, string> = {
  auto: '自動',
  crnn: '我的模型',
  tesseract: 'Tesseract',
}

function update(index: number, value: string) {
  const next = [...paragraphs.value]
  next[index] = value
  paragraphs.value = next
}
</script>

<template>
  <section class="editor" aria-label="辨識結果">
    <header class="head">
      <h2>辨識結果</h2>
      <NTag size="small" :bordered="false" round>
        {{ ENGINE_LABELS[engine] }}
      </NTag>
      <span class="tip">辨識錯的地方可以直接修改</span>
      <NButton v-if="edited" size="small" quaternary @click="emit('reset')">還原</NButton>
    </header>
    <p v-if="paragraphs.length === 0" class="empty">
      照片裡沒有找到文字，換一張清楚一點的照片試試。
    </p>
    <div
      v-for="(text, index) in paragraphs"
      :key="index"
      class="paragraph"
      :class="{ active: index === activeParagraph }"
      @mouseenter="emit('hover', index)"
      @mouseleave="emit('hover', null)"
    >
      <NInput
        :value="text"
        type="textarea"
        :autosize="{ minRows: 1 }"
        :aria-label="`第 ${index + 1} 段`"
        class="text"
        @update:value="update(index, $event)"
        @focus="emit('hover', index)"
        @blur="emit('hover', null)"
      />
    </div>
  </section>
</template>

<style scoped>
.editor {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.head {
  display: flex;
  align-items: baseline;
  gap: 10px;
}

h2 {
  margin: 0;
  font-size: 1.1rem;
  font-weight: 600;
}

.tip {
  flex: 1;
  font-size: 0.85rem;
  color: var(--ink-muted);
}

.empty {
  color: var(--ink-soft);
}

.paragraph {
  border-left: 3px solid transparent;
  padding-left: 8px;
  transition: border-color 0.12s;
}

.paragraph.active {
  border-left-color: var(--highlight-strong);
}

/* 自動長高靠隱藏的 mirror 量高度：字型要和 textarea 一致，否則高度算錯會出現捲軸 */
.text :deep(textarea),
.text :deep(.n-input__textarea-mirror) {
  font-family: var(--font-reading);
  font-size: 1.05rem;
  line-height: 1.7;
}
</style>
