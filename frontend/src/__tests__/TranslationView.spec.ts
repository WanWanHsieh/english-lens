import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import TranslationView from '@/components/TranslationView.vue'

const BASE = {
  source: ['Hello.', 'Bye.'],
  translations: ['你好。', '再見。'],
  status: 'done' as const,
  error: null,
  stale: false,
  activeParagraph: null,
}

describe('TranslationView', () => {
  it('pairs each English paragraph with its translation', () => {
    const wrapper = mount(TranslationView, { props: BASE })
    const pairs = wrapper.findAll('.pair')
    expect(pairs).toHaveLength(2)
    expect(pairs[1]!.find('.english').text()).toBe('Bye.')
    expect(pairs[1]!.find('.chinese').text()).toBe('再見。')
    expect(wrapper.text()).not.toContain('文字改過了')
  })

  it('pins a paragraph on click and unpins on second click', async () => {
    const wrapper = mount(TranslationView, { props: { ...BASE, pinned: null } })
    const pair = wrapper.findAll('.pair')[1]!
    await pair.trigger('click')
    expect(wrapper.emitted('update:pinned')).toEqual([[1]])
    await wrapper.setProps({ pinned: 1 })
    expect(pair.classes()).toContain('active')
    await pair.trigger('click')
    expect(wrapper.emitted('update:pinned')!.at(-1)).toEqual([null])
  })

  it('asks to retranslate when the text changed', async () => {
    const wrapper = mount(TranslationView, { props: { ...BASE, stale: true } })
    expect(wrapper.text()).toContain('文字改過了')
    await wrapper.find('button').trigger('click')
    expect(wrapper.emitted('retranslate')).toHaveLength(1)
  })
})
