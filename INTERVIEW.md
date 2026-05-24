# Online Clipboard — Interview Guide

> Personal project: a web-based, ephemeral clipboard to share text, images, and files between devices using a short numeric code — no login required.

---

## 1. Elevator pitch (30 seconds)

**"I built an online clipboard where you paste or upload anything, get a 4-digit code, and fetch it from any device on the internet. Clips auto-delete after 5 minutes. It supports single-use mode for secrets and multi-use mode for quick handoffs. Backend is FastAPI, frontend is vanilla JS, deployed on Render with optional Vercel support."**

---

## 2. Problem & motivation

| Problem | How this app solves it |
|--------|-------------------------|
| AirDrop / USB not available across OS or networks | Works in any browser over HTTPS |
| Email/Slack for a quick file is slow and leaves a trail | Ephemeral storage, auto-deleted |
| Long URLs or QR codes are awkward for small transfers | Easy-to-say **4-digit code** |
| Permanent file hosts (Drive, Dropbox) are overkill | 5-minute TTL by design |

**Why I built it:** Personal productivity — share snippets, screenshots, or files between my laptop and phone without installing anything.

---

## 3. High-level architecture

```mermaid
flowchart TB
    subgraph Client
        UI[Vanilla HTML/CSS/JS]
    end

    subgraph Server["FastAPI (Uvicorn)"]
        API[REST API /api/*]
        Static[StaticFiles → frontend/]
        Life[Lifespan: cleanup loop every 30s]
    end

    subgraph Storage
        FS[(Filesystem: data/clips/{code}/)]
        Meta[meta.json]
        Payload[payload.bin]
    end

    UI -->|POST multipart / GET| API
    UI -->|/, index.html| Static
    API --> Life
    API --> FS
    FS --> Meta
    FS --> Payload
```

**Request flow — create clip**

1. User drops file, pastes text/image, or picks **single** / **multi** mode.
2. `POST /api/clips` with `multipart/form-data` (`file` or `text`, plus `mode`).
3. `ClipStorage` generates a unique 4-digit code, writes `payload.bin` + `meta.json`.
4. API returns `code`, `expires_at`, URLs.
5. UI shows code, share link, and a **countdown timer**.

**Request flow — fetch clip**

1. User enters 4-digit code on Fetch tab (or opens `?code=1234`).
2. `GET /api/clips/{code}/meta` — metadata only (does **not** consume single-use).
3. `GET /api/clips/{code}` — returns body; **single-use clips are deleted here**.
4. UI previews text/images and offers download via blob URL.

---

## 4. Tech stack — what, how, why

### Backend

| Technology | What we use it for | Why this choice |
|------------|-------------------|-----------------|
| **Python 3.12** | Runtime | Familiar, fast to ship, strong stdlib |
| **FastAPI** | HTTP API + validation | Async-ready, automatic OpenAPI docs, `File`/`Form` for uploads |
| **Uvicorn** | ASGI server | Standard production server for FastAPI |
| **python-multipart** | Parse `multipart/form-data` | Required for file uploads in FastAPI |
| **dataclasses** | `ClipMeta` model | Simple typed metadata without ORM overhead |
| **threading.Lock** | Serialize code allocation + writes | Prevents duplicate codes under concurrent uploads |
| **secrets.randbelow** | 4-digit code generation | Cryptographically secure random (not `random.randint`) |
| **asyncio lifespan** | Background TTL cleanup every 30s | Proactive deletion; not only on access |
| **Starlette StaticFiles** | Serve `frontend/` from same origin | One deployment URL; no CORS issues locally |

### Frontend

| Technology | What we use it for | Why this choice |
|------------|-------------------|-----------------|
| **Vanilla HTML/CSS/JS** | UI (Share + Fetch tabs) | No build step; small bundle; easy to host anywhere |
| **Fetch API** | `POST` / `GET` to backend | Native, no framework needed |
| **FormData** | File + text uploads | Matches backend multipart expectations |
| **Clipboard / drag-drop / paste** | UX for quick input | Feels like a real clipboard |
| **Blob URLs** | Preview images & download | Avoids second API hit after single-use delete |
| **config.js** | `window.__CLIPBOARD_API__` | Same-origin by default; points to Render API on Vercel split deploy |

