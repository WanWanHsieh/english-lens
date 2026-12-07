# English Lens 拍照英文朗讀

拍一整頁印刷英文，用**自己訓練的文字辨識模型（CRNN）**轉成文字，整篇朗讀並標亮正在念的句子；點不懂的單字可以看 KK／IPA 音標、聽發音、查中文。

> 開發中（v1：合成資料與 CRNN 模型）。模型比較、截圖完成後補上。

## 為什麼自己訓練模型
現成 OCR 很成熟，但這個專案的目的是展示深度學習：CRNN 由 **CNN（看圖抽特徵）＋雙向 LSTM（由左到右讀成一串字）＋CTC 損失（不用標出每個字母位置）** 組成，
最後會和 Tesseract 比較字元錯誤率（CER）與單字錯誤率（WER），並分析真實照片上認錯的原因。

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
