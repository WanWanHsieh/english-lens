import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { LookupResponse } from '@/api/types'
import WordCard from '@/components/WordCard.vue'
import type { LookupStatus } from '@/composables/useLookup'

const AGENDA: LookupResponse = {
  word: 'agendas',
  lemma: 'agenda',
  ipa: 'əˈdʒɛndə',
  ipa_accent: 'us',
  kk: '[əˋdʒɛndə]',
  kk_approx: false,
  meanings: ['n. 議程', 'n. 待辦事項'],
  source: 'toeic-app',
}

function mountCard(status: LookupStatus, entry: LookupResponse | null, hasUk = true) {
  return mount(WordCard, {
    props: { word: 'Agendas', status, entry, error: '查詢失敗', hasUs: true, hasUk },
  })
}

describe('WordCard', () => {
  it('shows KK, IPA, the lemma and meanings', () => {
    const text = mountCard('found', AGENDA).text()
    expect(text).toContain('原形 agenda')
    expect(text).toContain('[əˋdʒɛndə]')
    expect(text).toContain('/əˈdʒɛndə/')
    expect(text).toContain('n. 待辦事項')
    expect(text).toContain('多益單字')
    expect(text).not.toContain('近似') // 手工 KK 不標近似
  })

  it('does not show the lemma when it only differs by apostrophe or case', () => {
    const entry = { ...AGENDA, word: "don't", lemma: "don't" }
    const wrapper = mount(WordCard, {
      props: { word: 'Don’t', status: 'found', entry, error: null, hasUs: true, hasUk: true },
    })
    expect(wrapper.text()).not.toContain('原形')
  })

  it('marks converted KK as approximate', () => {
    const text = mountCard('found', { ...AGENDA, kk_approx: true, source: 'ecdict' }).text()
    expect(text).toContain('近似')
    expect(text).toContain('ECDICT')
  })

  it('explains missing words and errors', () => {
    expect(mountCard('missing', null).text()).toContain('字典裡查不到')
    expect(mountCard('error', null).text()).toContain('查詢失敗')
  })

  it('emits pronunciation, read-from and close actions', async () => {
    const wrapper = mountCard('found', AGENDA, false)
    expect(wrapper.text()).toContain('沒有英式語音')
    const buttons = wrapper.findAll('button')
    const byText = (label: string) => buttons.find((b) => b.text().includes(label))!
    await byText('🔊 英式').trigger('click')
    await byText('🔊 美式').trigger('click')
    await byText('從這句開始念').trigger('click')
    await wrapper.get('button[aria-label="關閉"]').trigger('click')
    expect(wrapper.emitted('say')).toEqual([['en-GB'], ['en-US']])
    expect(wrapper.emitted('readFrom')).toHaveLength(1)
    expect(wrapper.emitted('close')).toHaveLength(1)
  })
})
