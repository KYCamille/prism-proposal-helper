# PRISM 稜鏡｜提案識別小幫手

把一段訊息，變成一整套提案：① 洞察 → ② 提案 → ③ 識別 → ④ 簡報（PPTX）。

使用時需要自己的 [Gemini API 金鑰](https://aistudio.google.com/apikey)，費用計入自己的 Google 帳號。

| | 網頁版 `docs/` | Python 版 `python/` |
|---|---|---|
| 執行方式 | GitHub Pages，不需要伺服器 | 需要能跑 Python 的主機，或在自己電腦執行 |
| 金鑰 | 從瀏覽器直接傳給 Google | 經由主機轉送給 Google，不儲存 |
| 敏感資訊遮罩 | 在瀏覽器內完成 | 在主機上完成，再送往 Google |

## 部署
- **網頁版**：Settings → Pages → Deploy from a branch → `main`／`docs`。
- **Python 版**：在 Render 選 New → Blueprint，選這個 repo（設定在 `render.yaml`）。

## 在自己的電腦執行 Python 版
```bash
cd python
pip install -r requirements.txt
python app.py
```

## 注意
- 遮罩用規則比對，會有漏網之魚，送出前請自己再看一次。
- 言外之意是 AI 的推論，不是結論。
- 只上傳你有權使用的 Logo。
