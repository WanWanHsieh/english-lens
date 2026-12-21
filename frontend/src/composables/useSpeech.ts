import { computed, onScopeDispose, ref, shallowRef, watch, type Ref } from 'vue'

import type { Sentence } from '@/utils/sentences'

export type Accent = 'en-US' | 'en-GB'
export type SpeechState = 'idle' | 'playing' | 'paused'

export const MIN_RATE = 0.6
export const MAX_RATE = 1.4
export const RESTART_DELAY_MS = 300

// 系統內建語音裡，這些名字通常是比較自然的神經網路語音
const NATURAL_VOICE = /natural|neural|online|google|premium|enhanced/i

function langOf(voice: SpeechSynthesisVoice): string {
  return voice.lang.replace('_', '-').toLowerCase()
}

/** 挑一個符合口音的英文語音；沒有對應口音時退回任何英文語音 */
export function pickVoice(
  voices: readonly SpeechSynthesisVoice[],
  accent: Accent,
): SpeechSynthesisVoice | null {
  const matching = voices.filter((voice) => langOf(voice) === accent.toLowerCase())
  const english = voices.filter((voice) => langOf(voice).startsWith('en'))
  for (const pool of [matching, english]) {
    const natural = pool.find((voice) => NATURAL_VOICE.test(voice.name))
    if (natural) return natural
    if (pool[0]) return pool[0]
  }
  return null
}

/**
 * 用瀏覽器內建語音（Web Speech API）逐句朗讀。
 *
 * 一句一個 utterance：Chrome 念太長的文字會在十幾秒後中斷，逐句念也才知道念到哪一句。
 * 暫停用「取消並記住第幾句」實作，繼續時從那一句開頭重念；
 * 各瀏覽器的 speechSynthesis.pause() 行為不一致（有的語音按了沒反應）。
 */
