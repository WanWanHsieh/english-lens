<script setup lang="ts">
import {
  type GlobalThemeOverrides,
  NAlert,
  NButton,
  NCheckbox,
  NConfigProvider,
  NPopconfirm,
  NRadioButton,
  NRadioGroup,
  NSpin,
  NTabPane,
  NTabs,
  zhTW,
} from 'naive-ui'
import { computed, ref, watch } from 'vue'

import PagePreview from '@/components/PagePreview.vue'
import ParagraphEditor from '@/components/ParagraphEditor.vue'
import PhotoPicker from '@/components/PhotoPicker.vue'
import ReaderControls from '@/components/ReaderControls.vue'
import ReadingView, { type WordPick } from '@/components/ReadingView.vue'
import SentenceCard from '@/components/SentenceCard.vue'
import TranslationBar from '@/components/TranslationBar.vue'
import WordCard from '@/components/WordCard.vue'
import { useLookup } from '@/composables/useLookup'
import { useRecognition } from '@/composables/useRecognition'
import { useSentenceTranslation } from '@/composables/useSentenceTranslation'
import { useSpeech } from '@/composables/useSpeech'
import { useTranslation } from '@/composables/useTranslation'
import { sentenceBoxes as locateSentences, unionBox } from '@/utils/lineMap'
import { splitSentences } from '@/utils/sentences'

const themeOverrides: GlobalThemeOverrides = {
  common: {
    primaryColor: '#1f5f5b',
    primaryColorHover: '#2a7570',
    primaryColorPressed: '#174845',
    primaryColorSuppl: '#2a7570',
    borderRadius: '10px',
    fontFamily: "system-ui, -apple-system, 'Segoe UI', 'Noto Sans TC', sans-serif",
  },
}

const {
  photoUrl,
  flattenStatus,
  showingFlattened,
  setUseFlattened,
  engine,
  regions,
  allColumns,
  lineBreaks,
  status,
  error,
  result,
  paragraphs,
  edited,
  selectPhoto,
  run,
  resetEdits,
} = useRecognition()
const activeParagraph = ref<number | null>(null)
const drawing = ref(false)

// 換照片或開始辨識：收起框選模式
watch([photoUrl, status], ([, value], [previousUrl]) => {
  if (value === 'loading' || photoUrl.value !== previousUrl) drawing.value = false
})

const sentences = computed(() => splitSentences(paragraphs.value))
const speech = useSpeech(sentences)
const { accent, rate, state: speechState, current: currentSentence } = speech
const tab = ref<'read' | 'edit'>('read')

// 照片上的句子底線與句子卡
const sentenceBoxes = computed(() =>
  result.value ? locateSentences(result.value.lines, paragraphs.value, sentences.value) : [],
)
const cardSentence = computed(() =>
  currentSentence.value !== null ? (sentences.value[currentSentence.value] ?? null) : null,
)
const cardCrop = computed(() => {
  const index = currentSentence.value
  if (index === null || !result.value) return null
  return unionBox(sentenceBoxes.value[index] ?? [], result.value)
})
const sentenceTranslation = useSentenceTranslation(
  computed(() => cardSentence.value?.text ?? null),
  computed(() =>
    currentSentence.value !== null
      ? (sentences.value[currentSentence.value + 1]?.text ?? null)
      : null,
  ),
)
const translation = useTranslation(paragraphs)
/** 點中文釘住的段落：照片跟著標亮 */
const pinnedParagraph = ref<number | null>(null)

// 「顯示中文」記在這台裝置上；打開時才翻譯（翻譯要幾秒）
const SHOW_CHINESE_KEY = 'elens-show-chinese'
function loadShowChinese(): boolean {
  try {
    return localStorage.getItem(SHOW_CHINESE_KEY) === '1'
  } catch {
    return false // 無痕模式等不能用 localStorage
  }
}
const showChinese = ref(loadShowChinese())
/** 譯文過時（文字改過）就先不顯示，避免中英對不上 */
const shownTranslations = computed(() =>
  showChinese.value && translation.status.value === 'done' && !translation.stale.value
    ? translation.translations.value
    : null,
)

function translateIfNeeded() {
  if (showChinese.value && result.value && translation.status.value === 'idle')
    void translation.run()
}

watch(showChinese, (value) => {
  try {
    localStorage.setItem(SHOW_CHINESE_KEY, value ? '1' : '0')
  } catch {
    // 存不了就只在這次有效
  }
  if (!value) pinnedParagraph.value = null
  translateIfNeeded()
})

function togglePin(index: number) {
  pinnedParagraph.value = pinnedParagraph.value === index ? null : index
}

const wordLookup = useLookup()
const picked = ref<WordPick | null>(null)

function pickWord(pick: WordPick) {
  picked.value = pick
  void wordLookup.open(pick.text)
}

function closeCard() {
  picked.value = null
  wordLookup.close()
}

/** 段落喇叭：正在念這段就停止，否則只念這段 */
function toggleParagraph(index: number) {
  if (speech.state.value === 'playing' && speech.paragraph.value === index) speech.stop()
  else speech.playParagraph(index)
}

