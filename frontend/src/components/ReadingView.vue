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
  /** 正在只念哪一段（按段落喇叭開始的）；沒有就是 null */
  speaking?: number | null
  /** 每段的中文（索引同段號）；不顯示中文時是 null */
  translations?: readonly string[] | null
  /** 點中文釘住的段落：照片上跟著標亮 */
  pinned?: number | null
}>()
const emit = defineEmits<{
  select: [index: number]
  word: [pick: WordPick]
  paragraph: [index: number]
  pin: [index: number]
}>()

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
    <div v-for="group in byParagraph" :key="group[0]!.paragraph" class="paragraph">
      <div class="text">
        <p>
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
                  @click.stop="
                    emit('word', { sentence: sentence.index, token: t, text: token.text })
                  "
                  >{{ token.text }}</span
                ><template v-else>{{ token.text }}</template></template
              ></span
            >{{ ' ' }}
          </template>
        </p>
        <!-- 中文：點一下在照片上標出這段，再點一下取消 -->
        <p
          v-if="translations?.[group[0]!.paragraph]"
          class="chinese"
          :class="{ pinned: pinned === group[0]!.paragraph }"
          lang="zh-Hant-TW"
          role="button"
          tabindex="0"
          :aria-pressed="pinned === group[0]!.paragraph"
          @click="emit('pin', group[0]!.paragraph)"
          @keydown.enter.prevent="emit('pin', group[0]!.paragraph)"
          @keydown.space.prevent="emit('pin', group[0]!.paragraph)"
        >
          {{ translations[group[0]!.paragraph] }}
        </p>
      </div>
      <!-- 只念這一段，念完就停；正在念這段時變成停止 -->
      <button
        type="button"
        class="speak"
        :class="{ active: speaking === group[0]!.paragraph }"
        :aria-label="speaking === group[0]!.paragraph ? '停止念這段' : '念這段'"
        :title="speaking === group[0]!.paragraph ? '停止' : '只念這段'"
        @click="emit('paragraph', group[0]!.paragraph)"
      >
        {{ speaking === group[0]!.paragraph ? '⏹' : '🔊' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.reading {
  font-family: var(--font-reading);
  font-size: 1.15rem;
  line-height: 1.85;
  color: var(--ink);
}

.paragraph {
  display: flex;
  align-items: flex-start;
  gap: 0.5rem;
  margin: 0 0 1em;
}

.text {
  flex: 1;
  min-width: 0;
}

p {
  margin: 0;
}

.chinese {
  margin-top: 2px;
  padding-left: 8px;
  border-left: 3px solid transparent;
  font-family: var(--font-ui, inherit);
  font-size: 0.95rem;
  line-height: 1.7;
  color: var(--ink-soft);
  cursor: pointer;
}

.chinese.pinned {
  border-left-color: var(--highlight-strong);
  color: var(--ink);
}

.chinese:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}

.speak {
  flex: none;
  width: 2.25rem;
  height: 2.25rem;
  border: 1px solid var(--line-strong);
  border-radius: 50%;
  background: transparent;
  font-size: 1rem;
  line-height: 1;
  cursor: pointer;
}

.speak:hover,
.speak.active {
  background: var(--highlight);
}

.speak:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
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