export function useSpeech(sentences: Readonly<Ref<readonly Sentence[]>>) {
  const synth: SpeechSynthesis | null =
    typeof window !== 'undefined' && 'speechSynthesis' in window ? window.speechSynthesis : null
  const supported = synth !== null

  const accent = ref<Accent>('en-US')
  const rate = ref(1)
  const state = ref<SpeechState>('idle')
  /** 正在念（或暫停在）第幾句 */
  const current = ref<number | null>(null)
  /** 目前這句念到的單字（在句子文字裡的位置）；語音不回報單字邊界時一直是 null */
  const word = ref<{ start: number; end: number } | null>(null)
  /** 只念一段時，念完這句（含）就停；null 表示一路念到最後 */
  const stopAfter = ref<number | null>(null)
  /** 正在只念（或暫停在）哪一段；朗讀全文時是 null */
  const paragraph = computed(() =>
    stopAfter.value !== null && current.value !== null
      ? (sentences.value[current.value]?.paragraph ?? null)
      : null,
  )
  const voices = shallowRef<SpeechSynthesisVoice[]>([])
  const voice = computed(() => pickVoice(voices.value, accent.value))
  /** 找不到所選口音的語音，改用其他英文語音 */
  const accentFallback = computed(
    () => voice.value !== null && langOf(voice.value) !== accent.value.toLowerCase(),
  )

  // 每次重新開始念都換一個代號：被取消的 utterance 之後才觸發的 onend 要忽略
  let generation = 0
  // Chrome 的 utterance 若只被閉包引用，可能被回收而不觸發 onend，朗讀就停在半路
  const keepAlive = new Set<SpeechSynthesisUtterance>()
  let restartTimer: ReturnType<typeof setTimeout> | undefined

  function loadVoices() {
    if (synth) voices.value = synth.getVoices()
  }

  function speakAt(index: number) {
    if (!synth) return
    const sentence = sentences.value[index]
    generation += 1
    const mine = generation
    synth.cancel()
    keepAlive.clear()
    if (!sentence) {
      state.value = 'idle'
      current.value = null
      stopAfter.value = null
      return
    }
    current.value = index
    state.value = 'playing'
    word.value = null
    const utterance = new SpeechSynthesisUtterance(sentence.text)
    utterance.onboundary = (event) => {
      if (mine !== generation || event.name !== 'word') return
      const start = event.charIndex
      // 有的瀏覽器沒有 charLength：念到下一個空白為止
      const rest = sentence.text.slice(start)
      const length = event.charLength || (/^\S+/.exec(rest)?.[0].length ?? 0)
      word.value = length > 0 ? { start, end: start + length } : null
    }
    utterance.lang = accent.value
    utterance.voice = voice.value
    utterance.rate = rate.value
    utterance.onend = () => {
      if (mine !== generation || state.value !== 'playing') return
      if (stopAfter.value !== null && index >= stopAfter.value) stop()
      else speakAt(index + 1)
    }
    utterance.onerror = (event) => {
      if (mine !== generation) return // 自己取消的（換句、暫停、停止）
      generation += 1
      if (event.error === 'interrupted' || event.error === 'canceled') {
        state.value = 'paused' // 被別的分頁或系統搶走語音：停在這句，可以按繼續
        return
      }
      state.value = 'idle'
      current.value = null
    }
    keepAlive.add(utterance)
    synth.speak(utterance)
  }

  /** 不給位置：從目前這句繼續（暫停後繼續，只念一段的也照樣念完那段就停）；給位置：從那句一路念下去 */
  function play(from?: number) {
    if (from !== undefined || state.value === 'idle') stopAfter.value = null
    speakAt(from ?? current.value ?? 0)
  }

  /** 只念第幾段，念完就停 */
  function playParagraph(index: number) {
    const members = sentences.value.filter((sentence) => sentence.paragraph === index)
    const first = members[0]
    const last = members.at(-1)
    if (!first || !last) return
    stopAfter.value = last.index
    speakAt(first.index)
  }

  function pause() {
    if (state.value !== 'playing') return
    clearTimeout(restartTimer)
    keepAlive.clear()
    generation += 1
    synth?.cancel()
    state.value = 'paused'
  }

  function stop() {
    clearTimeout(restartTimer)
    keepAlive.clear()
    generation += 1
    synth?.cancel()
    state.value = 'idle'
    current.value = null
    stopAfter.value = null
    word.value = null
  }

  function toggle() {
    if (state.value === 'playing') pause()
    else play()
  }

  /** 念一個單字（查詢卡的發音按鈕）；正在朗讀就先暫停 */
  function sayWord(text: string, wordAccent: Accent) {
    if (!synth) return
    pause()
    generation += 1
    keepAlive.clear()
    synth.cancel()
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.lang = wordAccent
    utterance.voice = pickVoice(voices.value, wordAccent)
    utterance.rate = Math.min(rate.value, 1) // 單字念慢一點比較聽得清楚
    keepAlive.add(utterance)
    synth.speak(utterance)
  }

  /** 這台裝置有沒有這個口音的語音 */
  function hasAccent(target: Accent): boolean {
    return voices.value.some((item) => langOf(item) === target.toLowerCase())
  }

  // 念到一半調速度或換口音：從目前這句用新設定重念。
  // 拖滑桿會連續改值，等停手 300ms 再重念，避免聲音斷斷續續
  watch([rate, accent], () => {
    if (state.value !== 'playing') return
    clearTimeout(restartTimer)
    restartTimer = setTimeout(() => {
      if (state.value === 'playing' && current.value !== null) speakAt(current.value)
    }, RESTART_DELAY_MS)
  })
  // 文字被修改或換了一張照片：句子編號已經對不上，直接停止
  watch(sentences, stop)

  if (synth) {
    loadVoices()
    synth.addEventListener('voiceschanged', loadVoices)
  }
  onScopeDispose(() => {
    synth?.removeEventListener('voiceschanged', loadVoices)
    stop()
  })

  return {
    supported,
    accent,
    rate,
    state,
    current,
    word,
    voice,
    accentFallback,
    paragraph,
    play,
    playParagraph,
    pause,
    stop,
    toggle,
    sayWord,
    hasAccent,
  }
}
