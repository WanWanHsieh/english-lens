# english-lens

## 專案定位
作品集等級的「拍照英文擷取＋朗讀」網站，延伸自 Python 深度學習課程（CNN、LSTM）。
拍一整頁印刷英文 → 自己訓練的 CRNN 辨識文字 → 整篇朗讀並標亮目前句子 → 點單字查音標、發音、中文。
對象是面試官與英文學習者（使用者本人也在準備多益）。

## 已定案的需求（2026-12-04）
- 深度學習主角：自己訓練 CRNN（CNN＋雙向 LSTM＋CTC），不改用現成 OCR API；Tesseract 只當比較基準與可切換引擎。
- 訓練資料：程式自動合成文字行圖片（多字型＋雜訊／模糊／傾斜），不需人工標註。
- 只做印刷體英文；不做手寫、彎曲書頁、中文辨識、登入、資料庫。
- 框選辨識區（2026-12-07）：照片上拉一個或多個框，只辨識框內，依框的順序接成段落；不框就辨識整張。
- 「辨識所有欄」開關（2026-12-07）：預設只留主欄；打開時保留所有欄，一欄念完再念下一欄。
- 整段翻譯（2026-12-07 需求變更，原本不做）：側欄「翻譯」分頁，一段英文對一段中文，點中文段落標亮對應英文。
  用離線模型 Helsinki-NLP opus-mt-en-zh（CTranslate2 執行），OpenCC s2twp 轉繁體；翻修正後的文字，改了要按「重新翻譯」。
  模型檔放 D 槽、不進 git 也不進 Docker 映像（唯讀掛載）。
- 不做：自動找出書頁並拉正（v3）、手寫／卡通字體、翻譯結果存檔。
- 整頁：OpenCV 切行 → 逐行辨識 → 接回段落（含行尾連字號）。
- 朗讀：瀏覽器內建語音（Web Speech API），可暫停、調速度、美式／英式；念到的句子標亮，點句子從那裡開始念。
- 點單字：KK＋IPA 都顯示、美式／英式發音、中文意思（ECDICT 離線字典，授權待確認）。
  KK 優先用 toeic-app 手工整理的資料，沒有的由 IPA 換算並標「近似」。
- 辨識結果可以手動修正；辨識引擎可切換「我的模型／Tesseract」。
- 串接 toeic-app（桌面 `toeic-app`，純前端 PWA）：v3 才做，改 toeic-app 前要另外跟使用者確認。

## 分版
| 版本 | 內容 |
|---|---|
| v1 | 合成資料、CRNN 單行辨識、和 Tesseract 比較（CER／WER） |
| v2 | 整頁辨識、接回段落、整篇朗讀＋句子標亮、點單字查詢；框選辨識區、所有欄、離線翻譯 |
| v3 | 串接 toeic-app、真實照片評估報告 |

## 技術
- Python 3.14 + uv workspace（目前只有 `ml`，v2 加 `backend`）；設定沿用 fruit-lens。
- 後端 FastAPI；前端 Vue 3 + TypeScript + Vite + Naive UI。
- 合成資料字型取自本機 `C:\Windows\Fonts`（字型有版權，只在本機產生訓練圖片，不放進 repo）。

## 做法（覆寫全域團隊流程）
- 主對話直接實作，不派 pm／architect／designer；完成一個段落才派一次 reviewer。
- 一次做一個步驟，做完跟使用者確認再做下一步。

## 常用指令
- 安裝：`uv sync`
- 測試：`uv run pytest`；檢查：`uv run ruff check .`、`uv run mypy ml/src`
- 產生合成資料：`uv run elens-ml synth --out data/synth/sample --count 200 --preview`

## 怎樣算完成
- `docker compose up --build` 一行在本機跑起來。
- README 有模型比較表（合成資料 vs 真實照片）、截圖、已知限制。

## 省 token
- 不讀 data/ 底下的圖片（只看 preview.png），也不讀 models/ 的模型檔。
- 訓練輸出寫進 .tmp/ 的 log，只看最後摘要。
