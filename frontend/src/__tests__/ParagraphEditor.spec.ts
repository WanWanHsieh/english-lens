import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ParagraphEditor from '@/components/ParagraphEditor.vue'

function mountEditor(edited = false) {
  return mount(ParagraphEditor, {
    props: {
      modelValue: ['First one.', 'Second one.'],
      activeParagraph: 1,
      edited,
      engine: 'tesseract',
    },
  })
}

describe('ParagraphEditor', () => {
  it('emits the edited paragraphs without touching the others', async () => {
    const wrapper = mountEditor()
    await wrapper.findAll('textarea')[0]!.setValue('First fixed.')
    expect(wrapper.emitted('update:modelValue')).toEqual([[['First fixed.', 'Second one.']]])
  })

  it('highlights a paragraph on keyboard focus as well as hover', async () => {
    const wrapper = mountEditor()
    const textarea = wrapper.findAll('textarea')[1]!
    await textarea.trigger('focus')
    await textarea.trigger('blur')
    expect(wrapper.emitted('hover')).toEqual([[1], [null]])
    expect(wrapper.findAll('.paragraph')[1]!.classes()).toContain('active')
  })

  it('shows the engine and a reset button only after edits', () => {
    expect(mountEditor().text()).toContain('Tesseract')
    expect(mountEditor().text()).not.toContain('還原')
    expect(mountEditor(true).text()).toContain('還原')
  })

  it('labels the auto engine', () => {
    const wrapper = mount(ParagraphEditor, {
      props: { modelValue: ['x'], activeParagraph: null, edited: false, engine: 'auto' },
    })
    expect(wrapper.find('.head').text()).toContain('自動')
  })
})
