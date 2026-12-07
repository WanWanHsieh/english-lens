---
title: English Lens API
emoji: 🔍
colorFrom: green
colorTo: gray
sdk: gradio
sdk_version: {{SDK_VERSION}}
python_version: "3.12"
app_file: app.py
pinned: false
short_description: CRNN 印刷英文辨識、拉正書頁、查單字、離線翻譯的後端 API
---

# English Lens API

[english-lens](https://github.com/WanWanHsieh/english-lens) 的後端（FastAPI，掛在 Gradio 底下）。前端另外部署在 Render。

- `POST /api/recognize`、`POST /api/flatten`、`POST /api/translate`、`GET /api/lookup/{word}`、`GET /api/health`
- 這個資料夾由 `deploy/build_hf_space.py` 產生，不要直接改；改原始碼後重新產生再上傳。

## 模型與資料授權
- CRNN：自己訓練（見 GitHub repo）；B-MOD 資料集僅用於非商業研究與展示。
- 翻譯：[Helsinki-NLP/opus-mt-en-zh](https://huggingface.co/Helsinki-NLP/opus-mt-en-zh)（Apache-2.0），轉成 CTranslate2 int8。
- 字典：[ECDICT](https://github.com/skywind3000/ECDICT)（MIT）。