### Infrastructure & deployment

| Technology | What we use it for | Why this choice |
|------------|-------------------|-----------------|
| **Docker** | Production image on Render | Reproducible builds, `$PORT` support |
| **docker-compose** | Local prod-like run | One command to test container |
| **Render** | Primary hosting (recommended) | Always-on process + writable disk fits file storage |
| **Vercel** | Optional serverless deploy | `Mangum` adapts ASGI → Lambda; static UI in `public/` |
| **ngrok** (dev) | Public tunnel to localhost | Test from phone while developing |

### Dependencies (`requirements.txt`)

```
fastapi          → API framework
uvicorn[standard] → HTTP server (+ uvloop, httptools)
python-multipart → file upload parsing
mangum           → Vercel only: ASGI → serverless handler
```

---

## 5. Project structure

```
features/online_clipboard/
├── backend/
│   ├── main.py          # FastAPI app, routes, CORS, lifespan, static mount
│   └── storage.py       # ClipStorage: codes, TTL, single-use, cleanup
├── frontend/
│   ├── index.html       # Share / Fetch UI
│   ├── styles.css       # Dark theme, countdown, mode picker
│   ├── app.js           # Upload, fetch, timers, polling
│   └── config.js        # API base URL (build-time on Vercel)
├── api/
│   └── index.py         # Vercel entry: Mangum handler
├── scripts/
│   └── vercel-build.sh  # Copy frontend → public/, inject config
├── Dockerfile
├── docker-compose.yml
├── render.yaml          # Render Blueprint
├── vercel.json
├── Procfile             # Alternative: native Python on Render
├── start.sh             # Local dev with venv + reload
└── README.md
```

---

## 6. Core features (explain in interviews)

### 6.1 Four-digit numeric codes

- **What:** Codes are `0000`–`9999` (always 4 digits, zero-padded).
- **How:** `secrets.randbelow(10000)` formatted as `f"{n:04d}"`.
- **Why:** Easy to read aloud, type on mobile, remember briefly.
- **Trade-off:** Only 10,000 slots; fine for personal use with 5-minute TTL; would need longer codes or Redis at scale.

### 6.2 Collision handling (“code in use”)

- **What:** Before creating a clip, check if that code already has an **active** (non-expired) clip.
- **How:** `_is_code_in_use()` → `_load_meta()`; expired/orphan dirs are deleted and code is reused.
- **Why:** Avoid two users overwriting the same folder; retry up to 100 times + `mkdir(exist_ok=False)` under a lock.
- **Interview line:** *"I treated code allocation like a critical section — lock + existence check + atomic mkdir."*

### 6.3 TTL — 5 minutes

- **What:** Every clip has `expires_at = created_at + 300`.
- **How:**
  - **Lazy:** On read, if expired → delete and return 404.
  - **Eager:** Background task in FastAPI `lifespan` runs `cleanup_expired()` every 30 seconds.
- **Why:** Privacy and disk hygiene; no cron job needed.

### 6.4 Single-use vs multi-use

| Mode | Behavior | Use case |
|------|----------|----------|
| **Multi-use** (default) | Stays until TTL; many fetches allowed | Notes, links, files between your devices |
| **Single-use** | Deleted on first successful `GET /api/clips/{code}` | Passwords, one-time secrets |

- **Important design choice:** `GET .../meta` does **not** consume single-use clips (so UI can show timer/size before download). Only the content `GET` deletes.

### 6.5 File type support

- **What:** Any file type (images, PDF, zip, etc.) plus plain text.
- **How:** Raw bytes in `payload.bin`; `Content-Type` from upload or `text/plain`; `Content-Disposition` inline vs attachment.
- **Limit:** 50 MB per clip (`MAX_UPLOAD_BYTES`).

### 6.6 Countdown timers (UI)

- **Share tab:** After create, MM:SS countdown to `expires_at`; single-use also polls meta every 2s → shows "Fetched" when gone.
- **Fetch tab:** Timer after meta load; shows "Consumed" after single-use fetch.

