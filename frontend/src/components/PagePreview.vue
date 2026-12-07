<script setup lang="ts">
import { computed } from 'vue'

import type { RecognizeResponse } from '@/api/types'

const props = defineProps<{
  photoUrl: string
  result: RecognizeResponse | null
  activeParagraph: number | null
}>()
const emit = defineEmits<{ hover: [paragraph: number | null] }>()

const viewBox = computed(() =>
  props.result ? `0 0 ${props.result.width} ${props.result.height}` : undefined,
)
</script>

<template>
  <figure class="preview">
    <!-- 瀏覽器預設依 EXIF 轉正，和後端 exif_transpose 後的座標一致 -->
    <img :src="photoUrl" alt="上傳的照片" />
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
        }"
        @mouseenter="emit('hover', line.paragraph >= 0 ? line.paragraph : null)"
        @mouseleave="emit('hover', null)"
      />
    </svg>
    <figcaption v-if="result" class="caption">
      找到 {{ result.lines.length }} 行、{{ result.paragraphs.length }} 段
    </figcaption>
  </figure>
</template>

<style scoped>
.preview {
  position: relative;
  margin: 0;
  border-radius: var(--radius-md);
  overflow: hidden;
  background: var(--surface);
  box-shadow: 0 1px 2px rgb(0 0 0 / 6%);
}

img {
  display: block;
  width: 100%;
  height: auto;
}

.overlay {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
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

.line.active {
  fill: var(--highlight);
  fill-opacity: 0.35;
  stroke: var(--highlight-strong);
  stroke-opacity: 1;
}

.line.empty {
  stroke-dasharray: 4 3;
  fill-opacity: 0;
}

.caption {
  position: absolute;
  left: 10px;
  bottom: 10px;
  padding: 2px 10px;
  border-radius: var(--radius-pill);
  background: rgb(0 0 0 / 55%);
  color: #fff;
  font-size: 0.8rem;
}
</style>
