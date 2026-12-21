<script setup lang="ts">
import {
  type GlobalThemeOverrides,
  NAlert,
  NButton,
  NConfigProvider,
  NPopconfirm,
  NSpin,
  NTabPane,
  NTabs,
  zhTW,
} from 'naive-ui'
import { computed, ref, watch } from 'vue'

import BrandMark from '@/components/BrandMark.vue'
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
    primaryColor: '#17403c',
    primaryColorHover: '#1f5651',
    primaryColorPressed: '#123330',
    primaryColorSuppl: '#1f5651',
    borderRadius: '10px',
    fontFamily: "Inter, 'Noto Sans TC', system-ui, -apple-system, 'Segoe UI', sans-serif",
    textColorBase: '#1f2421',
    textColor1: '#1f2421',
    textColor2: '#454e49',
    textColor3: '#5f6862',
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

/** 手機：辨識設定收成一行，按了才展開 */
const settingsOpen = ref(false)

const ENGINES = [
  { value: 'auto', label: '自動' },
  { value: 'crnn', label: '我的模型（CRNN）' },
  { value: 'tesseract', label: 'Tesseract' },
] as const
</script>

<template>
  <NConfigProvider :theme-overrides="themeOverrides" :locale="zhTW">
    <div class="page" :class="{ working: photoUrl !== null }">
      <header class="top">
        <BrandMark />
        <PhotoPicker v-if="photoUrl" :has-photo="true" @select="selectPhoto" />
      </header>

      <template v-if="!photoUrl">
        <section class="hero" aria-label="開始">
          <div class="pitch">
            <p class="eyebrow">Photo to Speech</p>
            <h1>拍一頁英文，<br />聽它<em>一句一句</em>念出來。</h1>
            <p class="lead">
              用自己訓練的 CRNN
              讀出印刷英文，整篇朗讀並標亮目前的句子。點單字看音標與中文，每段都能對照翻譯。
            </p>
            <ul class="facts">
              <li>自行訓練的辨識模型</li>
              <li>字典與翻譯離線執行</li>
              <li>美式／英式發音</li>
            </ul>
          </div>
          <PhotoPicker :has-photo="false" @select="selectPhoto" />
        </section>
        <ol class="steps">
          <li>
            <span class="n">01</span>
            <h3>拍照辨識</h3>
            <p>框出要讀的範圍，沒框就辨識整張。</p>
          </li>
          <li>
            <span class="n">02</span>
            <h3>逐句朗讀</h3>
            <p>照片上畫底線，念到哪一句一眼看得到。</p>
          </li>
          <li>
            <span class="n">03</span>
            <h3>查字、對照</h3>
            <p>點單字查 KK 音標與中文，段落可顯示翻譯。</p>
          </li>
        </ol>
        <p class="foot">English Lens ・ CNN + 雙向 LSTM + CTC ・ 僅支援印刷體英文</p>
      </template>

      <section v-else class="toolbar" :class="{ open: settingsOpen }" aria-label="辨識設定">
        <button
          type="button"
          class="settings-toggle"
          :aria-expanded="settingsOpen"
          @click="settingsOpen = !settingsOpen"
        >
          辨識設定：{{ ENGINES.find((item) => item.value === engine)?.label }}
          <svg viewBox="0 0 24 24" class="chevron" aria-hidden="true">
            <path d="M6 9l6 6 6-6" />
          </svg>
        </button>
        <div class="tools">
          <div class="chips" role="group" aria-label="辨識範圍">
            <button type="button" class="chip" :aria-pressed="drawing" @click="drawing = !drawing">
              {{ drawing ? '完成框選' : '框選範圍' }}
            </button>
            <button
              v-if="regions.length > 0"
              type="button"
              class="chip quiet"
              @click="regions = []"
            >
              清除 {{ regions.length }} 個框
            </button>
            <!-- 有框時框內一律辨識所有欄，這個開關只管整張辨識 -->
            <button
              type="button"
              class="chip"
              :aria-pressed="allColumns"
              :disabled="regions.length > 0"
              :title="regions.length > 0 ? '有框時，框內的文字全部辨識' : undefined"
              @click="allColumns = !allColumns"
            >
              <span class="box" aria-hidden="true" />辨識所有欄
            </button>
            <!-- 對話、童書、詩：每一行自成一段，朗讀與翻譯也逐行 -->
            <button
              type="button"
              class="chip"
              :aria-pressed="lineBreaks"
              title="每一行自成一段，翻譯也逐行對照"
              @click="lineBreaks = !lineBreaks"
            >
              <span class="box" aria-hidden="true" />依原書斷行
            </button>
          </div>
          <span class="sep" aria-hidden="true" />
          <div class="seg" role="group" aria-label="辨識引擎">
            <button
              v-for="item in ENGINES"
              :key="item.value"
              type="button"
              :aria-pressed="engine === item.value"
              @click="engine = item.value"
            >
              {{ item.label }}
            </button>
          </div>
        </div>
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
              size="large"
              class="run"
              :loading="status === 'loading'"
              @click="edited || run()"
            >
              {{ result ? '重新辨識' : '開始辨識' }}
            </NButton>
          </template>
          重新辨識會蓋掉你修改過的文字，確定嗎？
        </NPopconfirm>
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
              <NAlert v-if="!speech.supported" type="warning" :show-icon="false" class="pad">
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
                <div class="read-body">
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
              </div>
            </NTabPane>
            <NTabPane name="edit" tab="修正文字">
              <ParagraphEditor
                v-model="paragraphs"
                class="pad"
                :active-paragraph="activeParagraph"
                :edited="edited"
                :engine="result.engine"
                @hover="activeParagraph = $event"
                @reset="resetEdits"
              />
            </NTabPane>
          </NTabs>
          <p v-else class="placeholder pad">選好辨識引擎後按「開始辨識」，結果會出現在這裡。</p>
        </div>
      </main>
    </div>
  </NConfigProvider>
