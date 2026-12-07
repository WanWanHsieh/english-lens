<script setup lang="ts">
import { computed, nextTick, useTemplateRef, watch } from 'vue'

import type { Sentence } from '@/utils/sentences'
import { tokenize } from '@/utils/words'

export interface WordPick {
  sentence: number
  token: number
  text: string
}

const props = defineProps<{
  sentences: readonly Sentence[]
  current: number | null
  selected: WordPick | null
}>()
const emit = defineEmits<{ select: [index: number]; word: [pick: WordPick] }>()

const byParagraph = computed(() => {
  const groups: Sentence[][] = []
  for (const sentence of props.sentences) (groups[sentence.paragraph] ??= []).push(sentence)
  return groups.filter(Boolean)
})

const tokens = computed(() => props.sentences.map((sentence) => tokenize(sentence.text)))

function isSelected(sentence: number, token: number): boolean {
  return props.selected?.sentence === sentence && props.selected.token === token
}

const root = useTemplateRef<HTMLElement>('root')

// 念到的句子捲到看得見的地方（只在跑出畫面時才捲，避免畫面一直跳）
watch(
  () => props.current,
  async (index) => {
    if (index === null) return
    await nextTick()
    const element = root.value?.querySelector<HTMLElement>(`[data-sentence="${index}"]`)
    element?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' })
  },
)
</script>

<template>
  <div ref="root" class="reading" lang="en">
    <!-- 點單字查字典；點字與字之間（標點、空白）或用鍵盤 Enter 從那句開始念。
         朗讀時照片上跟著標亮正在念的段落；不用 hover，觸控裝置上 mouseleave 不一定觸發 -->
    <p v-for="group in byParagraph" :key="group[0]!.paragraph">
      <template v-for="sentence in group" :key="sentence.index">
        <span
          class="sentence"
          :class="{ current: sentence.index === current }"
          :data-sentence="sentence.index"
          role="button"
          tabindex="0"
          :aria-current="sentence.index === current ? 'true' : undefined"
          title="點單字查字典；點標點或按 Enter 從這句開始念"
          @click="emit('select', sentence.index)"
          @keydown.enter.prevent="emit('select', sentence.index)"
          @keydown.space.prevent="emit('select', sentence.index)"
          ><template v-for="(token, t) in tokens[sentence.index]" :key="t"
            ><span
              v-if="token.isWord"
              class="word"
              :class="{ selected: isSelected(sentence.index, t) }"
              @click.stop="emit('word', { sentence: sentence.index, token: t, text: token.text })"
              >{{ token.text }}</span
            ><template v-else>{{ token.text }}</template></template
          ></span
        >{{ ' ' }}
      </template>
    </p>
  </div>
</template>

<style scoped>
.reading {
  font-family: var(--font-reading);
  font-size: 1.15rem;
  line-height: 1.85;
  color: var(--ink);
}

p {
  margin: 0 0 1em;
}

.sentence {
  border-radius: 4px;
  cursor: pointer;
  transition: background-color 0.15s;
  box-decoration-break: clone;
  -webkit-box-decoration-break: clone;
}

.sentence:hover {
  background: var(--accent-tint);
}

.sentence:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}

.sentence.current {
  background: var(--highlight);
}

.word {
  border-radius: 3px;
  cursor: help;
}

.word:hover {
  text-decoration: underline;
  text-decoration-color: var(--accent);
  text-underline-offset: 3px;
}

.word.selected {
  background: var(--accent);
  color: #fff;
}
</style>
