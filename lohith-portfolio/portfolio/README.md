# Lohith Polamuri · Portfolio

Static portfolio (`static/index.html`) served by a small FastAPI backend (`app/main.py`).
The contact form posts to `/api/contact`, which validates the message, stores it in SQLite,
and optionally emails it to you.

## Run locally
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                  # then edit; load it with: set -a; . ./.env; set +a
uvicorn app.main:app --reload
```
Open http://localhost:8000. Run the tests with `pytest`.

## API
| Route | Purpose |
| --- | --- |
| `POST /api/contact` | `{name, email, message}`. Stored and emailed. 5 messages per IP per hour. |
| `GET /api/messages` | Latest 200 messages. Needs `Authorization: Bearer <ADMIN_TOKEN>`. |
| `GET /api/health` | Health check. |

Read your messages:
```bash
curl -H "Authorization: Bearer $ADMIN_TOKEN" https://your-domain/api/messages
```

## Configuration (environment variables)
See `.env.example`. Email notifications turn on when `SMTP_HOST` and `NOTIFY_TO` are set
(for Gmail use an app password in `SMTP_PASS`). Set `TRUST_PROXY=1` on hosts that sit behind a proxy.

## Deploy
- **Docker (Railway, Render, Fly.io, any VPS):** `docker build -t portfolio . && docker run -p 8000:8000 -v portfolio-data:/data --env-file .env portfolio`.
  Mount a persistent volume at `/data`, otherwise messages are lost when the container is replaced.
- **No Docker:** start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT` after `pip install -r requirements.txt`.

## Add a photo
In `static/index.html`, replace the `<label class="photo" ...>...</label>` line with
`<div class="photo"><img src="photo.jpg" alt="Portrait of Lohith Polamuri"></div>` and put `photo.jpg` in `static/`.
