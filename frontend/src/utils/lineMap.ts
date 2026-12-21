import type { Box, RecognizedLine } from '@/api/types'
import type { Sentence } from '@/utils/sentences'

/** 一行在段落文字裡佔的字元範圍（end 不含） */
export interface LineSpan {
  line: number
  start: number
  end: number
}

/**
 * 依後端 build_paragraphs 的規則把同一段的行接起來，記下每行在段落文字裡的位置。
 *
 * 接回來的文字和目前的段落不一樣（使用者修正過），那段就對不回照片，不放進結果。
 */
export function lineSpans(
  lines: readonly RecognizedLine[],
  paragraphs: readonly string[],
): Map<number, LineSpan[]> {
  const built = new Map<number, { text: string; spans: LineSpan[] }>()
  lines.forEach((line, index) => {
    if (line.paragraph < 0) return
    const cleaned = line.text.split(/\s+/).filter(Boolean).join(' ')
    if (!cleaned) return
    const entry = built.get(line.paragraph) ?? { text: '', spans: [] }
    const previous = entry.text
    const last = entry.spans.at(-1)
    let start: number
    if (!previous) {
      entry.text = cleaned
      start = 0
    } else if (
      previous.length >= 2 &&
      previous.endsWith('-') &&
      /\p{L}/u.test(previous.at(-2) ?? '') &&
      cleaned[0] !== cleaned[0]?.toUpperCase()
    ) {
      // 行尾連字號接回同一個字：前一行少了那個「-」
      entry.text = previous.slice(0, -1) + cleaned
      if (last) last.end -= 1
      start = previous.length - 1
    } else {
      entry.text = `${previous} ${cleaned}`
      start = previous.length + 1
    }
    entry.spans.push({ line: index, start, end: start + cleaned.length })
    built.set(line.paragraph, entry)
  })
  const result = new Map<number, LineSpan[]>()
  for (const [paragraph, { text, spans }] of built) {
    if (paragraphs[paragraph] === text) result.set(paragraph, spans)
  }
  return result
}

/**
 * 每一句在照片上的位置：跨幾行就有幾塊；只佔半行時依字數比例切（字寬不一，是近似）。
 * 對不回照片的句子是空陣列。
 */
export function sentenceBoxes(
  lines: readonly RecognizedLine[],
  paragraphs: readonly string[],
  sentences: readonly Sentence[],
): Box[][] {
  const spans = lineSpans(lines, paragraphs)
  return sentences.map((sentence) => {
    const boxes: Box[] = []
    for (const span of spans.get(sentence.paragraph) ?? []) {
      const from = Math.max(sentence.start, span.start)
      const to = Math.min(sentence.start + sentence.text.length, span.end)
      const length = span.end - span.start
      if (to <= from || length <= 0) continue
      const { box } = lines[span.line]!
      const left = box.left + (box.width * (from - span.start)) / length
      const width = (box.width * (to - from)) / length
      boxes.push({ left, top: box.top, width, height: box.height })
    }
    return boxes
  })
}

/** 把幾塊框合成一個外框，四周留一點邊 */
export function unionBox(
  boxes: readonly Box[],
  limit: { width: number; height: number },
): Box | null {
  if (boxes.length === 0) return null
  const left = Math.min(...boxes.map((b) => b.left))
  const top = Math.min(...boxes.map((b) => b.top))
  const right = Math.max(...boxes.map((b) => b.left + b.width))
  const bottom = Math.max(...boxes.map((b) => b.top + b.height))
  // 左右多留一點；上下只留一點點，不要露出半截上下行
  const lineHeight = Math.max(...boxes.map((b) => b.height))
  const padX = lineHeight * 0.4
  const padY = lineHeight * 0.15
  const x0 = Math.max(0, left - padX)
  const y0 = Math.max(0, top - padY)
  const x1 = Math.min(limit.width, right + padX)
  const y1 = Math.min(limit.height, bottom + padY)
  return { left: x0, top: y0, width: x1 - x0, height: y1 - y0 }
}
