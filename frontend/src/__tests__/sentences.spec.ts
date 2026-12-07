import { describe, expect, it } from 'vitest'

import { splitParagraph, splitSentences } from '@/utils/sentences'

function texts(paragraph: string): string[] {
  return splitParagraph(paragraph).map(({ start, end }) => paragraph.slice(start, end).trim())
}

describe('splitParagraph', () => {
  it('splits on sentence-ending punctuation', () => {
    expect(texts('Good evening, everyone. Were you there? Yes!')).toEqual([
      'Good evening, everyone.',
      'Were you there?',
      'Yes!',
    ])
  })

  it('keeps titles, initials and abbreviations inside the sentence', () => {
    expect(texts('Our host is Mr. Frederic Bonnet. He met J. Smith at 9 a.m. Today.')).toEqual([
      'Our host is Mr. Frederic Bonnet.',
      'He met J. Smith at 9 a.m. Today.',
    ])
  })

  it('does not split decimals or a lowercase continuation', () => {
    expect(texts('It costs 3.50 dollars. The price, e.g. this one, is low.')).toEqual([
      'It costs 3.50 dollars.',
      'The price, e.g. this one, is low.',
    ])
  })

  it('splits after a plain word that is not an abbreviation', () => {
    expect(texts('I said no. Then I left.')).toEqual(['I said no.', 'Then I left.'])
  })

  it('keeps closing quotes with their sentence', () => {
    expect(texts('He said, "Welcome." Then he left.')).toEqual([
      'He said, "Welcome."',
      'Then he left.',
    ])
  })

  it('keeps a trailing fragment without punctuation', () => {
    expect(texts('First one. and then a fragment')).toEqual(['First one. and then a fragment'])
    expect(texts('Done. Trailing words')).toEqual(['Done.', 'Trailing words'])
  })

  it('merges punctuation-only pieces into the previous sentence', () => {
    expect(texts('Really?! ...')).toEqual(['Really?! ...'])
    expect(texts('')).toEqual([])
    expect(texts('   ')).toEqual([])
  })
})

describe('splitSentences', () => {
  it('numbers sentences across paragraphs with offsets into each paragraph', () => {
    const paragraphs = ['One. Two.', 'Three.']
    const sentences = splitSentences(paragraphs)
    expect(sentences.map((s) => [s.index, s.paragraph, s.text])).toEqual([
      [0, 0, 'One.'],
      [1, 0, 'Two.'],
      [2, 1, 'Three.'],
    ])
    const second = sentences[1]!
    expect(paragraphs[0]!.slice(second.start, second.end)).toBe('Two.')
  })
})