function readFromPicked() {
  if (picked.value) speech.play(picked.value.sentence)
}

// 文字改了或換照片：點到的位置已經對不上，收起查詢卡
watch(sentences, closeCard)

// 照片上標亮：滑鼠指著的段落優先，否則是正在念的那一段
const highlightedParagraph = computed(() => {
  if (activeParagraph.value !== null) return activeParagraph.value
  // 朗讀中跟著念到的段落走；沒在念才看點中文釘住的段落
  const index = currentSentence.value
  if (index !== null) return sentences.value[index]?.paragraph ?? null
  return pinnedParagraph.value
})
// 譯文過時時中文已隱藏，釘住的標亮也一起取消
watch(translation.stale, (stale) => {
  if (stale) pinnedParagraph.value = null
})

// 新的辨識結果回到朗讀分頁；切去修正文字時先停止朗讀
watch(result, () => {
  tab.value = 'read'
  translation.reset()
  sentenceTranslation.reset()
  pinnedParagraph.value = null
  translateIfNeeded()
})
watch(tab, (value) => {
  if (value === 'edit') speech.stop()
})

const ENGINES = [
  { value: 'auto', label: '自動' },
  { value: 'crnn', label: '我的模型（CRNN）' },
  { value: 'tesseract', label: 'Tesseract' },
] as const
</script>

<template>
  <NConfigProvider :theme-overrides="themeOverrides" :locale="zhTW">
    <div class="page">
      <header class="masthead">
        <h1>English Lens</h1>
        <p>拍一頁英文，用自己訓練的 CRNN 辨識，再整篇朗讀、點單字查意思、對照中文翻譯。</p>
      </header>

      <section class="controls" aria-label="上傳與辨識">
        <PhotoPicker :has-photo="photoUrl !== null" @select="selectPhoto" />
        <div v-if="photoUrl" class="run">
          <div class="regions-tools" role="group" aria-label="辨識範圍">
            <NButton
              size="small"
              round
              :type="drawing ? 'primary' : 'default'"
              :aria-pressed="drawing"
              @click="drawing = !drawing"
            >
              {{ drawing ? '完成框選' : '框選範圍' }}
            </NButton>
            <NButton v-if="regions.length > 0" size="small" round quaternary @click="regions = []">
              清除 {{ regions.length }} 個框
            </NButton>
            <!-- 有框時框內一律辨識所有欄，這個開關只管整張辨識 -->
            <NCheckbox
              v-model:checked="allColumns"
              :disabled="regions.length > 0"
              :title="regions.length > 0 ? '有框時，框內的文字全部辨識' : undefined"
            >
              辨識所有欄
            </NCheckbox>
            <!-- 對話、童書、詩：每一行自成一段，朗讀與翻譯也逐行 -->
            <NCheckbox v-model:checked="lineBreaks" title="每一行自成一段，翻譯也逐行對照">
              依原書斷行
            </NCheckbox>
          </div>
          <NRadioGroup v-model:value="engine" name="engine" size="small">
            <NRadioButton v-for="item in ENGINES" :key="item.value" :value="item.value">
              {{ item.label }}
            </NRadioButton>
          </NRadioGroup>
          <!-- 手動修正過的文字會被新結果蓋掉：先確認 -->
          <NPopconfirm
            :disabled="!edited"
            positive-text="重新辨識"
            negative-text="取消"
            @positive-click="run"
          >
            <template #trigger>
              <NButton
                type="primary"
                round
                :loading="status === 'loading'"
                @click="edited || run()"
              >
                {{ result ? '重新辨識' : '開始辨識' }}
              </NButton>
            </template>
            重新辨識會蓋掉你修改過的文字，確定嗎？
          </NPopconfirm>
        </div>
      </section>

      <NAlert v-if="error" type="error" :show-icon="false" class="alert">{{ error }}</NAlert>

      <main v-if="photoUrl" class="workspace">
        <div class="photo-column">
          <p class="page-note" role="status">
            <template v-if="flattenStatus === 'loading'">正在找書頁並拉正…</template>
            <template v-else-if="flattenStatus === 'flattened'">
              {{ showingFlattened ? '已自動拉正書頁' : '目前用原圖' }}
              <NButton size="tiny" quaternary @click="setUseFlattened(!showingFlattened)">
                {{ showingFlattened ? '改用原圖' : '改用拉正後的圖' }}
              </NButton>
            </template>
            <template v-else-if="flattenStatus === 'not-found'"
              >沒找到書頁的四個角，用原圖辨識</template
            >
            <template v-else-if="flattenStatus === 'error'">拉正失敗，用原圖辨識</template>
          </p>
          <NSpin :show="status === 'loading'" description="辨識中…整頁大約需要幾秒">
            <PagePreview
              v-model:regions="regions"
              :photo-url="photoUrl"
              :result="result"
              :active-paragraph="highlightedParagraph"
              :drawing="drawing"
              :sentence-boxes="tab === 'read' ? sentenceBoxes : []"
              :current-sentence="currentSentence"
              @hover="activeParagraph = $event"
              @sentence="speech.play"
            />
          </NSpin>
          <SentenceCard
            v-if="cardSentence && result && photoUrl"
            :photo-url="photoUrl"
            :size="result"
            :crop="cardCrop"
            :text="cardSentence.text"
            :word="speech.word.value"
            :chinese="sentenceTranslation.get(cardSentence.text)"
            :translating="sentenceTranslation.loading(cardSentence.text)"
            :failed="sentenceTranslation.failed(cardSentence.text)"
            :state="speechState"
            :marks="sentenceBoxes[cardSentence.index] ?? []"
            :index="cardSentence.index"
            :total="sentences.length"
            @previous="speech.play(cardSentence.index - 1)"
            @next="speech.play(cardSentence.index + 1)"
            @toggle="speech.toggle"
            @retry="sentenceTranslation.retry(cardSentence.text)"
          />
        </div>
        <div class="side">
          <NTabs v-if="result" v-model:value="tab" type="line" animated>
            <NTabPane name="read" tab="朗讀">
              <NAlert v-if="!speech.supported" type="warning" :show-icon="false">
                這個瀏覽器不支援朗讀，請改用 Chrome、Edge 或 Safari。
              </NAlert>
              <div v-else class="reader">
                <ReaderControls
                  v-model:accent="accent"
                  v-model:rate="rate"
                  :state="speechState"
                  :voice-name="speech.voice.value?.name ?? null"
                  :accent-fallback="speech.accentFallback.value"
                  @toggle="speech.toggle"
                  @stop="speech.stop"
                />
                <TranslationBar
                  v-model:enabled="showChinese"
                  :status="translation.status.value"
                  :error="translation.error.value"
                  :stale="translation.stale.value"
                  @retranslate="translation.run"
                />
                <p v-if="sentences.length === 0" class="placeholder">沒有可以朗讀的文字。</p>
                <WordCard
                  v-if="picked"
                  class="word-card"
                  :word="picked.text"
                  :status="wordLookup.status.value"
                  :entry="wordLookup.entry.value"
                  :error="wordLookup.error.value"
                  :has-us="speech.hasAccent('en-US')"
                  :has-uk="speech.hasAccent('en-GB')"
                  @say="speech.sayWord(picked.text, $event)"
                  @read-from="readFromPicked"
                  @close="closeCard"
                />
                <ReadingView
                  v-if="sentences.length > 0"
                  :sentences="sentences"
                  :current="currentSentence"
                  :selected="picked"
                  :speaking="speech.state.value === 'playing' ? speech.paragraph.value : null"
                  :translations="shownTranslations"
                  :pinned="pinnedParagraph"
                  @pin="togglePin"
                  @select="speech.play"
                  @paragraph="toggleParagraph"
                  @word="pickWord"
                  @keydown.esc="closeCard"
                />
              </div>
            </NTabPane>
            <NTabPane name="edit" tab="修正文字">
              <ParagraphEditor
                v-model="paragraphs"
                :active-paragraph="activeParagraph"
                :edited="edited"
                :engine="result.engine"
                @hover="activeParagraph = $event"
                @reset="resetEdits"
              />
            </NTabPane>
          </NTabs>
          <p v-else class="placeholder">選好辨識引擎後按「開始辨識」，結果會出現在這裡。</p>
        </div>
      </main>
    </div>
  </NConfigProvider>
