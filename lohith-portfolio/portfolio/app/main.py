"""Portfolio backend: serves the static site and handles the contact form."""
import hmac
import logging
import os
import smtplib
import sqlite3
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager, closing
from email.message import EmailMessage
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field

log = logging.getLogger("portfolio")
STATIC = Path(__file__).resolve().parent.parent / "static"
RATE_WINDOW, RATE_LIMIT = 3600, 5  # 5 messages per IP per hour

_hits: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


def cfg(key: str, default: str = "") -> str:
    return os.getenv(key, default)


def db_path() -> str:
    return cfg("DB_PATH", "data/messages.db")


def init_db() -> None:
    Path(db_path()).parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path())) as c, c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                message TEXT NOT NULL,
                ip TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )"""
        )


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Portfolio API", lifespan=lifespan, docs_url=None, redoc_url=None)

origins = [o.strip() for o in cfg("ALLOWED_ORIGINS").split(",") if o.strip()]
if origins:  # only needed when the frontend is hosted on a different domain
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Authorization"],
    )


class Contact(BaseModel):
    model_config = {"str_strip_whitespace": True}
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    message: str = Field(min_length=5, max_length=3000)
    website: str = ""  # honeypot: real visitors never fill this in


def client_ip(request: Request) -> str:
    if cfg("TRUST_PROXY") == "1":
        fwd = request.headers.get("x-forwarded-for")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def rate_limited(ip: str) -> bool:
    now = time.time()
    with _lock:
        q = _hits[ip]
        while q and now - q[0] > RATE_WINDOW:
            q.popleft()
        if len(q) >= RATE_LIMIT:
            return True
        q.append(now)
        return False


def notify(name: str, email: str, message: str) -> None:
    host, to = cfg("SMTP_HOST"), cfg("NOTIFY_TO")
    if not host or not to:
        return
    msg = EmailMessage()
    msg["Subject"] = f"Portfolio inquiry from {' '.join(name.split())}"
    msg["From"] = cfg("SMTP_FROM") or cfg("SMTP_USER") or to
    msg["To"] = to
    msg["Reply-To"] = email
    msg.set_content(f"{name} <{email}>\n\n{message}")
    port = int(cfg("SMTP_PORT", "587"))
    try:
        if port == 465:
            server = smtplib.SMTP_SSL(host, port, timeout=15)
        else:
            server = smtplib.SMTP(host, port, timeout=15)
            server.starttls()
        with server:
            if cfg("SMTP_USER"):
                server.login(cfg("SMTP_USER"), cfg("SMTP_PASS"))
            server.send_message(msg)
    except Exception:
        log.exception("Email notification failed; message is still stored")


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/contact", status_code=201)
def contact(body: Contact, request: Request, background: BackgroundTasks):
    if body.website:
        return {"ok": True}  # bots get a success response and nothing is stored
    ip = client_ip(request)
    if rate_limited(ip):
        raise HTTPException(429, "Too many messages. Please try again later.")
    with closing(sqlite3.connect(db_path())) as c, c:
        c.execute(
            "INSERT INTO messages (name, email, message, ip) VALUES (?, ?, ?, ?)",
            (body.name, body.email, body.message, ip),
        )
    background.add_task(notify, body.name, body.email, body.message)
    return {"ok": True}


@app.get("/api/messages")
def messages(authorization: str = Header(default="")):
    token = cfg("ADMIN_TOKEN")
    if not token:
        raise HTTPException(404, "Not found")
    if not hmac.compare_digest(authorization.encode(), f"Bearer {token}".encode()):
        raise HTTPException(401, "Unauthorized")
    with closing(sqlite3.connect(db_path())) as c:
        c.row_factory = sqlite3.Row
        rows = c.execute(
            "SELECT id, name, email, message, created_at FROM messages ORDER BY id DESC LIMIT 200"
        ).fetchall()
    return [dict(r) for r in rows]


app.mount("/", StaticFiles(directory=STATIC, html=True), name="site")
