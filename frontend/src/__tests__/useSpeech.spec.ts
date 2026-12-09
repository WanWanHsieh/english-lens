import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, ref } from 'vue'

import { pickVoice, RESTART_DELAY_MS, useSpeech } from '@/composables/useSpeech'
import { splitSentences } from '@/utils/sentences'

class FakeUtterance {
  text: string
  lang = ''
  rate = 1
  voice: SpeechSynthesisVoice | null = null
  onend: (() => void) | null = null
  onerror: ((event: { error: string }) => void) | null = null
  constructor(text: string) {
    this.text = text
  }
}

function voice(name: string, lang: string): SpeechSynthesisVoice {
  return { name, lang, localService: true, default: false, voiceURI: name } as SpeechSynthesisVoice
}

const VOICES = [
  voice('Microsoft David', 'en-US'),
  voice('Microsoft Aria Online (Natural)', 'en-US'),
  voice('Microsoft George', 'en-GB'),
  voice('Microsoft Hanhan', 'zh-TW'),
]

let spoken: FakeUtterance[]
let synth: {
  speak: ReturnType<typeof vi.fn>
  cancel: ReturnType<typeof vi.fn>
  getVoices: () => SpeechSynthesisVoice[]
  addEventListener: ReturnType<typeof vi.fn>
  removeEventListener: ReturnType<typeof vi.fn>
}

