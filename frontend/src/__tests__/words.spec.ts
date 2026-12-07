import { describe, expect, it } from 'vitest'

import { tokenize, wordKey } from '@/utils/words'

describe('tokenize', () => {
  it('splits words from punctuation and keeps the original text', () => {
    const text = 'Mr. Bonnet’s well-known film, "Night"!'
    const tokens = tokenize(text)
    expect(tokens.filter((t) => t.isWord).map((t) => t.text)).toEqual([
      'Mr',
      'Bonnet’s',
      'well-known',
      'film',
      'Night',
    ])
    expect(tokens.map((t) => t.text).join('')).toBe(text)
  })

  it('normalizes curly apostrophes and case like the backend', () => {
    expect(wordKey('Don’t')).toBe("don't")
    expect(wordKey('Well-Known')).toBe('well-known')
  })

  it('treats numbers and trailing hyphens as non-words', () => {
    expect(tokenize('98-100 man-').map((t) => [t.text, t.isWord])).toEqual([
      ['98-100 ', false],
      ['man', true],
      ['-', false],
    ])
    expect(tokenize('')).toEqual([])
  })
})
