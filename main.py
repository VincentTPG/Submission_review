"""投稿審查系統 (FastAPI + SQLite)"""
import os
import secrets
import sqlite3

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "app.db")
CATEGORIES = ["科技", "生活", "文學", "其他"]
DRAFT, REVIEW, APPROVED = "編輯中", "審查中", "已通過"

# 示範用帳號：只需選擇身分，不需密碼
USERS = {
    1: {"id": 1, "name": "作者小明", "role": "author"},
    2: {"id": 2, "name": "作者小華", "role": "author"},
    3: {"id": 3, "name": "編輯老王", "role": "editor"},
}

app = FastAPI(title="投稿審查系統")
app.add_middleware(SessionMiddleware, secret_key=os.getenv("SECRET_KEY", secrets.token_hex(32)))
templates = Jinja2Templates(directory=os.path.join(BASE, "templates"))


def init_db():
    con = sqlite3.connect(DB_PATH)
    with con:
        con.execute("""CREATE TABLE IF NOT EXISTS manuscripts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author_id INTEGER NOT NULL,
            category TEXT NOT NULL,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT '編輯中')""")
    con.close()


init_db()


def get_db():
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    try:
        yield con
    finally:
        con.close()


def current_user(request: Request):
    user = USERS.get(request.session.get("user_id"))
    if not user:
        raise HTTPException(303, headers={"Location": "/"})
    return user


def author(user=Depends(current_user)):
    if user["role"] != "author":
        raise HTTPException(403, "只有作者可以使用此功能")
    return user


def editor(user=Depends(current_user)):
    if user["role"] != "editor":
        raise HTTPException(403, "只有編輯可以使用此功能")
    return user


def go(url):
    return RedirectResponse(url, status_code=303)


def render(request, name, **ctx):
    return templates.TemplateResponse(request, name, {"user": USERS.get(request.session.get("user_id")), **ctx})


def own_draft(db, mid, user):
    row = db.execute("SELECT * FROM manuscripts WHERE id=? AND author_id=?", (mid, user["id"])).fetchone()
    if not row:
        raise HTTPException(404, "找不到稿件")
    if row["status"] != DRAFT:
        raise HTTPException(409, "只有編輯中的稿件可以修改")
    return row


def check_form(category, title, content):
    if category not in CATEGORIES or not title.strip() or not content.strip():
        raise HTTPException(422, "請完整填寫類別、標題與文章內容")


# ---------- 登入 ----------
@app.get("/")
def home(request: Request):
    return render(request, "login.html", users=USERS.values())


@app.post("/login")
def login(request: Request, user_id: int = Form(...)):
    if user_id not in USERS:
        raise HTTPException(404, "沒有這個使用者")
    request.session["user_id"] = user_id
    return go("/author" if USERS[user_id]["role"] == "author" else "/editor")


@app.post("/logout")
def logout(request: Request):
    request.session.clear()
    return go("/")


# ---------- 作者 ----------
@app.get("/author")
def author_list(request: Request, user=Depends(author), db=Depends(get_db)):
    rows = db.execute("SELECT * FROM manuscripts WHERE author_id=? ORDER BY id DESC", (user["id"],)).fetchall()
    return render(request, "author_list.html", rows=rows)


@app.get("/author/new")
def new_form(request: Request, user=Depends(author)):
    return render(request, "form.html", m=None, categories=CATEGORIES)


@app.post("/author/new")
def create(category: str = Form(...), title: str = Form(...), content: str = Form(...),
           user=Depends(author), db=Depends(get_db)):
    check_form(category, title, content)
    with db:
        db.execute("INSERT INTO manuscripts (author_id, category, title, content) VALUES (?,?,?,?)",
                   (user["id"], category, title.strip(), content))
    return go("/author")


@app.get("/author/{mid}/edit")
def edit_form(mid: int, request: Request, user=Depends(author), db=Depends(get_db)):
    return render(request, "form.html", m=own_draft(db, mid, user), categories=CATEGORIES)


@app.post("/author/{mid}/edit")
def edit(mid: int, category: str = Form(...), title: str = Form(...), content: str = Form(...),
         user=Depends(author), db=Depends(get_db)):
    own_draft(db, mid, user)
    check_form(category, title, content)
    with db:
        db.execute("UPDATE manuscripts SET category=?, title=?, content=? WHERE id=? AND status=?",
                   (category, title.strip(), content, mid, DRAFT))
    return go("/author")


@app.post("/author/{mid}/delete")
def delete(mid: int, user=Depends(author), db=Depends(get_db)):
    own_draft(db, mid, user)
    with db:
        db.execute("DELETE FROM manuscripts WHERE id=? AND status=?", (mid, DRAFT))
    return go("/author")


@app.post("/author/{mid}/submit")
def submit(mid: int, user=Depends(author), db=Depends(get_db)):
    own_draft(db, mid, user)
    with db:
        db.execute("UPDATE manuscripts SET status=? WHERE id=? AND status=?", (REVIEW, mid, DRAFT))
    return go("/author")


# ---------- 編輯 ----------
@app.get("/editor")
def review_list(request: Request, user=Depends(editor), db=Depends(get_db)):
    rows = db.execute("SELECT * FROM manuscripts WHERE status=? ORDER BY id", (REVIEW,)).fetchall()
    return render(request, "editor_list.html", rows=rows, users=USERS)


@app.get("/editor/{mid}")
def review_detail(mid: int, request: Request, user=Depends(editor), db=Depends(get_db)):
    row = db.execute("SELECT * FROM manuscripts WHERE id=? AND status=?", (mid, REVIEW)).fetchone()
    if not row:
        raise HTTPException(404, "找不到待審查的稿件")
    return render(request, "review.html", m=row, users=USERS)


def decide(db, mid, new_status):
    with db:
        cur = db.execute("UPDATE manuscripts SET status=? WHERE id=? AND status=?", (new_status, mid, REVIEW))
    if cur.rowcount == 0:
        raise HTTPException(409, "此稿件目前不在審查中")
    return go("/editor")


@app.post("/editor/{mid}/approve")
def approve(mid: int, user=Depends(editor), db=Depends(get_db)):
    return decide(db, mid, APPROVED)


@app.post("/editor/{mid}/return")
def send_back(mid: int, user=Depends(editor), db=Depends(get_db)):
    return decide(db, mid, DRAFT)
