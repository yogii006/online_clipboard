# Online Clipboard

Paste text, images, or any file and get a **4-digit code** (e.g. `4821`). Open the same clip from another device using that code or the share link.

**Multi-use** (default): clip stays available for **5 minutes**; anyone with the code can fetch it many times.

**Single-use**: clip is **deleted immediately after the first successful fetch** (still subject to the 5-minute max TTL if never fetched).

## Quick start (local)

```bash
cd features/online_clipboard
chmod +x start.sh
./start.sh
```

Open [http://localhost:8080](http://localhost:8080).

## Docker

```bash
docker compose up --build
```

## API

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/clips` | Upload file (`file`) or text (`text`); set `mode` to `multi` (default) or `single` |
| `GET` | `/api/clips/{code}` | Download / view clip |
| `GET` | `/api/clips/{code}?download=true` | Force download |
| `GET` | `/api/clips/{code}/meta` | JSON metadata (size, mime, seconds remaining) |

### Example: upload from terminal

```bash
# Text (multi-use)
curl -X POST http://localhost:8080/api/clips -F 'text=Hello from another machine' -F 'mode=multi'

# Single-use
curl -X POST http://localhost:8080/api/clips -F 'text=Secret once' -F 'mode=single'

# File
curl -X POST http://localhost:8080/api/clips -F 'file=@photo.png'

# Fetch (replace CODE)
curl http://localhost:8080/api/clips/4821
```

Response from create:

```json
{
  "code": "4821",
  "ttl_seconds": 300,
  "retrieve_url": "/api/clips/A1B2C3D4",
  "mime_type": "image/png",
  "size": 12345
}
```

## Share links & QR

- Web UI: `http://your-host:8080/?code=4821` (opens Fetch tab)
- After creating a clip, a **QR code** is shown — scan it from the Fetch tab (**Scan QR code**) or any phone camera
- Direct API: `http://your-host:8080/api/clips/4821`

## Limits

- **TTL:** 5 minutes (background cleanup every 30s)
- **Max size:** 50 MB per clip
- **Storage:** filesystem under `data/clips/` (ephemeral; safe to delete on restart)

## Deploy

### Render (recommended — full app, one URL)

Best fit: always-on server, local file storage for clips, no cold starts.

1. Push this repo to GitHub.
2. [Render Dashboard](https://dashboard.render.com/) → **New** → **Blueprint** (or **Web Service**).
3. Connect the repo and set **Root Directory** to `features/online_clipboard`.
4. Render picks up `render.yaml` (Docker) or use manual settings:
   - **Runtime:** Docker (uses `Dockerfile`), or **Python** with:
     - Build: `pip install -r requirements.txt`
     - Start: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
   - **Health check path:** `/api/health`
5. Deploy. Your app will be at `https://<name>.onrender.com`.

Free tier may spin down after inactivity; first request can take ~30s.

### Vercel (works, with caveats)

You can deploy on Vercel in two ways:

#### Option A — Full stack on Vercel (single project)

1. Install [Vercel CLI](https://vercel.com/docs/cli): `npm i -g vercel`
2. From `features/online_clipboard`:

```bash
cd features/online_clipboard
vercel
```

3. `vercel.json` routes `/api/*` to Python (FastAPI + Mangum) and serves the UI from `frontend/`.

**Limitations:** serverless functions use `/tmp` storage that is **not shared** between instances. Under light traffic it works; heavy traffic can rarely fail to fetch a clip uploaded on another instance. **Render is more reliable** for this app.

#### Option B — UI on Vercel, API on Render (most reliable on Vercel)

1. Deploy the API to Render (above) → e.g. `https://online-clipboard.onrender.com`
2. Deploy frontend to Vercel with env var:

   `CLIPBOARD_API_URL` = `https://online-clipboard.onrender.com` (no trailing slash)

3. The build script writes `frontend/config.js` so the UI calls the Render API (CORS is already enabled).

### Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `PORT` | `8080` | HTTP port (set by Render/Railway) |
| `CLIP_DATA_DIR` | `data/clips` | Where clip files are stored |
| `CLIPBOARD_API_URL` | _(empty)_ | Vercel only: external API base URL for split deploy |

### Other hosts

Docker: `docker compose up --build`. Any PaaS that runs the Dockerfile or `Procfile` works.