</template>

<style scoped>
.page {
  max-width: 1200px;
  margin: 0 auto;
  padding: 0 24px 72px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* ---------- 頁首 ---------- */
.top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 24px 0 8px;
}

/* ---------- 首頁 ---------- */
.hero {
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(0, 0.95fr);
  gap: 72px;
  align-items: center;
  padding: 48px 0 72px;
}

.eyebrow {
  margin: 0;
  font-size: 0.75rem;
  font-weight: 600;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--reading-mark);
}

.hero h1 {
  margin: 12px 0 16px;
  font-family: var(--font-display);
  font-size: clamp(2rem, 4.4vw, 3.25rem);
  font-weight: 700;
  line-height: 1.25;
  letter-spacing: 0.01em;
}

.hero h1 em {
  padding: 0 0.1em 1px;
  font-style: normal;
  background: var(--reading-tint);
  box-shadow: inset 0 -3px 0 var(--reading-mark);
}

.lead {
  max-width: 30em;
  margin: 0;
  font-size: 1.05rem;
  line-height: 1.8;
  color: var(--ink-soft);
}

.facts {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 24px;
  margin: 24px 0 0;
  padding: 0;
  list-style: none;
  font-size: 0.875rem;
  color: var(--ink-muted);
}

.facts li::before {
  content: '';
  display: inline-block;
  width: 6px;
  height: 6px;
  margin-right: 8px;
  border-radius: 50%;
  background: var(--accent);
  vertical-align: middle;
}

.steps {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  margin: 0;
  padding: 0;
  border-top: 1px solid var(--line-strong);
}

.steps li {
  padding: 24px 24px 32px 0;
  list-style: none;
}

.steps li + li {
  padding-left: 24px;
  border-left: 1px solid var(--line);
}

.steps .n {
  font-family: var(--font-reading);
  font-size: 1.75rem;
  font-weight: 500;
  line-height: 1;
  color: var(--reading-mark);
}

.steps h3 {
  margin: 12px 0 4px;
  font-size: 1rem;
  font-weight: 600;
}

.steps p {
  margin: 0;
  font-size: 0.875rem;
  color: var(--ink-soft);
}

.foot {
  margin: 0;
  padding: 8px 0 24px;
  font-size: 0.8rem;
  color: var(--ink-muted);
}

/* ---------- 辨識工具列 ---------- */
.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  padding: 16px 0 8px;
  border-top: 1px solid var(--line);
}

