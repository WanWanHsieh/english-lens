// 與後端 elens_backend/app.py 的回應模型一致

/** auto：每行先用我的模型，沒把握的行改用 Tesseract */
export type EngineName = 'auto' | 'crnn' | 'tesseract'

/** 一行實際用了哪個引擎 */
export type LineEngine = 'crnn' | 'tesseract'

export interface Box {
  left: number
  top: number
  width: number
  height: number
}

export interface RecognizedLine {
  box: Box
  text: string
  /** 屬於第幾段；整段辨識不出文字時是 -1 */
  paragraph: number
  engine: LineEngine
}

export interface RecognizeResponse {
  engine: EngineName
  width: number
  height: number
  text: string
  paragraphs: string[]
  lines: RecognizedLine[]
  /** 看起來不是英文（圖示、中文等）而略過的行數；舊版後端沒有這個欄位 */
  skipped?: number
}

export interface LookupResponse {
  /** 整理過的查詢字（小寫、去標點） */
  word: string
  /** 實際查到的字：went 會是 go */
  lemma: string
  ipa: string | null
  /** uk：ECDICT 的英式音標；us：toeic-app 的美式音標 */
  ipa_accent: 'uk' | 'us'
  kk: string | null
  /** KK 由 IPA 換算，只是近似 */
  kk_approx: boolean
  meanings: string[]
  source: 'ecdict' | 'toeic-app'
}

export interface TranslateResponse {
  /** 和送出的段落一一對應的繁體中文 */
  translations: string[]
}