beforeEach(() => {
  spoken = []
  synth = {
    speak: vi.fn((utterance: FakeUtterance) => spoken.push(utterance)),
    cancel: vi.fn(),
    getVoices: () => VOICES,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }
  vi.stubGlobal('speechSynthesis', synth)
  vi.stubGlobal('SpeechSynthesisUtterance', FakeUtterance)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

function setup(paragraphs = ['One. Two.', 'Three.']) {
  const text = ref(paragraphs)
  const scope = effectScope()
  const sentences = scope.run(() => {
    const list = ref(splitSentences(text.value))
    return list
  })!
  const speech = scope.run(() => useSpeech(sentences))!
  return { speech, sentences, scope }
}

describe('pickVoice', () => {
  it('prefers a natural voice with the chosen accent', () => {
    expect(pickVoice(VOICES, 'en-US')?.name).toBe('Microsoft Aria Online (Natural)')
    expect(pickVoice(VOICES, 'en-GB')?.name).toBe('Microsoft George')
  })

  it('falls back to any English voice, then to none', () => {
    expect(pickVoice([voice('Daniel', 'en_AU')], 'en-GB')?.name).toBe('Daniel')
    expect(pickVoice([voice('Hanhan', 'zh-TW')], 'en-US')).toBeNull()
  })
})

describe('useSpeech', () => {
  it('reads sentence by sentence and tracks the current one', () => {
    const { speech } = setup()

    speech.play()
    expect(spoken.map((u) => u.text)).toEqual(['One.'])
    expect(spoken[0]!.lang).toBe('en-US')
    expect(spoken[0]!.voice?.name).toContain('Aria')
    expect(speech.current.value).toBe(0)

    spoken[0]!.onend?.()
    spoken[1]!.onend?.()
    expect(spoken.map((u) => u.text)).toEqual(['One.', 'Two.', 'Three.'])
    expect(speech.current.value).toBe(2)

    spoken[2]!.onend?.()
    expect(speech.state.value).toBe('idle')
    expect(speech.current.value).toBeNull()
  })

  it('reads only one paragraph and stops at its end', () => {
    const { speech } = setup(['Zero.', 'One. Two.', 'Three.'])
    speech.playParagraph(1)
    expect(spoken.map((u) => u.text)).toEqual(['One.'])
    expect(speech.paragraph.value).toBe(1)

    spoken[0]!.onend?.()
    expect(spoken.at(-1)!.text).toBe('Two.')
    spoken[1]!.onend?.()
    expect(spoken).toHaveLength(2)
    expect(speech.state.value).toBe('idle')
    expect(speech.paragraph.value).toBeNull()
  })

  it('resuming a paused paragraph still stops at its end; reading all clears the limit', () => {
    const { speech } = setup(['One. Two.', 'Three.'])
    speech.playParagraph(0)
    speech.toggle()
    speech.toggle()
    expect(speech.paragraph.value).toBe(0)

    speech.play(0) // 點句子：從那裡一路念下去
    expect(speech.paragraph.value).toBeNull()
    spoken.at(-1)!.onend?.()
    spoken.at(-1)!.onend?.()
    expect(spoken.at(-1)!.text).toBe('Three.')
  })

  it('starts from a clicked sentence', () => {
    const { speech } = setup()
    speech.play(1)
    expect(spoken[0]!.text).toBe('Two.')
  })

  it('pauses on the current sentence and resumes from its start', () => {
    const { speech } = setup()
    speech.play()
    spoken[0]!.onend?.()
    speech.toggle()
    expect(speech.state.value).toBe('paused')
    expect(speech.current.value).toBe(1)

    spoken[1]!.onend?.() // 被取消的句子之後才觸發 onend：不能跳到下一句
    expect(spoken).toHaveLength(2)

    speech.toggle()
    expect(spoken.at(-1)!.text).toBe('Two.')
    expect(speech.state.value).toBe('playing')
  })

  it('restarts the current sentence once the rate or accent settles', async () => {
    vi.useFakeTimers()
    try {
      const { speech } = setup()
      speech.play()
      for (const value of [0.9, 0.8]) {
        speech.rate.value = value // 拖滑桿：連續改值
        await nextTick()
      }
      expect(spoken).toHaveLength(1) // 還沒停手，不重念
      vi.advanceTimersByTime(RESTART_DELAY_MS)
      expect(spoken).toHaveLength(2)
      expect(spoken.at(-1)).toMatchObject({ text: 'One.', rate: 0.8 })

      speech.accent.value = 'en-GB'
      await nextTick()
      vi.advanceTimersByTime(RESTART_DELAY_MS)
      expect(spoken.at(-1)!.voice?.name).toBe('Microsoft George')
      spoken[0]!.onend?.() // 舊的 utterance 結束不影響
      expect(spoken).toHaveLength(3)
    } finally {
      vi.useRealTimers()
    }
  })

  it('ignores the end of a sentence that was replaced by a click', () => {
    const { speech } = setup()
    speech.play(0)
    speech.play(2)
    spoken[0]!.onend?.()
    expect(spoken.map((u) => u.text)).toEqual(['One.', 'Three.'])
    expect(speech.current.value).toBe(2)
  })

  it('stops when the text changes', async () => {
    const { speech, sentences } = setup()
    speech.play()
    sentences.value = splitSentences(['Edited.'])
    await nextTick()
    expect(speech.state.value).toBe('idle')
    expect(speech.current.value).toBeNull()
  })

  it('pauses when another app interrupts the speech', () => {
    const { speech } = setup()
    speech.play(1)
    spoken[0]!.onerror?.({ error: 'interrupted' })
    expect(speech.state.value).toBe('paused')
    expect(speech.current.value).toBe(1)
    spoken[0]!.onend?.()
    expect(spoken).toHaveLength(1)
  })

  it('stops on a real speech error', () => {
    const { speech } = setup()
    speech.play()
    spoken[0]!.onerror?.({ error: 'synthesis-failed' })
    expect(speech.state.value).toBe('idle')
    expect(speech.current.value).toBeNull()
  })

  it('ignores callbacks after stop', () => {
    const { speech } = setup()
    speech.play()
    speech.stop()
    spoken[0]!.onend?.()
    spoken[0]!.onerror?.({ error: 'synthesis-failed' })
    expect(spoken).toHaveLength(1)
    expect(speech.state.value).toBe('idle')
  })

  it('says a single word with the chosen accent and pauses reading', () => {
    const { speech } = setup()
    speech.play(1)
    speech.rate.value = 1.3
    speech.sayWord('agenda', 'en-GB')
    expect(speech.state.value).toBe('paused')
    expect(spoken.at(-1)).toMatchObject({ text: 'agenda', lang: 'en-GB', rate: 1 })
    expect(spoken.at(-1)!.voice?.name).toBe('Microsoft George')
    spoken[0]!.onend?.() // 被暫停的句子結束不會接著念
    spoken.at(-1)!.onend?.()
    expect(spoken).toHaveLength(2)
    expect(speech.hasAccent('en-GB')).toBe(true)
  })

  it('cancels speech when disposed', () => {
    const { speech, scope } = setup()
    speech.play()
    scope.stop()
    expect(synth.cancel).toHaveBeenCalled()
    expect(synth.removeEventListener).toHaveBeenCalled()
  })
})
