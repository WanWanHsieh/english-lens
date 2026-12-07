export interface Sentence {
  /** 全文中的第幾句（跨段落連續編號） */
  index: number
  paragraph: number
  /** 在段落文字裡的起訖位置（end 不含） */
  start: number
  end: number
  text: string
}

// 句點後面不代表句子結束的縮寫（Mr. Bonnet、e.g. this）
const ABBREVIATIONS = new Set([
  'mr',
  'mrs',
  'ms',
  'dr',
  'prof',
  'sr',
  'jr',
  'st',
  'vs',
  'etc',
  'inc',
  'ltd',
  'co',
  'corp',
  'jan',
  'feb',
  'mar',
  'apr',
  'jun',
  'jul',
  'aug',
  'sep',
  'sept',
  'oct',
  'nov',
  'dec',
  'e.g',
  'i.e',
  'a.m',
  'p.m',
  'u.s',
  'u.k',
])

// 句末標點（可接引號或右括號）後面接空白
const BOUNDARY = /[.!?]+["'”’)\]]*(?=\s+|$)/g

function endsWithAbbreviation(text: string, dotIndex: number): boolean {
  const before = text.slice(0, dotIndex)
  const word = /([A-Za-z][A-Za-z.]*)$/.exec(before)?.[1]
  if (!word) return false
  // 單一大寫字母加句點多半是姓名縮寫（J. Smith）
  return ABBREVIATIONS.has(word.toLowerCase()) || /^[A-Z]$/.test(word)
}

/** 把一段文字切成句子；只有標點沒有字母的片段會併到前一句 */
export function splitParagraph(text: string): { start: number; end: number }[] {
  const spans: { start: number; end: number }[] = []
  let start = 0
  for (const match of text.matchAll(BOUNDARY)) {
    const end = match.index + match[0].length
    if (match[0].startsWith('.') && endsWithAbbreviation(text, match.index)) continue
    // 下一個字是小寫多半還在同一句（例如誤判的縮寫）
    const next = /\S/.exec(text.slice(end))
    if (next && /[a-z]/.test(next[0])) continue
    spans.push({ start, end })
    start = end
  }
  if (start < text.length) spans.push({ start, end: text.length })

  const result: { start: number; end: number }[] = []
  for (const span of spans) {
    const raw = text.slice(span.start, span.end)
    const content = raw.trimStart()
    if (!content.trim()) continue
    const trimmed = { start: span.start + raw.length - content.length, end: span.end }
    const previous = result.at(-1)
    if (previous && !/[A-Za-z0-9]/.test(content)) previous.end = trimmed.end
    else result.push(trimmed)
  }
  return result
}

export function splitSentences(paragraphs: readonly string[]): Sentence[] {
  const sentences: Sentence[] = []
  paragraphs.forEach((text, paragraph) => {
    for (const { start, end } of splitParagraph(text)) {
      sentences.push({
        index: sentences.length,
        paragraph,
        start,
        end,
        text: text.slice(start, end).trimEnd(),
      })
    }
  })
  return sentences
}
