<script setup lang="ts">
import { NButton, NSlider } from 'naive-ui'

import { type Accent, MAX_RATE, MIN_RATE, type SpeechState } from '@/composables/useSpeech'

defineProps<{
  state: SpeechState
  voiceName: string | null
  accentFallback: boolean
}>()
const emit = defineEmits<{ toggle: []; stop: [] }>()
const accent = defineModel<Accent>('accent', { required: true })
const rate = defineModel<number>('rate', { required: true })

const formatRate = (value: number) => `${value.toFixed(1)}×`
</script>

<template>
  <div class="reader-controls" role="group" aria-label="朗讀控制">
    <div class="row">
      <NButton
        type="primary"
        circle
        size="large"
        class="play"
        :aria-label="state === 'playing' ? '暫停' : state === 'paused' ? '繼續' : '朗讀全文'"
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
      <span v-if="state === 'idle'" class="label">朗讀全文</span>
      <NButton v-else quaternary round @click="emit('stop')">停止</NButton>
      <div class="seg" role="group" aria-label="口音">
        <button type="button" :aria-pressed="accent === 'en-US'" @click="accent = 'en-US'">
          美式
        </button>
        <button type="button" :aria-pressed="accent === 'en-GB'" @click="accent = 'en-GB'">
          英式
        </button>
      </div>
    </div>
    <label class="rate">
      <span>速度</span>
      <NSlider
        v-model:value="rate"
        :min="MIN_RATE"
        :max="MAX_RATE"
        :step="0.1"
        :format-tooltip="formatRate"
        aria-label="朗讀速度"
      />
      <span class="value">{{ formatRate(rate) }}</span>
    </label>
    <p class="voice">
      <template v-if="voiceName">
        語音：{{ voiceName }}
        <span v-if="accentFallback"
          >（這台裝置沒有{{ accent === 'en-US' ? '美式' : '英式' }}語音）</span
        >
      </template>
      <template v-else>這台裝置沒有英文語音，會用瀏覽器預設的聲音念。</template>
    </p>
  </div>
</template>

<style scoped>
/* 播放器區：紙色底，和下面的全文分開 */
.reader-controls {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 16px 24px;
  border-bottom: 1px solid var(--line);
  background: var(--bg);
}

.row {
  display: flex;
  align-items: center;
  gap: 12px;
}

.play {
  width: 48px;
  height: 48px;
}

.icon {
  width: 20px;
  height: 20px;
  fill: currentColor;
}

.label {
  font-weight: 500;
  color: var(--ink);
}

.seg {
  display: inline-flex;
  margin-left: auto;
  padding: 3px;
  border-radius: var(--radius-pill);
  background: var(--sunk);
}

.seg button {
  min-height: 36px;
  padding: 0 16px;
  border: 0;
  border-radius: var(--radius-pill);
  background: transparent;
  font: inherit;
  font-size: 0.875rem;
  color: var(--ink-soft);
  cursor: pointer;
}

.seg button[aria-pressed='true'] {
  background: var(--surface);
  color: var(--ink);
  font-weight: 600;
  box-shadow: 0 1px 2px rgb(31 36 33 / 14%);
}

.rate {
  display: grid;
  grid-template-columns: auto 1fr 3em;
  align-items: center;
  gap: 12px;
  min-height: 36px;
  font-size: 0.875rem;
  color: var(--ink-soft);
}

.value {
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.voice {
  margin: 0;
  font-size: 0.78rem;
  color: var(--ink-muted);
}

@media (width <= 900px) {
  .reader-controls {
    padding: 12px 16px;
  }

  .seg button {
    padding: 0 12px;
  }
}
</style>
