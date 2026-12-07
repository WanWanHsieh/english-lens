<script setup lang="ts">
import { NButton, NSpin, NTag, NTooltip } from 'naive-ui'
import { computed } from 'vue'

import type { LookupResponse } from '@/api/types'
import type { LookupStatus } from '@/composables/useLookup'
import type { Accent } from '@/composables/useSpeech'
import { wordKey } from '@/utils/words'

const props = defineProps<{
  word: string
  status: LookupStatus
  entry: LookupResponse | null
  error: string | null
  hasUs: boolean
  hasUk: boolean
}>()
const emit = defineEmits<{ say: [accent: Accent]; readFrom: []; close: [] }>()

const showLemma = computed(() => props.entry !== null && props.entry.lemma !== wordKey(props.word))
const ipaLabel = computed(() => (props.entry?.ipa_accent === 'us' ? '美式' : '英式'))
const sourceLabel = computed(() =>
  props.entry?.source === 'toeic-app' ? '多益單字（手工整理）' : 'ECDICT 開源字典',
)
</script>

<template>
  <section class="card" aria-live="polite" :aria-label="`單字 ${word}`">
    <header class="head">
      <h3 lang="en">{{ word }}</h3>
      <span v-if="showLemma" class="lemma"
        >原形 <b lang="en">{{ entry!.lemma }}</b></span
      >
      <NButton
        quaternary
        circle
        size="small"
        aria-label="關閉"
        class="close"
        @click="emit('close')"
      >
        ×
      </NButton>
    </header>

    <div class="sounds">
      <NButton size="small" secondary round @click="emit('say', 'en-US')">🔊 美式</NButton>
      <NButton size="small" secondary round @click="emit('say', 'en-GB')">🔊 英式</NButton>
      <span v-if="!hasUk || !hasUs" class="hint">
        這台裝置沒有{{ hasUs ? '英式' : '美式' }}語音，會用其他英文語音念
      </span>
    </div>

    <NSpin v-if="status === 'loading'" size="small" class="loading" />
    <p v-else-if="status === 'error'" class="message">{{ error }}</p>
    <p v-else-if="status === 'missing'" class="message">
      字典裡查不到這個字。可能是人名、專有名詞，或辨識錯字；可以到「修正文字」改正。
    </p>
    <template v-else-if="entry">
      <dl class="phonetics">
        <template v-if="entry.kk">
          <dt>KK</dt>
          <dd>
            <span class="symbols">{{ entry.kk }}</span>
            <NTooltip v-if="entry.kk_approx">
              <template #trigger>
                <NTag size="tiny" :bordered="false" type="warning">近似</NTag>
              </template>
              由英式 IPA 自動換算，英美念法不同的字可能不準
            </NTooltip>
          </dd>
        </template>
        <template v-if="entry.ipa">
          <dt>IPA</dt>
          <dd>
            <span class="symbols">/{{ entry.ipa }}/</span>
            <span class="accent">{{ ipaLabel }}</span>
          </dd>
        </template>
      </dl>
      <ol v-if="entry.meanings.length" class="meanings">
        <li v-for="(meaning, index) in entry.meanings" :key="index">{{ meaning }}</li>
      </ol>
      <p v-else class="message">字典裡沒有中文解釋。</p>
    </template>

    <footer class="foot">
      <span v-if="entry" class="source">資料：{{ sourceLabel }}</span>
      <NButton size="small" quaternary type="primary" @click="emit('readFrom')">
        ▶ 從這句開始念
      </NButton>
    </footer>
  </section>
</template>

<style scoped>
.card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px 16px;
  border: 1px solid var(--line-strong);
  border-radius: 12px;
  background: #fffdf5;
  box-shadow: 0 4px 16px rgb(0 0 0 / 8%);
}

.head {
  display: flex;
  align-items: baseline;
  gap: 10px;
}

h3 {
  margin: 0;
  font-family: var(--font-reading);
  font-size: 1.5rem;
  font-weight: 600;
}

.lemma {
  font-size: 0.85rem;
  color: var(--ink-soft);
}

.close {
  margin-left: auto;
  font-size: 1.1rem;
}

.sounds {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.hint {
  font-size: 0.75rem;
  color: var(--ink-muted);
}

.loading {
  align-self: flex-start;
}

.message {
  margin: 0;
  font-size: 0.9rem;
  color: var(--ink-soft);
}

.phonetics {
  display: grid;
  grid-template-columns: 3em 1fr;
  gap: 4px 8px;
  margin: 0;
  align-items: center;
}

dt {
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--ink-muted);
}

dd {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
}

.symbols {
  font-family: 'Lucida Sans Unicode', 'Segoe UI', 'Arial Unicode MS', sans-serif;
  font-size: 1.05rem;
}

.accent {
  font-size: 0.75rem;
  color: var(--ink-muted);
}

.meanings {
  margin: 0;
  padding-left: 1.4em;
  line-height: 1.6;
}

.foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.source {
  font-size: 0.75rem;
  color: var(--ink-muted);
}
</style>
