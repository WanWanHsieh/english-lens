<script setup lang="ts">
import { NAlert, NButton, NSwitch } from 'naive-ui'

import type { TranslationStatus } from '@/composables/useTranslation'

defineProps<{
  status: TranslationStatus
  error: string | null
  /** 文字改過、譯文過時 */
  stale: boolean
}>()
const emit = defineEmits<{ retranslate: [] }>()
/** 每段下面顯示中文 */
const enabled = defineModel<boolean>('enabled', { required: true })
</script>

<template>
  <section class="translation-bar" aria-label="中文翻譯">
    <div class="toggle">
      <NSwitch v-model:value="enabled" size="small" aria-label="顯示中文" />
      <!-- NSwitch 不是原生 input，包在 label 裡點文字不會切換，自己接 -->
      <span class="label" @click="enabled = !enabled">顯示中文</span>
      <span class="tip">離線模型翻譯（opus-mt-en-zh），僅供參考</span>
    </div>
    <template v-if="enabled">
      <p v-if="status === 'loading'" class="loading" role="status">翻譯中…</p>
      <NAlert v-else-if="error" type="error" :show-icon="false">
        {{ error }}
        <NButton size="tiny" quaternary type="primary" @click="emit('retranslate')"
          >再試一次</NButton
        >
      </NAlert>
      <NAlert v-else-if="stale" type="warning" :show-icon="false">
        文字改過了，中文先隱藏。
        <NButton size="tiny" type="primary" @click="emit('retranslate')">重新翻譯</NButton>
      </NAlert>
    </template>
  </section>
</template>

<style scoped>
.translation-bar {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.toggle {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 10px;
  min-height: 44px;
}

.label {
  font-size: 0.9rem;
  font-weight: 500;
  cursor: pointer;
}

.tip {
  font-size: 0.78rem;
  color: var(--ink-muted);
}

.loading {
  margin: 0;
  font-size: 0.9rem;
  color: var(--ink-soft);
}
</style>
