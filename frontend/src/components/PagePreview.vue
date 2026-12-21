<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import type { Box, RecognizeResponse } from '@/api/types'

const props = withDefaults(
  defineProps<{
    photoUrl: string
    result: RecognizeResponse | null
    activeParagraph: number | null
    /** 使用者框的範圍（原圖像素座標） */
    regions?: Box[]
    /** 框選模式：在照片上拖曳就新增一個框 */
    drawing?: boolean
    /** 每一句在照片上的位置（一句可能跨好幾行） */
    sentenceBoxes?: Box[][]
    /** 正在念（或暫停在）第幾句 */
    currentSentence?: number | null
  }>(),
  { regions: () => [], drawing: false, sentenceBoxes: () => [], currentSentence: null },
)
const emit = defineEmits<{
  hover: [paragraph: number | null]
  /** 點了照片上的句子 */
  sentence: [index: number]
  'update:regions': [regions: Box[]]
}>()

/** 和後端 MAX_REGIONS 一致 */
const MAX_REGIONS = 20
/** 比這個還小（原圖像素）的框多半是誤點，不加 */
const MIN_REGION_SIZE = 8

// 原圖尺寸：瀏覽器預設依 EXIF 轉正，naturalWidth/Height 也是轉正後的，和後端座標一致
const natural = ref<{ width: number; height: number } | null>(null)
watch(
  () => props.photoUrl,
  () => {
    natural.value = null
  },
)

function onLoad(event: Event) {
  const img = event.target as HTMLImageElement
  natural.value = { width: img.naturalWidth, height: img.naturalHeight }
}

/** 「自動」時改用 Tesseract 的行數；其他引擎不顯示 */
const tesseractLines = computed(() =>
  props.result?.engine === 'auto'
    ? props.result.lines.filter((line) => line.engine === 'tesseract').length
    : 0,
)

const viewBox = computed(() =>
  props.result ? `0 0 ${props.result.width} ${props.result.height}` : undefined,
)

/** 框在照片上的位置（百分比），不用管畫面縮放 */
function placement(box: Box) {
  const size = natural.value
  if (!size) return {}
  return {
    left: `${(box.left / size.width) * 100}%`,
    top: `${(box.top / size.height) * 100}%`,
    width: `${(box.width / size.width) * 100}%`,
    height: `${(box.height / size.height) * 100}%`,
  }
}

const start = ref<{ x: number; y: number } | null>(null)
const draft = ref<Box | null>(null)

/** 指標位置換成原圖像素座標，限制在圖片範圍內 */
function toImage(event: PointerEvent): { x: number; y: number } | null {
  const size = natural.value
  const target = event.currentTarget as HTMLElement | null
  if (!size || !target) return null
  const rect = target.getBoundingClientRect()
  if (rect.width === 0 || rect.height === 0) return null
  const clamp = (value: number, max: number) => Math.min(max, Math.max(0, Math.round(value)))
  return {
    x: clamp(((event.clientX - rect.left) / rect.width) * size.width, size.width),
    y: clamp(((event.clientY - rect.top) / rect.height) * size.height, size.height),
  }
}

function boxBetween(a: { x: number; y: number }, b: { x: number; y: number }): Box {
  return {
    left: Math.min(a.x, b.x),
    top: Math.min(a.y, b.y),
    width: Math.abs(a.x - b.x),
    height: Math.abs(a.y - b.y),
  }
}

function onPointerDown(event: PointerEvent) {
  if (event.button !== 0 || props.regions.length >= MAX_REGIONS) return
  const point = toImage(event)
  if (!point) return
  ;(event.currentTarget as HTMLElement).setPointerCapture?.(event.pointerId)
  start.value = point
  draft.value = boxBetween(point, point)
}

function onPointerMove(event: PointerEvent) {
  if (!start.value) return
  const point = toImage(event)
  if (point) draft.value = boxBetween(start.value, point)
}

function onPointerUp() {
  const box = draft.value
  start.value = null
  draft.value = null
  if (box && box.width >= MIN_REGION_SIZE && box.height >= MIN_REGION_SIZE) {
    emit('update:regions', [...props.regions, box])
  }
}

/** 正在念的那句：照片上像螢光筆一樣塗底 */
const currentBoxes = computed(() =>
  props.currentSentence !== null ? (props.sentenceBoxes[props.currentSentence] ?? []) : [],
)

