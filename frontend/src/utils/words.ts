export interface Token {
  text: string
  /** 可以點來查字典的英文字（含 don't、well-known 這類內部有撇號或連字號的字） */
  isWord: boolean
}

const WORD = /[A-Za-z]+(?:['’-][A-Za-z]+)*/g

/** 把句子切成「字」和「字與字之間的其他文字」，接起來等於原句 */
export function tokenize(text: string): Token[] {
  const tokens: Token[] = []
  let last = 0
  for (const match of text.matchAll(WORD)) {
    if (match.index > last) tokens.push({ text: text.slice(last, match.index), isWord: false })
    tokens.push({ text: match[0], isWord: true })
    last = match.index + match[0].length
  }
  if (last < text.length) tokens.push({ text: text.slice(last), isWord: false })
  return tokens
}

/** 和後端查字前的整理一致：小寫、彎撇號換成直撇號（Don’t → don't） */
export function wordKey(text: string): string {
  return text.replace(/[’‘ʼ]/g, "'").toLowerCase()
}
