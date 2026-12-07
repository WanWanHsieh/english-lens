import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { RecognizeResponse } from '@/api/types'
import PagePreview from '@/components/PagePreview.vue'

const RESULT: RecognizeResponse = {
  engine: 'crnn',
  width: 400,
  height: 300,
  text: 'a\n\nb',
  paragraphs: ['a', 'b'],
  lines: [
    { box: { left: 10, top: 20, width: 100, height: 30 }, text: 'a', paragraph: 0 },
    { box: { left: 10, top: 80, width: 100, height: 30 }, text: '', paragraph: -1 },
    { box: { left: 10, top: 140, width: 100, height: 30 }, text: 'b', paragraph: 1 },
  ],
}

describe('PagePreview', () => {
  it('draws one box per line in image coordinates', () => {
    const wrapper = mount(PagePreview, {
      props: { photoUrl: 'blob:x', result: RESULT, activeParagraph: 1 },
    })
    expect(wrapper.find('svg').attributes('viewBox')).toBe('0 0 400 300')
    const rects = wrapper.findAll('rect')
    expect(rects).toHaveLength(3)
    expect(rects[0]!.attributes()).toMatchObject({ x: '10', y: '20', width: '100', height: '30' })
    expect(rects[2]!.classes()).toContain('active')
    expect(rects[1]!.classes()).toContain('empty')
    expect(wrapper.text()).toContain('找到 3 行、2 段')
  })

  it('reports hovered paragraph, ignoring lines without text', async () => {
    const wrapper = mount(PagePreview, {
      props: { photoUrl: 'blob:x', result: RESULT, activeParagraph: null },
    })
    const rects = wrapper.findAll('rect')
    await rects[0]!.trigger('mouseenter')
    await rects[1]!.trigger('mouseenter')
    await rects[1]!.trigger('mouseleave')
    expect(wrapper.emitted('hover')).toEqual([[0], [null], [null]])
  })

  it('shows only the photo before recognition', () => {
    const wrapper = mount(PagePreview, {
      props: { photoUrl: 'blob:x', result: null, activeParagraph: null },
    })
    expect(wrapper.find('img').attributes('src')).toBe('blob:x')
    expect(wrapper.find('svg').exists()).toBe(false)
  })
})
