// 與後端 elens_backend/app.py 的回應模型一致

export type EngineName = 'crnn' | 'tesseract'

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
}

export interface RecognizeResponse {
  engine: EngineName
  width: number
  height: number
  text: string
  paragraphs: string[]
  lines: RecognizedLine[]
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