/** 底線粗細：行高的一小部分（原圖像素）；正在念的那句加粗 */
function underline(box: Box, current: boolean) {
  const thickness = Math.max(2, box.height * (current ? 0.14 : 0.08))
  return { x: box.left, y: box.top + box.height - thickness, width: box.width, height: thickness }
}

/** 點照片上的行：找出點到的位置落在哪一句 */
function onLineClick(event: MouseEvent) {
  const svg = (event.currentTarget as SVGElement | null)?.ownerSVGElement
  if (!svg || !props.result) return
  const rect = svg.getBoundingClientRect()
  if (rect.width === 0 || rect.height === 0) return
  const x = ((event.clientX - rect.left) / rect.width) * props.result.width
  const y = ((event.clientY - rect.top) / rect.height) * props.result.height
  const index = props.sentenceBoxes.findIndex((boxes) =>
    boxes.some(
      (box) =>
        x >= box.left && x <= box.left + box.width && y >= box.top && y <= box.top + box.height,
    ),
  )
  if (index >= 0) emit('sentence', index)
}

function removeRegion(index: number) {
  emit(
    'update:regions',
    props.regions.filter((_, i) => i !== index),
  )
}
</script>

<template>
  <figure class="preview" :class="{ drawing, reading: sentenceBoxes.length > 0 }">
    <img :src="photoUrl" alt="上傳的照片" draggable="false" @load="onLoad" />
    <svg
      v-if="result"
      class="overlay"
      :viewBox="viewBox"
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <rect
        v-for="(line, index) in result.lines"
        :key="index"
        :x="line.box.left"
        :y="line.box.top"
        :width="line.box.width"
        :height="line.box.height"
        class="line"
        :class="{
          active: line.paragraph >= 0 && line.paragraph === activeParagraph,
          empty: line.paragraph < 0,
          tesseract: result.engine === 'auto' && line.engine === 'tesseract',
        }"
        @mouseenter="emit('hover', line.paragraph >= 0 ? line.paragraph : null)"
        @mouseleave="emit('hover', null)"
        @click="onLineClick"
      />
      <!-- 底線畫在行框上層，標亮的段落蓋不住；不接滑鼠，點擊交給行框 -->
      <rect
        v-for="(box, part) in currentBoxes"
        :key="`wash${part}`"
        :x="box.left"
        :y="box.top"
        :width="box.width"
        :height="box.height"
        :rx="box.height * 0.18"
        class="wash"
      />
      <template v-for="(boxes, index) in sentenceBoxes" :key="`s${index}`">
        <rect
          v-for="(box, part) in boxes"
          :key="part"
          v-bind="underline(box, index === currentSentence)"
          class="underline"
          :class="{ current: index === currentSentence }"
        />
      </template>
    </svg>
    <div
      v-if="natural"
      class="regions"
      :class="{ capture: drawing }"
      @pointerdown="drawing && onPointerDown($event)"
      @pointermove="onPointerMove"
      @pointerup="onPointerUp"
      @pointercancel="onPointerUp"
    >
      <div
        v-for="(region, index) in regions"
        :key="`${index}-${region.left}-${region.top}`"
        class="region"
        :style="placement(region)"
      >
        <span class="tag">
          {{ index + 1 }}
          <button
            type="button"
            class="remove"
            :aria-label="`刪除第 ${index + 1} 個框`"
            @pointerdown.stop
            @click.stop="removeRegion(index)"
          >
            ×
          </button>
        </span>
      </div>
      <div v-if="draft" class="region draft" :style="placement(draft)" />
    </div>
    <span class="corners" aria-hidden="true"><i /><i /><i /><i /></span>
    <figcaption v-if="drawing && regions.length >= MAX_REGIONS" class="caption">
      最多 {{ MAX_REGIONS }} 個框，請先刪掉一些
    </figcaption>
    <figcaption v-else-if="drawing" class="caption">
      在照片上拖曳拉框，可以拉好幾個，會照編號順序念
    </figcaption>
    <figcaption v-else-if="result" class="caption">
      找到 {{ result.lines.length }} 行、{{ result.paragraphs.length }} 段
      <template v-if="tesseractLines > 0">
        （<span class="tesseract-key">橘色虛線</span> {{ tesseractLines }} 行沒把握，改用
        Tesseract）
      </template>
      <template v-if="result.skipped">・略過 {{ result.skipped }} 行非英文</template>
    </figcaption>
  </figure>