</template>

<style scoped>
.page {
  max-width: 1200px;
  margin: 0 auto;
  padding: 32px 20px 64px;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.masthead h1 {
  margin: 0;
  font-family: var(--font-reading);
  font-size: 2rem;
  font-weight: 600;
  letter-spacing: 0.01em;
  color: var(--accent);
}

.masthead p {
  margin: 6px 0 0;
  color: var(--ink-soft);
}

.controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.controls > :first-child:only-child {
  flex: 1;
}

.run {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}

.regions-tools {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.photo-column {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
}

.page-note {
  display: flex;
  align-items: center;
  gap: 6px;
  min-height: 28px;
  margin: 0;
  font-size: 0.85rem;
  color: var(--ink-soft);
}

.workspace {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 24px;
  align-items: start;
}

.side {
  position: sticky;
  top: 16px;
  max-height: calc(100vh - 32px);
  overflow-y: auto;
  padding: 20px;
  border-radius: var(--radius-md);
  background: var(--surface);
  box-shadow: 0 1px 2px rgb(0 0 0 / 6%);
}

.reader {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* 查詢卡固定在側欄頂端，往下捲文章時還看得到 */
.word-card {
  position: sticky;
  top: 0;
  z-index: 1;
}

.placeholder {
  margin: 0;
  color: var(--ink-muted);
}

@media (width <= 800px) {
  .workspace {
    grid-template-columns: 1fr;
  }

  .side {
    position: static;
    max-height: none;
  }
}
</style>
