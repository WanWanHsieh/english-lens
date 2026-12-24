# English Lens 拍照英文朗讀

[![CI](https://github.com/WanWanHsieh/english-lens/actions/workflows/ci.yml/badge.svg)](https://github.com/WanWanHsieh/english-lens/actions/workflows/ci.yml)

拍一整頁印刷英文，用**自己訓練的文字辨識模型（CRNN）**轉成文字，整篇朗讀並標亮正在念的句子；點不懂的單字可以看 KK／IPA 音標、聽發音、查中文。

> 🎡 更多作品都在 **[小丸童樂園](https://wanwanhsieh.github.io/xiaowantong-park/)**

![辨識、朗讀、查單字畫面](docs/images/screenshot-reading.png)

## 功能
- **整頁辨識**：文字偵測模型（DBNet）找出文字位置 → OpenCV 切出每一行 → 逐行用 CRNN 辨識 → 依行距接回段落（行尾連字號會接回單字）。照片上會畫出每一行的框，朗讀到的段落同步標亮。
- **自動拉正書頁**：選好照片後，後端找出書頁四個角做透視校正（傾斜、斜拍、背景雜亂都適用），畫面顯示拉正後的圖，可切回原圖；找不到書頁就用原圖。
- **框選辨識區**：在照片上拉一個或多個框，只辨識框內，依框的編號順序接成段落；不框就辨識整張。
- **辨識所有欄**：預設只留文字最多的主欄（避開旁邊的註解、攤開的另一頁）；打開後保留所有欄，一欄念完再念下一欄。
- **辨識引擎可切換**：預設「自動」——每行先用自己的 CRNN，沒把握又不像英文的行改用 Tesseract，照片上以橘色虛線標出；也可以固定用「我的模型（CRNN）」或 Tesseract，方便現場比較。
- **整篇朗讀**：用瀏覽器內建語音，可暫停、調速度、切美式／英式；念到的句子標亮，點任何一句就從那裡開始念。
- **點單字查詢**：KK 與 IPA 音標、美式／英式發音、中文意思。KK 優先用 toeic-app 手工整理的資料，沒有的由 IPA 換算並標「近似」。
- **手動修正**：辨識錯的字可以在「修正文字」分頁直接改，朗讀和查字都跟著用改過的文字。
- **中文翻譯**：朗讀頁打開「顯示中文」，每段英文下面直接顯示中文（會記住這台裝置的選擇），點中文會標亮照片上那段。用離線模型（opus-mt-en-zh）翻譯，再以 OpenCC 轉成台灣繁體用詞；改了文字要按「重新翻譯」。

## 快速開始（Docker）
需要 Docker Desktop。CRNN 模型檔不放進 git，請先從 [Release v2.4.0](https://github.com/WanWanHsieh/english-lens/releases/tag/v2.4.0) 下載 `crnn-hand2.keras`（約 30 MB）放到 `models/`；沒有模型時只能用 Tesseract。
模型以 B-MOD 資料集微調，**僅供非商業研究與展示**。

```bash
gh release download v2.4.0 --repo WanWanHsieh/english-lens --pattern crnn-hand2.keras --dir models
```

翻譯模型（選用，約 80 MB）也不放進 git；沒有時打開「顯示中文」會顯示找不到模型，其他功能照常。
從 Hugging Face 下載 [Helsinki-NLP/opus-mt-en-zh](https://huggingface.co/Helsinki-NLP/opus-mt-en-zh) 後轉成 CTranslate2 int8 格式
（轉檔要暫時用到 transformers 與 torch，裝在 uvx 的臨時環境，不會加進專案）：
```bash
uvx --from ctranslate2 --with transformers --with torch --with sentencepiece ct2-transformers-converter   --model Helsinki-NLP/opus-mt-en-zh --output_dir models/opus-mt-en-zh-ct2   --quantization int8 --copy_files source.spm target.spm README.md
```
模型放在別的地方（例如 D 槽）時，啟動前設 `ELENS_TRANSLATE_MODEL_DIR`（Docker）或 `ELENS_TRANSLATE_MODEL`（本機開發）。

文字偵測模型（建議，約 2.4 MB）也不放進 git；沒有時自動改用規則式切行，有插圖、色塊、橫線的頁面比較容易切錯。
從 [OpenCV Model Zoo](https://github.com/opencv/opencv_zoo/tree/main/models/text_detection_ppocr) 下載（Apache-2.0）：
```bash
mkdir -p models/ppocrv3-det
curl -fL -o models/ppocrv3-det/text_detection_en_ppocrv3_2023may.onnx https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/text_detection_ppocr/text_detection_en_ppocrv3_2023may.onnx
curl -fL -o models/ppocrv3-det/LICENSE https://raw.githubusercontent.com/opencv/opencv_zoo/main/models/text_detection_ppocr/LICENSE
```

```bash
docker compose up --build
```
- 電腦上開 http://localhost:8080 。8080 被其他程式佔用時，改用 `ELENS_WEB_PORT=8081 docker compose up --build`（PowerShell：先 `$env:ELENS_WEB_PORT=8081`）。
- 同一個區網的手機用 `http://<這台電腦的 IP>:8080` 連線，可以直接拍照。
  **這個服務沒有登入**，請只在信任的網路上開。
- 可以用 [docs/images/sample-page.jpg](docs/images/sample-page.jpg)（程式產生的範例頁）試辨識。

## 為什麼自己訓練模型
現成 OCR 很成熟，但這個專案的目的是展示深度學習：CRNN 由 **CNN（看圖抽特徵）＋雙向 LSTM（由左到右讀成一串字）＋CTC 損失（不用標出每個字母位置）** 組成，
最後會和 Tesseract 比較字元錯誤率（CER）與單字錯誤率（WER），並分析真實照片上認錯的原因。

## 模型成績（v1）
CER＝字元錯誤率、WER＝單字錯誤率，越低越好。WER 可能超過 100%（辨識出比正確答案更多的錯字）。

### 真實手機照片：B-MOD 驗證組
[B-MOD](https://pero.fit.vutbr.cz/brno_mobile_ocr_dataset) 是 23 種手機拍的學術論文頁。每個難度隨機抽 1,000 行，
這 3,000 行**從沒拿來訓練或挑模型**。

| 難度 | 只用合成資料的 CRNN | **合成＋B-MOD 微調的 CRNN** | Tesseract 5.4 |
|---|---|---|---|
| easy | 26.1%／55.2% | **1.9%／7.7%** | 22.8%／37.4% |
| medium | 61.3%／95.4% | **11.2%／36.6%** | 54.7%／78.0% |
| hard | 87.6%／101.7% | **39.8%／81.5%** | 82.1%／99.5% |

### 合成驗證集（1,000 行）
| 模型 | CER | WER |
|---|---|---|
| 只用合成資料的 CRNN | 0.69% | 3.06% |
| 合成＋B-MOD 微調的 CRNN | 0.71% | 3.15% |
| Tesseract 5.4 | 9.66% | 18.96% |

微調後合成資料的成績幾乎不變：學會真實照片，沒有忘掉原本會的。

### 加上單字表修正（v2.1）
貪婪解碼沒有「單字」的概念，常出現 `Welook`、`efluent` 這種錯。後端現在會對不在字典裡的字列出候選
（拆成兩個字、或只差一個字母的字），用 CTC 前向演算法重新計算「這行圖片念成這段文字」的機率，
候選加上「是真的單字」的加分後比原文高才換掉；不用重新訓練模型。做法見 `ml/src/elens_ml/lexicon.py`。

| 難度 | 貪婪解碼 | **＋單字表修正** |
|---|---|---|
| easy | 1.47%／6.71% | **1.14%／4.36%** |
| medium | 10.92%／35.54% | **9.65%／27.13%** |
| hard | 39.73%／81.12% | **39.16%／76.47%** |

- CER／WER；同一個模型（crnn-bmod）、同一次執行。加分值在 medium 前 400 行調整（0～8 之間取 6），
  這 400 行也包含在上表的 medium 裡，medium 的進步可能略為樂觀。
- 這次用的評估集抽樣和上一節的表不同（逐行報告的檔名對不起來），所以貪婪解碼的數字和上表略有差異。
- 單字錯誤率下降最多（medium 少了約 8 個百分點）；hard 組多半是整行模糊，字典幫不上忙。
- 代價：每行多約 10～50 ms，單字表常駐約 200 MB 記憶體。每行最多重新計算 200 個候選（在 B-MOD 上幾乎不影響成績），最差情況每行約 0.2 秒。
- 行尾連字號斷字（`exam-`）不修；下一行開頭的半個字（`ple`）可能被誤修，這是已知限制。
- 細長筆畫認錯（v2.3）：`!` 常被認成 `l`（`Cheesel`），單獨的 `I` 常被認成 `[`、`l`。字尾去掉 `l` 後是單字時、
  或單獨的 `[`、`l`，也把「換成 `!`」「換成 `I`」當候選，一樣經過 CTC 重新評分；B-MOD 三個難度的成績和上表相同。
  Tesseract 單獨的 `|` 在網站上換成 `I`（只在網站，不影響上面 Tesseract 的評估數字）。
  代價：內文裡單獨的 `l`（例如變數名）、表格框線的 `|` 可能被換成 `I`。

### 加上文字偵測（v2.2）
規則式切行（連通區塊＋水平膨脹）遇到童書這類版面會失敗：卡通頭像、淡色色塊、緊貼在字下面的橫線、背面透過來的字，
都會被當成筆畫，把上下行黏成一大塊。現在先用 PaddleOCR 的 PP-OCRv3 英文偵測模型（DBNet 架構，2.4 MB ONNX，
用 OpenCV DNN 執行）找出文字範圍，範圍外的筆畫一律忽略，再交給原本的切行規則合併成行、分欄、切圖。

| 照片 | 規則式切行 | **＋文字偵測** |
|---|---|---|
| 童書頁（頭像、色塊、橫線、背面透字，正確 6 行） | 2 行，兩個引擎都認不出 | **6 行**，CRNN 與 Tesseract 都認對（CRNN 把 `!` 認成 `l`） |
| 多益書頁（主欄 19 行內文，底部有半個表格） | 19 行內文全對 | 19 行內文完全相同，只有底部表格的框不同 |

- B-MOD 是已經切好的單行圖片，不經過切行，所以上面的 CER／WER 不受影響。
- 偵測每頁約 0.1～0.5 秒（本機 CPU，長邊縮到 1280 像素再偵測）。
- 設 `ELENS_DETECT=0` 可以關掉偵測、改回規則式切行，方便比較；找不到模型檔時也會自動改回。
- 黑底白字（v2.3）：每塊偵測到的文字區塊各自判斷深淺，大部分是深色就先反白再切行、切圖，
  例如童書清單上的 `CHECKLIST` 標題。有偵測時主欄上下多收到 6 個字高，離內文較遠的標題也會被收進來。

### 加入手寫風字型（v2.4）
實拍《威利在哪裡？》最後一頁（手寫風大寫字）時，切行完全正確，但 CRNN 的 CER 有 23.6%：合成資料只有印刷體字型，
全大寫的行也只佔 3%。合成資料加入 6 套 Windows 手寫風字型（Kristen ITC、Comic Sans、Ink Free、Segoe Print、
MV Boli、Bradley Hand），這些行七成是全大寫，從 B-MOD 微調好的模型接著訓練，並混入印刷體與 B-MOD 真實照片，避免忘掉原本會的。

| 模型（CER；B-MOD 為評估組各 1,000 行） | easy | medium | hard | 威利書 12 行 |
|---|---|---|---|---|
| crnn-bmod（v2.0～v2.3） | 1.52% | 9.90% | 39.24% | 23.64% |
| crnn-hand：手寫風 2 萬＋印刷 2 萬＋B-MOD 2 萬行，3 epoch | 變差 | 變差 | 略好 | 16.73% |
| **crnn-hand2**：再加手寫風 2 萬、B-MOD 1 萬行，學習率 2e-4，3 epoch | **1.36%** | **8.37%** | **34.85%** | **14.91%** |

- 第一輪威利書進步了，但 B-MOD easy、medium 變差（CER 多 0.3～0.5 個百分點，用的是另一套評估腳本，只拿來比較兩個模型），
  依事先訂的標準不採用。第二輪多放真實照片、降低學習率接著訓練，B-MOD 三個難度和威利書都進步，v2.4 起改用 crnn-hand2。
- B-MOD 也進步，推測主要來自多放的真實照片和較長的訓練，不全是手寫風字型的功勞（沒有做對照實驗）。
- 字中間多空格（`AR E`）、K／H 認成 M 仍常見；手寫風資料只有 4 萬行、只用 CPU 訓練（一輪約 7～8 小時），之後不再加碼。

### 自動挑引擎（v2.4）
實拍的童書（《威利在哪裡？》最後一頁，手寫風大寫字）上，CRNN 的 CER 是 23.6%、Tesseract 只有 0.7%；
但在模糊的手機照片（B-MOD）上剛好相反，Tesseract 差了好幾倍。所以預設的「自動」引擎逐行挑選：

1. 每行先用 CRNN，順便算信心分數（非 blank 時間點上最高類別機率的平均）。
2. 信心低於 0.98、而且結果中字典單字不到 85% 的行，才請 Tesseract 再認一次。
3. Tesseract 的結果九成以上是字典單字、長度和 CRNN 差不到 15%，才採用。

| 資料（CER／WER；模型 crnn-hand2） | 我的模型 | Tesseract | **自動** | 改用 Tesseract |
|---|---|---|---|---|
| B-MOD 評估組 easy（1,000 行） | 1.36%／4.86% | 22.75%／37.43% | **1.24%／4.42%** | 6 行 |
| B-MOD 評估組 medium（1,000 行） | 8.37%／24.62% | 54.67%／78.02% | **8.36%／24.50%** | 8 行 |
| B-MOD 評估組 hard（1,000 行） | **34.85%／71.92%** | 82.07%／99.51% | 34.86%／71.93% | 6 行 |
| 威利書最後一頁（12 行） | 14.91%／66.67% | 0.73%／5.56% | **6.55%／35.19%** | 5 行 |

- **只看信心分數不夠**：CRNN 沒把握的行有兩種——照片太糊（Tesseract 錯得更多）和沒看過的字型（Tesseract 反而對）。
  在 B-MOD 驗證組上，不管門檻設多少，只看信心分數都讓成績變差；加上「字典單字比例」和「長度相近」才分得開。
- 參數是用 crnn-bmod 在 B-MOD **驗證組**和威利書這 12 行上調的，上表的 B-MOD 是沒用來調參數的評估組；威利書的數字可能偏樂觀。
  （用 crnn-bmod 時：B-MOD 三組 1.52→1.46%、9.90→9.89%、39.24→39.22%，威利書 23.64→11.64%。）
- 字典比例會去掉撇號（`don't` 算成 `dont`），縮寫、人名都算「不在字典」，Tesseract 那行比較難被採用，是刻意偏保守。
- 代價：要多跑 Tesseract 的行，每行約多 0.2 秒；Tesseract 逾時或失敗時保留 CRNN 的結果。

### 從這些數字學到的
- **只靠合成資料不夠**：在合成資料上 CER 0.69%，遇到真實手機照片卻跳到 26%。
  錯誤集中在嚴重失焦、手震的照片，合成資料的模糊程度遠不及真實情況。
- **合成預訓練＋真實資料微調最有效**：加入 5 萬行真實照片後，easy 組 CER 從 26.1% 降到 1.9%，
  三個難度都大幅贏過 Tesseract。過程見 [ADR 0003](docs/adr/0003-real-photo-finetune.md)。
- **速度**：在同一台 CPU 上，CRNN 每行約 11 ms、Tesseract 約 180 ms。
  Tesseract 每行都要重新啟動一次程式，CRNN 是整批推論，所以這個差距包含呼叫方式的差異，不全是模型本身的速度。

### 量測方式與限制
- 評估指令：`uv run elens-ml evaluate --data <資料夾> --model models/crnn-hand2.keras`。
  CRNN 用貪婪解碼，沒有字典或語言模型；Tesseract 用 `--psm 7`（單行模式），圖片放大 2 倍並加白邊。
- B-MOD 官方排行榜用的是不公開答案的測試組，這裡用的是驗證組，**數字不能直接和排行榜比**。
- 合成驗證集和訓練資料來自同一套文字來源和字型，成績偏樂觀，只用來確認模型沒有退步。
- 自己拍的多益書照片只有 16 行，而且合成句型參考過這張照片，只當開發用，不列入正式成績；正式的多益照片評估在 v3 補上。
- 超過 512 像素寬的行會被壓窄再辨識，很長的行錯誤會比較多。

資料集引用：Kišš, M., Hradiš, M. and Kodym, O. *Brno Mobile OCR Dataset.* ICDAR 2019, p. 1352–1357（僅用於非商業研究與展示）。

## 專案結構
| 路徑 | 內容 |
|---|---|
| `ml/` | 合成訓練資料、CRNN 訓練與評估 |
| `backend/` | FastAPI：整頁切行、辨識、接段落（`/api/recognize`），查字（`/api/lookup/{word}`） |
| `frontend/` | Vue 3 + TypeScript + Naive UI：拍照、朗讀、查詢卡 |
| `docs/adr/` | 技術決策紀錄 |
| `data/` | 產生的資料（不進版控，可隨時重新產生） |

## 開發
需要 Python 3.14 與 [uv](https://docs.astral.sh/uv/) 0.10.2。

```bash
uv sync
uv run pytest
```

### 本機開發模式（不用 Docker）
另外需要 Node.js 22 與 Tesseract 5（要用 Tesseract 引擎時）。
```bash
uv run elens-backend            # 後端 http://127.0.0.1:8000，模型預設讀 models/crnn-hand2.keras
cd frontend && npm install && npm run dev   # 前端 http://localhost:5173，/api 自動轉給後端
```
環境變數：`ELENS_MODEL_PATH`（模型路徑）、`ELENS_TRANSLATE_MODEL`（翻譯模型資料夾，預設 `models/opus-mt-en-zh-ct2`）、`ELENS_DETECT_MODEL`（文字偵測模型，預設 `models/ppocrv3-det/text_detection_en_ppocrv3_2023may.onnx`）、`ELENS_DETECT=0`（關掉文字偵測）、`ELENS_HOST`／`ELENS_PORT`（後端位址）、`TESSERACT_CMD`（Tesseract 執行檔）；部署用的 `ELENS_CORS_ORIGINS`、`ELENS_RATE_LIMIT`、`ELENS_TRUSTED_PROXY_HOPS` 見「部署」。

前端檢查：`npm run test`、`npm run lint`、`npm run type-check`、`npm run build`。

### 重建字典
repo 已附建好的 `backend/src/elens_backend/resources/dictionary.sqlite`。要重建時，下載 [ECDICT](https://github.com/skywind3000/ECDICT) 的 `ecdict.csv`：
```bash
uv run elens-build-dict --ecdict <ecdict.csv 路徑> --toeic <toeic-app 資料夾>
```
`--toeic` 可省略（只讀取，不會改 toeic-app）；省略時 KK 全部由 IPA 換算。

### 產生合成文字圖片
```bash
uv run elens-ml synth --out data/synth/sample --count 200 --preview
```
輸出：每張圖一個 PNG（高 32 像素）、`labels.tsv`（檔名、正確文字、字型），`--preview` 另外拼一張 `preview.png` 方便目視檢查。

### 訓練 CRNN
```bash
uv run elens-ml synth --out data/synth/train --count 10000 --seed 1
uv run elens-ml synth --out data/synth/val --count 1000 --seed 2
uv run elens-ml train --train data/synth/train --val data/synth/val --epochs 10
uv run tensorboard --logdir logs   # 看訓練曲線
```
每個 epoch 會印出驗證集的 CER／WER 與幾個辨識範例；最佳模型存在 `models/crnn.keras`，摘要在 `models/crnn.json`。
模型設計見 [ADR 0002](docs/adr/0002-crnn-ctc.md)。

### 用真實手機照片微調（B-MOD）
先從 [Zenodo](https://zenodo.org/records/15310982) 下載 `b-mod_lines.zip`（5.5 GB）並解出清單檔（`train.*`、`valid.*`），再抽樣：
```bash
uv run elens-ml bmod-lines --root D:/datasets/bmod --list valid.easy --count 1000 --seed 11 --out D:/datasets/bmod/sets/eval-easy
uv run elens-ml bmod-lines --root D:/datasets/bmod --list train.easy --count 36000 --max-chars 90 --seed 21 --out D:/datasets/bmod/sets/train-easy
```
完整步驟與理由見 [ADR 0003](docs/adr/0003-real-photo-finetune.md)。
資料集：Kišš, Hradiš, Kodym. *Brno Mobile OCR Dataset.* ICDAR 2019（僅用於非商業研究與展示）。

## 部署（Hugging Face Spaces＋Render，免費方案）
手機用要 HTTPS（相機與加到主畫面都需要），所以後端放 Hugging Face Spaces，前端放 Render 靜態網站。
目前的後端：<https://olive0225-english-lens.hf.space>（健康檢查 `/api/health`）。

**後端（Hugging Face Space，Gradio SDK）**
Docker SDK 的 Space 要付費，所以用免費的 Gradio SDK：`deploy/hf-space-gradio/app.py` 直接用 uvicorn 跑原本的 FastAPI 後端，`/api/...` 不變。
1. 在 Hugging Face 建一個 Space：SDK 選 Gradio、Blank、公開；硬體能選 CPU Basic 就選，不行就用 ZeroGPU。
2. 建一個 Write 權限的 token（推送時當密碼用），把 Space clone 下來，用腳本把程式和模型組進去（模型約 110 MB，用 Git LFS 上傳）：
   ```bash
   git clone https://huggingface.co/spaces/<帳號>/english-lens D:/english-lens/hf-space-gradio
   uv run python deploy/build_hf_space.py --out D:/english-lens/hf-space-gradio --translate-model <翻譯模型資料夾> --detect-model <偵測模型資料夾>
   cd D:/english-lens/hf-space-gradio && git lfs install --local && git add -A && git commit -m "deploy" && git push
   ```
   腳本會沿用 Space 原本 README 的 Gradio 版本（`sdk_version`）。token 只在 git 跳出登入視窗時貼上，不要寫進 clone 的網址（會留在 `.git/config`）。
3. 建置完成後打開 `https://<帳號>-english-lens.hf.space/api/health` 應回 `{"status":"ok"}`。

注意事項：
- HF 的 Gradio 環境實際用 Python 3.12（設定寫 3.14 也沒用），裝不到本機 `uv.lock` 的 keras-nightly，所以 `deploy/hf-space-gradio/requirements.txt` 另外鎖一組在 Space 上實測可用的版本（`tensorflow-cpu` 2.22.0）。後端與 ml 的程式要維持能在 Python 3.12 執行；`app.py` 啟動時會把實際版本印進 Container log。
- HF 預設開 Gradio 的伺服器端渲染（SSR），會多起一個 Node 伺服器佔用 7860；`app.py` 把它關掉，API 才能用 7860。
- ZeroGPU 要求至少有一個 `@spaces.GPU` 函式，而且要掛上 Gradio 才偵測得到（實測只 import 會被關掉）。`app.py` 放了一個不會被呼叫的函式，把 Gradio 掛在 `/gradio`，但 `/gradio` 底下一律回 404，Gradio 自帶的上傳端點對外打不到；辨識只用 CPU。
- 後端限流（`ELENS_RATE_LIMIT=1`，和 nginx 一樣：辨識每分鐘 10 次、拉正與翻譯 20 次）。`ELENS_TRUSTED_PROXY_HOPS=1` 表示從 `X-Forwarded-For` 右邊數來第 1 個是使用者 IP。
- 跨網域：實測沒設 `ELENS_CORS_ORIGINS` 時，預檢也會回 `Access-Control-Allow-Origin`（是 HF 代理還是 Gradio 加的沒查證）；也就是任何網站都能從瀏覽器呼叫這個 API，只靠限流擋濫用（沒有登入與個資）。之後若設 `ELENS_CORS_ORIGINS`，要確認回應沒有出現兩個 ACAO 標頭。
- `deploy/hf-space/` 是 Docker SDK 版（付費方案用）：`build_hf_space.py --kind docker`。

**前端（Render）**
1. Render → New → Blueprint，選這個 GitHub repo，會讀根目錄的 `render.yaml`。
2. 填 `VITE_API_BASE_URL`＝`https://olive0225-english-lens.hf.space/api`。之後 push 到 main 會自動重新部署。
3. 安全標頭的 `connect-src` 只允許這個 Space；後端換網址時要一起改 `render.yaml`。

**免費方案的限制**
- Hugging Face 免費 Space 閒置約 48 小時會睡著，下次打開要等它醒來（約一兩分鐘），期間前端會顯示「連不上伺服器」。
- 實測（2026-12-07，加入文字偵測後）：一頁辨識約 2～3 秒（CRNN 約 1.7 秒、Tesseract 約 2.3 秒，含網路往返）、拉正書頁約 2.4 秒、翻譯一段約 1 秒；後端同時最多處理 2 頁。Space 剛喚醒或同時有人用時會比較慢。

## 已知限制
- **只支援印刷體英文**：不做手寫、彎曲書頁、中文。照片要盡量拍正、拍清楚；嚴重失焦或手震時錯誤會明顯變多（見上方 hard 組成績）。
- **文字偵測不是自己訓練的**：偵測用現成的 PP-OCRv3 模型，只負責找出文字範圍；深度學習的主角仍是自己訓練的 CRNN。很淡、很小或藝術字體的字可能沒被偵測到而漏掉，這時可以設 `ELENS_DETECT=0` 改回規則式切行。
- **大標題可能被切成兩行或併錯**：切行是用連通區塊與行高的經驗規則，字級差很多的標題和內文、或字距很寬的大寫標題比較容易出錯，可以在「修正文字」手動改。
- **手寫風、卡通字體還是認不準**：CRNN 只用電腦字型合成資料訓練，「自動」引擎能救回一部分（見上方威利書），但 Tesseract 也認不出的行就沒辦法。
- **偶爾會黏字或拆字**：單字表可以修正部分黏字和錯一個字母的字，但字典沒收的字（人名、術語）和錯兩個字母以上的字仍修不到。
- **拉正只處理平面透視**：書頁要比背景亮、四個角大致拍得到，傾斜超過 45° 會被轉成側躺（看不出文字方向）；彎曲的書頁、和背景同色的紙、只拍到半頁時會找不到書頁而改用原圖。
- **分段靠行距判斷**：行與行之間空超過 1.2 個行高、或明顯比整頁最小行距大，就當成新段落，所以課本對話會一句一段、長句換行仍接在一起；雙倍行距的內文會被拆成每行一段。清單項目沒有空開時，用「前一行沒寫滿、下一行大寫開頭」再拆一次，前一項比後一項長時拆不開。
- **分欄靠左右範圍判斷**：「辨識所有欄」把左右範圍重疊的行當同一欄；橫跨兩欄的大標題會把兩欄連在一起，這時改成由上到下的順序，可以用框選指定順序。
- **翻譯是機器翻譯**：opus-mt-en-zh 是小型模型，雙關語、笑話、口語常翻得很生硬，只適合輔助理解。
- **KK 音標有一部分是近似值**：toeic-app 沒收錄的字由 IPA 自動換算，畫面會標「近似」。
- **語音依瀏覽器與作業系統而定**：沒有英式語音的裝置會改用其他英文語音並提示。
- **沒有登入、不存資料**：照片只在辨識時送到後端，不保存；開放區網時請只在信任的網路使用。

## 資料來源與授權
- 字典：[ECDICT](https://github.com/skywind3000/ECDICT)（MIT，授權全文見 `backend/src/elens_backend/resources/ECDICT-LICENSE.txt`），中文釋義以 OpenCC 轉為繁體。
- 翻譯模型：[Helsinki-NLP/opus-mt-en-zh](https://huggingface.co/Helsinki-NLP/opus-mt-en-zh)（Apache-2.0，Tiedemann & Thottingal, *OPUS-MT — Building open translation services for the World*, EAMT 2020），以 CTranslate2 執行，譯文以 OpenCC（s2twp）轉為台灣繁體。
- 文字偵測模型：PaddleOCR [PP-OCRv3](https://github.com/PaddlePaddle/PaddleOCR) 英文偵測模型，[OpenCV Model Zoo](https://github.com/opencv/opencv_zoo/tree/main/models/text_detection_ppocr) 轉成的 ONNX（Apache-2.0；Li et al., *PP-OCRv3: More Attempts for the Improvement of Ultra Lightweight OCR System*, arXiv:2206.03001）。
- B-MOD 資料集僅用於非商業研究與展示（引用見上）。
- 合成訓練圖片使用本機字型產生，字型與產生的圖片不放進 repo。
