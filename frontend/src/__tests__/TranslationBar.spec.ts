import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import TranslationBar from '@/components/TranslationBar.vue'
import type { TranslationStatus } from '@/composables/useTranslation'

function mountBar(
  props: Partial<{
    status: TranslationStatus
    error: string | null
    stale: boolean
    enabled: boolean
  }>,
) {
  return mount(TranslationBar, {
    props: { status: 'idle', error: null, stale: false, enabled: true, ...props },
  })
}

describe('TranslationBar', () => {
  it('turning the switch on updates the model', async () => {
    const wrapper = mountBar({ enabled: false })
    await wrapper.get('[role="switch"]').trigger('click')
    expect(wrapper.emitted('update:enabled')).toEqual([[true]])
    await wrapper.get('.label').trigger('click')
    expect(wrapper.emitted('update:enabled')).toHaveLength(2)
  })

  it('shows progress, errors and a retranslate button only while enabled', async () => {
    expect(mountBar({ status: 'loading' }).text()).toContain('翻譯中')
    const stale = mountBar({ status: 'done', stale: true })
    expect(stale.text()).toContain('文字改過了')
    await stale
      .findAll('button')
      .find((b) => b.text() === '重新翻譯')!
      .trigger('click')
    expect(stale.emitted('retranslate')).toHaveLength(1)
    expect(mountBar({ status: 'error', error: '翻譯失敗' }).text()).toContain('再試一次')
    expect(mountBar({ status: 'loading', enabled: false }).text()).not.toContain('翻譯中')
  })
})
