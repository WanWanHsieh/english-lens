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
    { box: { left: 10, top: 20, width: 100, height: 30 }, text: 'a', paragraph: 0, engine: 'crnn' },
    { box: { left: 10, top: 80, width: 100, height: 30 }, text: '', paragraph: -1, engine: 'crnn' },
    {
      box: { left: 10, top: 140, width: 100, height: 30 },
      text: 'b',
      paragraph: 1,
      engine: 'tesseract',
    },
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

  it('marks lines that the auto engine sent to Tesseract', () => {
    const wrapper = mount(PagePreview, {
      props: { photoUrl: 'blob:x', result: { ...RESULT, engine: 'auto' }, activeParagraph: null },
    })
    const rects = wrapper.findAll('rect')
    expect(rects.map((rect) => rect.classes().includes('tesseract'))).toEqual([false, false, true])
    expect(wrapper.text()).toContain('1 行沒把握，改用 Tesseract')
  })

  it('tells how many non-English lines were skipped', () => {
    const wrapper = mount(PagePreview, {
      props: { photoUrl: 'blob:x', result: { ...RESULT, skipped: 4 }, activeParagraph: null },
    })
    expect(wrapper.text()).toContain('略過 4 行非英文')
  })

  it('does not mark lines when an engine was chosen by hand', () => {
    const wrapper = mount(PagePreview, {
      props: { photoUrl: 'blob:x', result: RESULT, activeParagraph: null },
    })
    expect(wrapper.findAll('rect.tesseract')).toHaveLength(0)
    expect(wrapper.text()).not.toContain('改用 Tesseract')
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

describe('PagePreview region drawing', () => {
  function mountDrawing(regions: { left: number; top: number; width: number; height: number }[]) {
    const wrapper = mount(PagePreview, {
      props: { photoUrl: 'blob:x', result: null, activeParagraph: null, regions, drawing: true },
    })
    const img = wrapper.find('img')
    Object.defineProperty(img.element, 'naturalWidth', { value: 800 })
    Object.defineProperty(img.element, 'naturalHeight', { value: 600 })
    return { wrapper, img }
  }

  function pointer(type: string, x: number, y: number) {
    const event = new Event(type, { bubbles: true }) as PointerEvent
    Object.assign(event, { clientX: x, clientY: y, button: 0, pointerId: 1 })
    return event
  }

  it('converts a drag into a box in image pixels', async () => {
    const { wrapper, img } = mountDrawing([])
    await img.trigger('load')
    const layer = wrapper.find('.regions')
    // 畫面上 400x300，原圖 800x600：座標要乘 2
    layer.element.getBoundingClientRect = () =>
      ({ left: 0, top: 0, width: 400, height: 300 }) as DOMRect
    layer.element.dispatchEvent(pointer('pointerdown', 10, 20))
    layer.element.dispatchEvent(pointer('pointermove', 110, 70))
    layer.element.dispatchEvent(pointer('pointerup', 110, 70))
    expect(wrapper.emitted('update:regions')).toEqual([
      [[{ left: 20, top: 40, width: 200, height: 100 }]],
    ])
  })

  it('ignores a click without dragging', async () => {
    const { wrapper, img } = mountDrawing([])
    await img.trigger('load')
    const layer = wrapper.find('.regions')
    layer.element.getBoundingClientRect = () =>
      ({ left: 0, top: 0, width: 400, height: 300 }) as DOMRect
    layer.element.dispatchEvent(pointer('pointerdown', 10, 20))
    layer.element.dispatchEvent(pointer('pointerup', 11, 21))
    expect(wrapper.emitted('update:regions')).toBeUndefined()
  })

  it('numbers regions and removes one', async () => {
    const box = { left: 0, top: 0, width: 100, height: 50 }
    const { wrapper, img } = mountDrawing([box, { ...box, top: 100 }])
    await img.trigger('load')
    const tags = wrapper.findAll('.tag')
    expect(tags.map((tag) => tag.text().replace('×', '').trim())).toEqual(['1', '2'])
    await wrapper.findAll('.remove')[0]!.trigger('click')
    expect(wrapper.emitted('update:regions')).toEqual([[[{ ...box, top: 100 }]]])
  })
})