### 6.7 QR code share & scan

- **What:** After create, a QR encodes the share URL (`?code=4821`). Fetch tab has **Scan QR code** (camera).
- **How:** `qrcodejs` (generate), `html5-qrcode` (scan). Parser accepts full URL or raw 4-digit code.
- **Why:** Fast handoff phone ↔ laptop without typing digits.

### 6.8 CORS

- **What:** `CORSMiddleware` with `allow_origins=["*"]`.
- **Why:** Allows split deploy (Vercel UI + Render API) and curl from anywhere.
- **Interview nuance:** Acceptable for a personal tool with no auth; production product would restrict origins.

---

## 7. API reference (quick)

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/health` | Health check (Render) |
| `POST` | `/api/clips` | Create clip (`file` or `text`, `mode=single\|multi`) |
| `GET` | `/api/clips/{code}/meta` | Metadata + `seconds_remaining` |
| `GET` | `/api/clips/{code}` | Body; consumes single-use |
| `GET` | `/api/clips/{code}?download=true` | Force download disposition |

**Example create (curl):**

```bash
curl -X POST https://your-app.onrender.com/api/clips \
  -F 'text=Hello from laptop' \
  -F 'mode=multi'
```

**Example response:**

```json
{
  "code": "4821",
  "expires_at": 1716567890.5,
  "ttl_seconds": 300,
  "single_use": false,
  "mode": "multi",
  "mime_type": "text/plain; charset=utf-8",
  "size": 18,
  "retrieve_url": "/api/clips/4821"
}
```

---

## 8. Storage design (deep dive)

Each clip is a directory:

```
data/clips/4821/
├── meta.json      # ClipMeta as JSON
└── payload.bin    # raw bytes
```

**`ClipMeta` fields:**

- `code`, `mime_type`, `filename`, `size`
- `created_at`, `expires_at` (Unix timestamps)
- `is_text`, `single_use`

**Why filesystem instead of Redis/S3?**

- Personal scale; zero extra services; simple to reason about.
- Render gives a persistent container disk; clips survive restarts until TTL.
- **Honest trade-off:** Not ideal for multi-instance serverless (Vercel) — `/tmp` is per Lambda; that's why Render is recommended.

**Environment variable:**

- `CLIP_DATA_DIR` — override storage path (`/tmp/...` on Vercel, `data/clips` locally).

---

## 9. Deployment — how & why

### Render (recommended)

1. Connect GitHub repo; set root directory `features/online_clipboard`.
2. `render.yaml` → Docker web service, health check `/api/health`.
3. `Dockerfile` runs `uvicorn` on `$PORT`.

**Why Render:** Single long-lived process + disk = reliable clips and no cold-start surprises.

### Vercel (optional)

- **Full stack:** `api/index.py` + `Mangum` + `vercel.json` rewrites `/api/*` to Python.
- **Split (best on Vercel):** API on Render, UI on Vercel with `CLIPBOARD_API_URL` set at build.

**Why Mangum:** Bridges ASGI (FastAPI) to AWS Lambda-style handlers Vercel uses.

### Local dev

```bash
./start.sh          # venv + uvicorn --reload on :8080
docker compose up   # container on :8080
ngrok http 8080     # test from phone
```

---

## 10. Security & privacy (talk about honestly)

| Topic | Current behavior | If asked "how would you harden it?" |
|-------|------------------|-------------------------------------|
| Authentication | None | API keys or magic links for private clips |
| HTTPS | Provided by host (Render/Vercel) | Enforce HSTS |
| Code guessing | 10k codes, 5-min window | Rate limiting, longer codes, CAPTCHA |
| Malware hosting | No scanning | ClamAV, file type blocklist, size limits (we have 50MB) |
| Data at rest | Plain files on disk | Encrypt at rest, or use S3 with SSE |
| CORS | `*` | Lock to known frontend origins |
| Logging | Minimal | Avoid logging clip contents |

**Good interview answer:** *"It's designed as a personal convenience tool, not a secure vault. Single-use + short TTL reduces risk for quick secret sharing, but I wouldn't store highly sensitive data without encryption and auth."*

---

## 11. Design decisions & trade-offs (STAR-friendly)

### Decision 1: Monolith (API + static) vs separate SPA

- **Chose:** FastAPI serves API and static files.
- **Why:** One deploy, no CORS locally, fewer moving parts.
- **Trade-off:** Frontend not a separate React app — less impressive UI framework story, but faster delivery.

### Decision 2: Filesystem vs database

- **Chose:** Filesystem per clip.
- **Why:** Binary payloads are natural as files; metadata JSON is enough; no DB to manage.
- **Trade-off:** Harder to shard; doesn't work well on stateless serverless without shared storage.

### Decision 3: Meta endpoint separate from content GET

- **Chose:** `/meta` vs `/clips/{code}`.
- **Why:** UI can show countdown and size before download; single-use isn't burned by a preview request.
- **Trade-off:** Two round trips on fetch (acceptable for small payloads).

### Decision 4: 4-digit codes

- **Chose:** 4 numeric digits.
- **Why:** UX for personal use.
- **Trade-off:** Birthday-problem collisions if thousands of concurrent active clips.

---

## 12. Possible interview questions & answers

**Q: Walk me through what happens when a user uploads a file.**

> The browser sends `multipart/form-data` to `POST /api/clips`. FastAPI reads the file into memory (max 50MB), detects MIME type, and calls `ClipStorage.save()`. Under a lock, we generate a random 4-digit code not currently in use, create a directory, write `payload.bin` and `meta.json` with expiry 5 minutes from now, and return the code and URLs to the client.

**Q: How do you prevent duplicate codes?**

> `_is_code_in_use()` checks for a non-expired `meta.json`. If expired or orphaned, we delete the folder. Generation retries up to 100 times. `save()` also uses `mkdir(exist_ok=False)` inside the lock to catch races.

**Q: How does single-use work without breaking the UI?**

> Metadata comes from `GET /meta`, which doesn't delete. The actual content fetch `GET /api/clips/{code}` deletes the folder when `single_use` is true. The frontend uses a blob URL for preview/download so it doesn't need a second API call.

**Q: How would you scale this?**

> Redis for metadata + TTL (`SETEX`), S3 for blobs, longer codes or UUIDs, rate limiting per IP, horizontal scaling behind a load balancer with shared object storage — filesystem wouldn't scale across nodes.

**Q: Why FastAPI over Flask/Django?**

> Native async, great upload handling, automatic OpenAPI, lightweight for a small API surface.

**Q: What would you add next?**

> Rate limiting, optional password per clip, QR code for the link, WebSocket progress for large uploads, encryption at rest, metrics (Prometheus), and integration tests with `httpx.AsyncClient`.

---

## 13. Metrics you can mention (if you add them later)

- Clip create/fetch latency (p50/p95)
- Active clips gauge
- Cleanup count per cycle
- 404 rate (wrong/expired codes)
- Upload size distribution

---

## 14. One-page cheat sheet

```
WHAT:  Ephemeral cross-device clipboard (4-digit code, 5 min TTL)
STACK: FastAPI + Uvicorn + vanilla JS + filesystem storage
MODES: multi-use (many fetches) | single-use (delete on first GET body)
API:   POST /api/clips | GET /api/clips/{code} | GET .../meta
DEPLOY: Render (Docker) > Vercel (Mangum, split UI/API)
KEY CODE: storage.py (TTL, codes, lock) | main.py (routes, lifespan)
```

---

## 15. Live demo script (for interviews)

1. Open app → **Share** tab → paste text → **Multi-use** → Create clip → show **4821** and countdown.
2. Open incognito / phone → **Fetch** → enter code → content appears, timer ticks.
3. Create new clip → **Single-use** → fetch once → second fetch returns 404.
4. Optional: `curl /api/health` and `curl -X POST ... -F text=hi`.

---

*Last updated: matches codebase in `features/online_clipboard` — 4-digit codes, single/multi use, Render + Vercel deploy.*
