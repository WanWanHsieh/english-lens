<script setup lang="ts">
import { NAlert, NButton, NSpin } from 'naive-ui'

import type { TranslationStatus } from '@/composables/useTranslation'

defineProps<{
  /** 翻譯時用的英文段落 */
  source: string[]
  translations: string[]
  status: TranslationStatus
  error: string | null
  /** 段落改過、譯文過時 */
  stale: boolean
  activeParagraph: number | null
}>()
const emit = defineEmits<{ hover: [paragraph: number | null]; retranslate: [] }>()
const pinned = defineModel<number | null>('pinned', { default: null })

function toggle(index: number) {
  pinned.value = pinned.value === index ? null : index
}
</script>

<template>
  <section class="translation" aria-label="中文翻譯">
    <header class="head">
      <span class="tip">離線模型翻譯（opus-mt-en-zh），僅供參考</span>
      <NButton
        size="small"
        round
        :type="stale ? 'primary' : 'default'"
        :loading="status === 'loading'"
        @click="emit('retranslate')"
      >
        重新翻譯
      </NButton>
    </header>
    <NAlert v-if="stale" type="warning" :show-icon="false">
      文字改過了，按「重新翻譯」更新譯文。
    </NAlert>
    <NAlert v-if="error" type="error" :show-icon="false">{{ error }}</NAlert>
    <NSpin :show="status === 'loading'" description="翻譯中…">
      <p v-if="status === 'done' && translations.length === 0" class="empty">
        沒有可以翻譯的文字。
      </p>
      <ol class="pairs">
        <li v-for="(text, index) in translations" :key="index">
          <button
            type="button"
            class="pair"
            :class="{ active: index === activeParagraph || index === pinned }"
            :aria-pressed="index === pinned"
            @click="toggle(index)"
            @mouseenter="emit('hover', index)"
            @mouseleave="emit('hover', null)"
            @focus="emit('hover', index)"
            @blur="emit('hover', null)"
          >
            <span class="english" lang="en">{{ source[index] }}</span>
            <span class="chinese" lang="zh-Hant-TW">{{ text }}</span>
          </button>
        </li>
      </ol>
    </NSpin>
  </section>
</template>

<style scoped>
.translation {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.head {
  display: flex;
  align-items: center;
  gap: 10px;
}

.tip {
  flex: 1;
  font-size: 0.85rem;
  color: var(--ink-muted);
}

.empty {
  margin: 0;
  color: var(--ink-soft);
}

.pairs {
  display: flex;
  flex-direction: column;
  gap: 14px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.pair {
  display: flex;
  flex-direction: column;
  gap: 4px;
  width: 100%;
  padding: 6px 10px;
  border: 0;
  border-left: 3px solid transparent;
  border-radius: 0 8px 8px 0;
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition:
    border-color 0.12s,
    background-color 0.12s;
}

.pair:hover,
.pair:focus-visible {
  background: var(--accent-tint);
}

.pair.active {
  border-left-color: var(--highlight-strong);
}

.pair.active .english {
  background: var(--highlight);
}

.english {
  font-family: var(--font-reading);
  font-size: 0.95rem;
  line-height: 1.6;
  color: var(--ink-soft);
}

.chinese {
  font-size: 1.05rem;
  line-height: 1.8;
}
</style>
