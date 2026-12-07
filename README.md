# English Lens 拍照英文朗讀

拍一整頁印刷英文，用**自己訓練的文字辨識模型（CRNN）**轉成文字，整篇朗讀並標亮正在念的句子；點不懂的單字可以看 KK／IPA 音標、聽發音、查中文。

> 開發中：v1（自己訓練的 CRNN 與 Tesseract 比較）已完成；v2（整頁辨識、朗讀、查單字）進行中。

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

### 從這些數字學到的
- **只靠合成資料不夠**：在合成資料上 CER 0.69%，遇到真實手機照片卻跳到 26%。
  錯誤集中在嚴重失焦、手震的照片，合成資料的模糊程度遠不及真實情況。
- **合成預訓練＋真實資料微調最有效**：加入 5 萬行真實照片後，easy 組 CER 從 26.1% 降到 1.9%，
  三個難度都大幅贏過 Tesseract。過程見 [ADR 0003](docs/adr/0003-real-photo-finetune.md)。
- **速度**：在同一台 CPU 上，CRNN 每行約 11 ms、Tesseract 約 180 ms。
  Tesseract 每行都要重新啟動一次程式，CRNN 是整批推論，所以這個差距包含呼叫方式的差異，不全是模型本身的速度。

### 量測方式與限制
- 評估指令：`uv run elens-ml evaluate --data <資料夾> --model models/crnn-bmod.keras`。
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
| `docs/adr/` | 技術決策紀錄 |
| `data/` | 產生的資料（不進版控，可隨時重新產生） |

## 開發
需要 Python 3.14 與 [uv](https://docs.astral.sh/uv/) 0.10.2。

```bash
uv sync
uv run pytest
```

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
