# 投稿審查系統

使用 FastAPI + SQLite 製作。

## 執行方式
```bash
python -m venv .venv
.venv\Scripts\activate        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload
```
開啟 http://127.0.0.1:8000

## 功能
- 作者：查看稿件清單、新增/編輯、刪除、送出投稿
- 編輯：查看待審查清單與內容、通過、退回
- 狀態：編輯中 → 審查中 → 已通過（退回時回到編輯中）

登入為示範用途，只需選擇身分，不需密碼。