.tools {
  display: flex;
  flex: 1;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 40px;
  padding: 0 16px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-pill);
  background: transparent;
  font: inherit;
  font-size: 0.875rem;
  color: var(--ink-soft);
  cursor: pointer;
  transition:
    background 0.15s,
    border-color 0.15s;
}

.chip:hover:not(:disabled) {
  background: var(--sunk);
}

.chip:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.chip[aria-pressed='true'] {
  border-color: var(--accent);
  background: var(--accent-tint);
  color: var(--accent);
  font-weight: 600;
}

.chip.quiet {
  border-color: transparent;
}

.chip .box {
  position: relative;
  width: 14px;
  height: 14px;
  border: 1.5px solid currentColor;
  border-radius: 4px;
}

.chip[aria-pressed='true'] .box {
  border-color: var(--accent);
  background: var(--accent);
}

.chip[aria-pressed='true'] .box::after {
  content: '';
  position: absolute;
  left: 3.5px;
  top: 0.5px;
  width: 4px;
  height: 8px;
  border: solid #fff;
  border-width: 0 1.8px 1.8px 0;
  transform: rotate(45deg);
}

.sep {
  width: 1px;
  height: 24px;
  margin: 0 8px;
  background: var(--line-strong);
}

.seg {
  display: inline-flex;
  padding: 3px;
  border-radius: var(--radius-pill);
  background: var(--sunk);
}

.seg button {
  min-height: 38px;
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

.settings-toggle {
  display: none;
}

.chevron {
  width: 18px;
  height: 18px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
  transition: transform 0.15s;
}

.open .chevron {
  transform: rotate(180deg);
}

/* ---------- 朗讀頁 ---------- */
.photo-column {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}

.page-note {
  display: flex;
  align-items: center;
  gap: 6px;
  min-height: 28px;
  margin: 0;
  font-size: 0.8rem;
  color: var(--ink-muted);
}

.workspace {
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(0, 0.9fr);
  gap: 32px;
  align-items: start;
}

/* 側欄：安靜的版面，細線框、不浮起 */
.side {
  position: sticky;
  top: 16px;
  max-height: calc(100vh - 32px);
  overflow-y: auto;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--surface);
}

.side :deep(.n-tabs-nav) {
  padding: 0 24px;
}

.side :deep(.n-tabs-tab) {
  padding: 16px 0 14px;
  font-size: 0.95rem;
}

.side :deep(.n-tab-pane) {
  padding: 0;
}

.pad {
  margin: 16px 24px 24px;
}

.reader {
  display: flex;
  flex-direction: column;
}

.read-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 12px 24px 24px;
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

/* ---------- 窄螢幕 ---------- */
@media (width <= 900px) {
  .page {
    padding: 0 16px 48px;
  }

  .hero {
    grid-template-columns: 1fr;
    gap: 32px;
    padding: 16px 0 32px;
  }

  .steps {
    grid-template-columns: 1fr;
  }

  .steps li,
  .steps li + li {
    padding: 16px 0;
    border-left: 0;
  }

  .steps li + li {
    border-top: 1px solid var(--line);
  }

  .workspace {
    grid-template-columns: 1fr;
  }

  .side {
    position: static;
    max-height: none;
  }

  /* 手機：辨識設定收成一行，照片才能在第一屏 */
  .toolbar {
    flex-wrap: wrap;
    border-top: 0;
    padding-top: 4px;
  }

  .settings-toggle {
    display: inline-flex;
    flex: 1;
    align-items: center;
    justify-content: space-between;
    min-height: 44px;
    padding: 0 16px;
    border: 1px solid var(--line-strong);
    border-radius: var(--radius-pill);
    background: transparent;
    font: inherit;
    font-size: 0.9rem;
    color: var(--ink-soft);
    cursor: pointer;
  }

  .tools {
    display: none;
    order: 3;
    flex-basis: 100%;
  }

  .open .tools {
    display: flex;
  }

  .sep {
    display: none;
  }

  .chip {
    min-height: 44px;
  }

  .seg button {
    min-height: 40px;
  }

  /* 手機的句子卡固定在底部：留空間給它，不要蓋住全文最後幾行 */
  .page.working {
    padding-bottom: 280px;
  }
}
</style>
