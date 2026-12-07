<script setup lang="ts">
import { NButton, NRadioButton, NRadioGroup, NSlider } from 'naive-ui'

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
      <NButton type="primary" round @click="emit('toggle')">
        {{ state === 'playing' ? '暫停' : state === 'paused' ? '繼續' : '朗讀全文' }}
      </NButton>
      <NButton v-if="state !== 'idle'" round secondary @click="emit('stop')">停止</NButton>
      <NRadioGroup v-model:value="accent" size="small" name="accent" class="accent">
        <NRadioButton value="en-US">美式</NRadioButton>
        <NRadioButton value="en-GB">英式</NRadioButton>
      </NRadioGroup>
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
.reader-controls {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--line-strong);
}

.row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.accent {
  margin-left: auto;
}

.rate {
  display: grid;
  grid-template-columns: auto 1fr 3em;
  align-items: center;
  gap: 12px;
  font-size: 0.9rem;
  color: var(--ink-soft);
}

.value {
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.voice {
  margin: 0;
  font-size: 0.8rem;
  color: var(--ink-muted);
}
</style>