</template>

<style scoped>
.preview {
  position: relative;
  margin: 0;
  border-radius: var(--radius-md);
  overflow: hidden;
  background: #cfcabf;
}

/* 取景框四角：和標誌、上傳區同一個形狀 */
.corners {
  position: absolute;
  inset: 10px;
  pointer-events: none;
}

.corners i {
  position: absolute;
  width: 16px;
  height: 16px;
  border: 2px solid rgb(255 255 255 / 85%);
  filter: drop-shadow(0 0 1px rgb(0 0 0 / 35%));
}

.corners i:nth-child(1) {
  left: 0;
  top: 0;
  border-right: 0;
  border-bottom: 0;
  border-top-left-radius: 6px;
}

.corners i:nth-child(2) {
  right: 0;
  top: 0;
  border-left: 0;
  border-bottom: 0;
  border-top-right-radius: 6px;
}

.corners i:nth-child(3) {
  left: 0;
  bottom: 0;
  border-right: 0;
  border-top: 0;
  border-bottom-left-radius: 6px;
}

.corners i:nth-child(4) {
  right: 0;
  bottom: 0;
  border-left: 0;
  border-top: 0;
  border-bottom-right-radius: 6px;
}

img {
  display: block;
  width: 100%;
  height: auto;
  user-select: none;
}

.overlay,
.regions {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}

/* 平常讓滑鼠穿過去指到行框；框選模式才接手拖曳 */
.regions {
  pointer-events: none;
}

.regions.capture {
  pointer-events: auto;
  cursor: crosshair;
  touch-action: none;
}

.drawing .overlay {
  pointer-events: none;
  opacity: 0.4;
}

.line {
  fill: var(--accent);
  fill-opacity: 0.08;
  stroke: var(--accent);
  stroke-opacity: 0.55;
  stroke-width: 2;
  vector-effect: non-scaling-stroke;
  transition: fill-opacity 0.12s;
}

.underline {
  fill: var(--ink);
  fill-opacity: 0.3;
  pointer-events: none;
  transition: fill-opacity 0.2s;
}

.underline.current {
  fill: var(--reading-mark);
  fill-opacity: 0.9;
}

.wash {
  fill: var(--reading-mark);
  fill-opacity: 0.12;
  pointer-events: none;
}

/* 朗讀模式：行框不畫，畫面交給句子底線（滑鼠移上去才淡淡顯示）；Tesseract 的行照樣標出來 */
.reading .line {
  fill-opacity: 0;
  stroke-opacity: 0;
}

.reading .line:hover {
  fill-opacity: 0.06;
}

.reading .line.active {
  fill: var(--accent);
  fill-opacity: 0.06;
  stroke-opacity: 0;
}

.reading .line.tesseract {
  stroke-opacity: 0.7;
}

.line {
  cursor: pointer;
}

.line.active {
  fill: var(--accent);
  fill-opacity: 0.12;
  stroke: var(--accent);
  stroke-opacity: 1;
}

.line.tesseract {
  stroke: var(--tesseract-line);
  stroke-opacity: 0.95;
  stroke-dasharray: 6 3;
}

.tesseract-key {
  color: var(--tesseract-line);
  font-weight: 600;
}

.line.empty {
  stroke-dasharray: 4 3;
  fill-opacity: 0;
}

.region {
  position: absolute;
  border: 2px dashed var(--highlight-strong);
  border-radius: 4px;
  background: rgb(255 229 138 / 12%);
}

.region.draft {
  border-style: solid;
}

.tag {
  position: absolute;
  top: -1px;
  left: -1px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 0 4px 0 8px;
  border-radius: 4px 0 6px;
  background: var(--highlight-strong);
  color: #fff;
  font-size: 0.8rem;
  font-weight: 600;
  pointer-events: auto;
}

.remove {
  border: 0;
  padding: 0 4px;
  background: transparent;
  color: inherit;
  font: inherit;
  line-height: 1.4;
  cursor: pointer;
}

.remove:hover,
.remove:focus-visible {
  background: rgb(0 0 0 / 18%);
  border-radius: 3px;
}

.caption {
  position: absolute;
  left: 34px;
  bottom: 14px;
  padding: 3px 12px;
  border-radius: var(--radius-pill);
  background: rgb(31 36 33 / 72%);
  color: #fff;
  font-size: 0.75rem;
  pointer-events: none;
}
</style>
