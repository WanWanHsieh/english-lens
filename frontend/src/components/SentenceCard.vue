<script setup lang="ts">
import { NButton } from 'naive-ui'
import { computed } from 'vue'

import type { Box } from '@/api/types'
import type { SpeechState } from '@/composables/useSpeech'

const props = defineProps<{
  photoUrl: string
  /** 照片（辨識座標）的尺寸 */
  size: { width: number; height: number }
  /** 這句在照片上的外框；對不回照片時是 null，不顯示放大圖 */
  crop: Box | null
  /** 這句在照片上的幾塊（放大圖裡塗螢光筆） */
  marks: Box[]
  text: string
  /** 念到的單字在句子裡的位置 */
  word: { start: number; end: number } | null
  chinese: string | undefined
  translating: boolean
  failed: boolean
  state: SpeechState
  /** 第幾句（從 0 開始）、共幾句 */
  index: number
  total: number
}>()
const emit = defineEmits<{
  previous: []
  next: []
  toggle: []
  retry: []
}>()

/** 外框內的位置換成百分比 */
function within(box: Box, frame: Box) {
  return {
    left: `${((box.left - frame.left) / frame.width) * 100}%`,
    top: `${((box.top - frame.top) / frame.height) * 100}%`,
    width: `${(box.width / frame.width) * 100}%`,
    height: `${(box.height / frame.height) * 100}%`,
  }
}

/** 放大圖：整張照片放大後平移，讓外框剛好填滿卡片寬度 */
const cropView = computed(() => {
  const box = props.crop
  if (!box || box.width <= 0 || box.height <= 0) return null
  return {
    frame: { aspectRatio: `${box.width} / ${box.height}` },
    image: {
      width: `${(props.size.width / box.width) * 100}%`,
      left: `${(-box.left / box.width) * 100}%`,
      top: `${(-box.top / box.height) * 100}%`,
    },
    marks: props.marks.map((mark) => within(mark, box)),
  }
})

const parts = computed(() => {
  const { text, word } = props
  if (!word || word.end > text.length) return { before: text, word: '', after: '' }
  return {
    before: text.slice(0, word.start),
    word: text.slice(word.start, word.end),
    after: text.slice(word.end),
  }
})
</script>

<template>
  <section class="sentence-card" :class="state" aria-label="目前這句">
    <header class="head">
      <span class="count"
        >第 {{ index + 1 }} 句<span class="of"> / {{ total }}</span></span
      >
      <span class="status">
        <span class="pulse" aria-hidden="true" />
        {{ state === 'playing' ? '朗讀中' : '已暫停' }}
      </span>
    </header>

    <div v-if="cropView" class="crop" :style="cropView.frame">
      <img :src="photoUrl" alt="" draggable="false" :style="cropView.image" />
      <span v-for="(mark, part) in cropView.marks" :key="part" class="mark" :style="mark" />
    </div>

    <p class="english" lang="en">
      {{ parts.before }}<mark v-if="parts.word" class="word">{{ parts.word }}</mark
      >{{ parts.after }}
    </p>

    <!-- 只有中文設為 live：單字標紅每個字都在變，整張卡設 live 螢幕閱讀器會一直重讀 -->
    <p v-if="chinese !== undefined" class="chinese" aria-live="polite">{{ chinese }}</p>
    <p v-else-if="failed" class="chinese muted">
      翻譯失敗
      <NButton size="tiny" quaternary @click="emit('retry')">再試一次</NButton>
    </p>
    <p v-else-if="translating" class="chinese muted">
      <span class="shimmer">翻譯中…</span>
    </p>

    <nav class="buttons" aria-label="切換句子">
      <NButton quaternary round :disabled="index === 0" @click="emit('previous')">
        ‹ 上一句
      </NButton>
      <NButton
        type="primary"
        circle
        size="large"
        :aria-label="state === 'playing' ? '暫停' : '繼續'"
        @click="emit('toggle')"
      >
        <svg v-if="state === 'playing'" viewBox="0 0 24 24" class="icon" aria-hidden="true">
          <rect x="6" y="5" width="4" height="14" rx="1.5" />
          <rect x="14" y="5" width="4" height="14" rx="1.5" />
        </svg>
        <svg v-else viewBox="0 0 24 24" class="icon" aria-hidden="true">
          <path
            d="M8 5.5v13a1 1 0 0 0 1.5.86l10.5-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5z"
          />
        </svg>
      </NButton>
      <NButton quaternary round :disabled="index >= total - 1" @click="emit('next')">
        下一句 ›
      </NButton>
    </nav>
  </section>
</template>

<style scoped>
.sentence-card {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 16px 20px 12px;
  border-radius: var(--radius-md);
  background: var(--surface);
  box-shadow:
    0 1px 2px rgb(0 0 0 / 5%),
    0 8px 24px -12px rgb(31 95 91 / 22%);
  animation: rise 0.25s ease-out;
}

@keyframes rise {
  from {
    opacity: 0;
    transform: translateY(6px);
  }
}

.head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  font-size: 0.8rem;
  letter-spacing: 0.04em;
  color: var(--ink-muted);
}

.count {
  font-weight: 600;
  color: var(--accent);
}

.of {
  font-weight: 400;
  color: var(--ink-muted);
}

.status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.pulse {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--ink-muted);
}

.playing .pulse {
  background: var(--reading-mark);
  animation: pulse 1.2s ease-in-out infinite;
}

@keyframes pulse {
  50% {
    opacity: 0.3;
    transform: scale(0.7);
  }
}

.crop {
  position: relative;
  overflow: hidden;
  border-radius: 10px;
  background: var(--bg);
  box-shadow: inset 0 0 0 1px var(--line-strong);
}

.crop img {
  position: absolute;
  max-width: none;
  height: auto;
  user-select: none;
  filter: contrast(1.05) brightness(1.03);
}

/* 放大圖裡這句的範圍：螢光筆 */
.mark {
  position: absolute;
  border-radius: 4px;
  background: var(--reading-mark);
  opacity: 0.12;
  mix-blend-mode: multiply;
  pointer-events: none;
}

.english {
  margin: 0;
  font-family: var(--font-reading);
  font-size: 1.35rem;
  line-height: 1.55;
  color: var(--ink);
}

.word {
  padding: 0 3px;
  margin: 0 -3px;
  border-radius: 5px;
  background: rgb(200 48 43 / 12%);
  color: var(--reading-mark);
}

.chinese {
  margin: 0;
  padding-left: 12px;
  border-left: 3px solid var(--accent-tint);
  font-size: 1rem;
  line-height: 1.6;
  color: var(--ink-soft);
}

.muted {
  color: var(--ink-muted);
  font-size: 0.9rem;
}

.shimmer {
  animation: fade 1.2s ease-in-out infinite;
}

@keyframes fade {
  50% {
    opacity: 0.4;
  }
}

.buttons {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 10px;
  border-top: 1px solid rgb(35 38 43 / 7%);
}

.icon {
  width: 20px;
  height: 20px;
  fill: currentColor;
}

@media (prefers-reduced-motion: reduce) {
  .sentence-card,
  .playing .pulse,
  .shimmer {
    animation: none;
  }
}
</style>
