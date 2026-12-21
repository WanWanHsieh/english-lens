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

/** 句數進度：句子不多時一句一格，太多就改成一條連續的線 */
const MAX_TICKS = 16
const ticks = computed(() =>
  props.total <= MAX_TICKS
    ? Array.from({ length: props.total }, (_, i) =>
        i < props.index ? 'done' : i === props.index ? 'now' : '',
      )
    : null,
)
const progress = computed(() => `${((props.index + 1) / Math.max(props.total, 1)) * 100}%`)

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
      <span class="progress" aria-hidden="true">
        <template v-if="ticks">
          <i v-for="(tick, i) in ticks" :key="i" :class="tick" />
        </template>
        <span v-else class="bar"><span :style="{ width: progress }" /></span>
      </span>
      <span class="status">
        <span class="wave" aria-hidden="true"><i /><i /><i /><i /></span>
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
      <NButton quaternary round class="step" :disabled="index === 0" @click="emit('previous')">
        <template #icon>
          <svg viewBox="0 0 24 24" class="chev" aria-hidden="true"><path d="M15 5l-7 7 7 7" /></svg>
        </template>
        上一句
      </NButton>
      <NButton
        type="primary"
        circle
        size="large"
        class="play"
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
      <NButton
        quaternary
        round
        icon-placement="right"
        class="step"
        :disabled="index >= total - 1"
        @click="emit('next')"
      >
        <template #icon>
          <svg viewBox="0 0 24 24" class="chev" aria-hidden="true"><path d="M9 5l7 7-7 7" /></svg>
        </template>
        下一句
      </NButton>
    </nav>
  </section>
</template>

<style scoped>
.sentence-card {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 20px 24px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--surface);
  box-shadow: var(--shadow-float);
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
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  font-size: 0.8rem;
  color: var(--ink-muted);
}

.count {
  flex: none;
  font-weight: 600;
  letter-spacing: 0.02em;
  color: var(--ink);
}

.of {
  font-weight: 400;
  color: var(--ink-muted);
}

/* 句數進度：念過的墨綠、正在念的朱紅 */
.progress {
  display: flex;
  flex: 1;
  gap: 3px;
  max-width: 160px;
}

.progress i {
  flex: 1;
  height: 3px;
  border-radius: 2px;
  background: var(--line-strong);
}

.progress i.done {
  background: var(--accent);
}

.progress i.now {
  background: var(--reading-mark);
}

.bar {
  flex: 1;
  height: 3px;
  border-radius: 2px;
  background: var(--line-strong);
  overflow: hidden;
}

.bar span {
  display: block;
  height: 100%;
  background: var(--reading-mark);
  transition: width 0.25s;
}

.status {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: 8px;
  font-weight: 500;
  color: var(--ink-muted);
}

.playing .status {
  color: var(--reading-mark);
}

/* 朗讀中：四條會跳的聲波 */
.wave {
  display: inline-flex;
  align-items: flex-end;
  gap: 2px;
  height: 14px;
}

.wave i {
  width: 3px;
  height: 5px;
  border-radius: 2px;
  background: currentColor;
}

.playing .wave i {
  animation: wave 1s ease-in-out infinite;
}

.wave i:nth-child(2) {
  animation-delay: 0.15s;
}

.wave i:nth-child(3) {
  animation-delay: 0.3s;
}

.wave i:nth-child(4) {
  animation-delay: 0.45s;
}

@keyframes wave {
  50% {
    height: 14px;
  }
}

.crop {
  position: relative;
  overflow: hidden;
  border-radius: var(--radius-sm);
  background: var(--sunk);
}

.crop img {
  position: absolute;
  max-width: none;
  height: auto;
  user-select: none;
  filter: contrast(1.05) brightness(1.03);
}

/* 放大圖裡這句的範圍：朱紅淡底＋底線 */
.mark {
  position: absolute;
  border-radius: 3px;
  background: var(--reading-tint);
  box-shadow: inset 0 -2px 0 var(--reading-mark);
  pointer-events: none;
}

.english {
  margin: 0;
  font-family: var(--font-reading);
  font-size: clamp(1.4rem, 2.2vw, 1.75rem);
  line-height: 1.5;
  color: var(--ink);
}

.word {
  padding: 0 4px;
  margin: 0 -4px;
  border-radius: 5px;
  background: var(--reading-tint);
  color: var(--reading-mark);
}

.chinese {
  margin: 0;
  padding-left: 12px;
  border-left: 2px solid var(--line-strong);
  font-size: 0.95rem;
  line-height: 1.75;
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
  padding-top: 8px;
  border-top: 1px solid var(--line);
}

.step {
  min-width: 96px;
}

.play {
  width: 56px;
  height: 56px;
}

.icon {
  width: 22px;
  height: 22px;
  fill: currentColor;
}

.chev {
  width: 18px;
  height: 18px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

/* 手機：固定在畫面底部，拇指按得到；照片上已有底線，放大圖收起來 */
@media (width <= 900px) {
  .sentence-card {
    position: fixed;
    left: 0;
    right: 0;
    bottom: 0;
    z-index: 10;
    gap: 12px;
    padding: 10px 16px calc(12px + env(safe-area-inset-bottom));
    border-width: 1px 0 0;
    border-radius: var(--radius-lg) var(--radius-lg) 0 0;
    box-shadow: 0 -12px 32px -12px rgb(31 36 33 / 28%);
    max-height: 50vh;
    overflow-y: auto;
  }

  .sentence-card::before {
    content: '';
    align-self: center;
    width: 36px;
    height: 4px;
    border-radius: 2px;
    background: var(--line-strong);
  }

  .crop {
    display: none;
  }

  .english {
    font-size: 1.25rem;
  }

  .chinese {
    font-size: 0.875rem;
    line-height: 1.65;
  }

  .buttons {
    padding-top: 0;
    border-top: 0;
  }
}

@media (prefers-reduced-motion: reduce) {
  .sentence-card,
  .playing .wave i,
  .shimmer {
    animation: none;
  }

  .wave i {
    height: 9px;
  }
}
</style>
