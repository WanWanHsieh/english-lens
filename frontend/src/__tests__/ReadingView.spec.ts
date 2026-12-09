import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ReadingView from '@/components/ReadingView.vue'
import { splitSentences } from '@/utils/sentences'

const sentences = splitSentences(['Good evening. Welcome, everyone!', 'Second paragraph.'])

function mountView(selected: { sentence: number; token: number; text: string } | null = null) {
  return mount(ReadingView, { props: { sentences, current: 1, selected } })
}

describe('ReadingView', () => {
  it('renders paragraphs, sentences and highlights the current one', () => {
    const wrapper = mountView()
    expect(wrapper.findAll('p')).toHaveLength(2)
    expect(wrapper.findAll('.sentence')).toHaveLength(3)
    expect(wrapper.get('.sentence.current').text()).toBe('Welcome, everyone!')
  })

  it('clicking a word looks it up instead of reading from the sentence', async () => {
    const wrapper = mountView()
    const word = wrapper.findAll('.word').find((w) => w.text() === 'everyone')!
    await word.trigger('click')
    expect(wrapper.emitted('word')).toEqual([[{ sentence: 1, token: 2, text: 'everyone' }]])
    expect(wrapper.emitted('select')).toBeUndefined()
  })

  it('clicking punctuation or pressing Enter reads from the sentence', async () => {
    const wrapper = mountView()
    await wrapper.findAll('.sentence')[0]!.trigger('click')
    await wrapper.findAll('.sentence')[2]!.trigger('keydown', { key: 'Enter' })
    expect(wrapper.emitted('select')).toEqual([[0], [2]])
  })

  it('each paragraph has a speaker button that reads only that paragraph', async () => {
    const wrapper = mountView()
    const buttons = wrapper.findAll('button.speak')
    expect(buttons).toHaveLength(2)
    expect(buttons[0]!.attributes('aria-label')).toBe('念這段')
    await buttons[1]!.trigger('click')
    expect(wrapper.emitted('paragraph')).toEqual([[1]])
    expect(wrapper.emitted('select')).toBeUndefined()
  })

  it('the speaker of the paragraph being read turns into a stop button', async () => {
    const wrapper = mountView()
    await wrapper.setProps({ speaking: 0 })
    const buttons = wrapper.findAll('button.speak')
    expect(buttons[0]!.classes()).toContain('active')
    expect(buttons[0]!.attributes('aria-label')).toBe('停止念這段')
    expect(buttons[1]!.classes()).not.toContain('active')
  })

  it('shows each paragraph translation under the English and pins it on click', async () => {
    const wrapper = mountView()
    expect(wrapper.find('.chinese').exists()).toBe(false)
    await wrapper.setProps({ translations: ['晚安。歡迎大家！', '第二段。'], pinned: 1 })
    const chinese = wrapper.findAll('.chinese')
    expect(chinese.map((c) => c.text())).toEqual(['晚安。歡迎大家！', '第二段。'])
    expect(chinese[1]!.classes()).toContain('pinned')
    await chinese[0]!.trigger('click')
    expect(wrapper.emitted('pin')).toEqual([[0]])
    expect(wrapper.emitted('select')).toBeUndefined()
  })

  it('marks the picked word', () => {
    const wrapper = mountView({ sentence: 0, token: 0, text: 'Good' })
    expect(wrapper.get('.word.selected').text()).toBe('Good')
  })
})
