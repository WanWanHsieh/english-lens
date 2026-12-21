<script setup lang="ts">
/** 字標：取景框四角＋文字行，最後一行是正在念的朱紅底線 */
</script>

<template>
  <span class="brand">
    <svg viewBox="0 0 32 32" aria-hidden="true">
      <path
        d="M3 10V6a3 3 0 0 1 3-3h4M22 3h4a3 3 0 0 1 3 3v4M29 22v4a3 3 0 0 1-3 3h-4M10 29H6a3 3 0 0 1-3-3v-4"
        class="frame"
      />
      <path d="M9 12.5h14M9 17h9" class="lines" />
      <path d="M9 22h14" class="mark" />
    </svg>
    <span class="name">English Lens</span>
  </span>
</template>

<style scoped>
.brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  color: var(--accent);
}

svg {
  width: 30px;
  height: 30px;
  fill: none;
  stroke-linecap: round;
}

.frame {
  stroke: currentColor;
  stroke-width: 2.4;
}

.lines {
  stroke: currentColor;
  stroke-width: 2.2;
}

.mark {
  stroke: var(--reading-mark);
  stroke-width: 2.6;
}

.name {
  white-space: nowrap;
  font-family: var(--font-reading);
  font-size: 1.4rem;
  font-weight: 600;
  letter-spacing: 0.01em;
  line-height: 1;
}

@media (width <= 900px) {
  svg {
    width: 26px;
    height: 26px;
  }

  .name {
    font-size: 1.2rem;
  }
}
</style>
