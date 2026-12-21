import { describe, expect, it } from 'vitest'

import type { RecognizedLine } from '@/api/types'
import { lineSpans, sentenceBoxes, unionBox } from '@/utils/lineMap'
import { splitSentences } from '@/utils/sentences'

function line(text: string, top: number, paragraph = 0, width = 100): RecognizedLine {
  return { box: { left: 0, top, width, height: 20 }, text, paragraph, engine: 'crnn' }
}

describe('lineSpans', () => {
  it('依後端規則接回段落，記下每行的字元範圍', () => {
    const lines = [line('It was a', 0), line('trick!  Case', 30), line('closed!', 60)]
    const spans = lineSpans(lines, ['It was a trick! Case closed!'])
    expect(spans.get(0)).toEqual([
      { line: 0, start: 0, end: 8 },
      { line: 1, start: 9, end: 20 },
      { line: 2, start: 21, end: 28 },
    ])
  })

  it('行尾連字號接回同一個字', () => {
    const lines = [line('the man-', 0), line('agement team', 30)]
    const spans = lineSpans(lines, ['the management team'])
    expect(spans.get(0)).toEqual([
      { line: 0, start: 0, end: 7 },
      { line: 1, start: 7, end: 19 },
    ])
  })

  it('下一行大寫開頭時連字號保留', () => {
    const lines = [line('pre-', 0), line('War', 30)]
    expect(lineSpans(lines, ['pre- War']).get(0)).toHaveLength(2)
  })

  it('段落被手動修正過就對不回照片', () => {
    const lines = [line('It was a trick!', 0)]
    expect(lineSpans(lines, ['It was a joke!']).has(0)).toBe(false)
  })

  it('略過空白行與不屬於任何段的行', () => {
    const lines = [line('Hello.', 0), line('   ', 30), line('noise', 60, -1)]
    expect(lineSpans(lines, ['Hello.']).get(0)).toEqual([{ line: 0, start: 0, end: 6 }])
  })
})

describe('sentenceBoxes', () => {
  it('一句跨兩行時兩行各有一塊，半行依字數比例切', () => {
    // 'It was a trick! Case' 20 字，'closed!' 7 字
    const lines = [line('It was a trick! Case', 0, 0, 200), line('closed!', 30, 0, 70)]
    const paragraphs = ['It was a trick! Case closed!']
    const sentences = splitSentences(paragraphs)
    const boxes = sentenceBoxes(lines, paragraphs, sentences)
    expect(boxes[0]).toEqual([{ left: 0, top: 0, width: 150, height: 20 }])
    expect(boxes[1]).toEqual([
      { left: 160, top: 0, width: 40, height: 20 },
      { left: 0, top: 30, width: 70, height: 20 },
    ])
  })

  it('對不回照片的段落，句子沒有位置', () => {
    const lines = [line('Hi there.', 0)]
    const paragraphs = ['Hello there.']
    expect(sentenceBoxes(lines, paragraphs, splitSentences(paragraphs))).toEqual([[]])
  })
})

describe('unionBox', () => {
  it('合成外框並留邊（左右多、上下少），不超出照片', () => {
    const box = unionBox(
      [
        { left: 5, top: 5, width: 50, height: 20 },
        { left: 0, top: 30, width: 30, height: 20 },
      ],
      { width: 60, height: 100 },
    )
    expect(box).toEqual({ left: 0, top: 2, width: 60, height: 51 })
  })

  it('沒有框就是 null', () => {
    expect(unionBox([], { width: 10, height: 10 })).toBeNull()
  })
})
