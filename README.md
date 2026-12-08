# Video to PDF Slide Extractor

[![Deploy to Fly.io](https://img.shields.io/badge/Deploy_to-Fly.io-7B3FE4?style=for-the-badge&logo=fly.io&logoColor=white)](https://fly.io/launch?repo=https://github.com/aadilmallick/video-to-slides)

Extract presentation slides from uploaded videos or YouTube URLs and download them as a clean, ordered PDF.

## Features

- **Video File Upload**: Upload local presentation videos (`MP4`, `AVI`, `MOV`, etc.).
- **YouTube URL Support**: Download YouTube videos directly via `yt-dlp` (`youtube.com` and `youtu.be` links).
- **Two Extraction Modes**:
  - **Auto-detect slides**: Samples frames and detects slide transitions automatically.
  - **Specific timestamps**: Extracts exact frames at a list of timestamps (e.g., `0:01, 2:02, 25:43, 1:02:06`).
- **PDF Conversion**: Converts extracted AVIF frames into a single multi-page PDF.
- **Automatic Cleanup**: Session directories are removed immediately after the PDF response is delivered (including on errors).

---

## Deploy to Fly.io

### One-Click Deploy

Click the button below to launch this containerized server on [Fly.io](https://fly.io):

[![Deploy to Fly.io](https://img.shields.io/badge/Deploy_to-Fly.io-7B3FE4?style=for-the-badge&logo=fly.io&logoColor=white)](https://fly.io/launch?repo=https://github.com/aadilmallick/video-to-slides)

### Deploy with Fly CLI

1. Install [`flyctl`](https://fly.io/docs/flyctl/install/) and sign in:
   ```sh
   fly auth login
   ```
2. Launch and deploy using the included [fly.toml](fly.toml) and [Dockerfile](Dockerfile):
   ```sh
   fly launch --copy-config --yes
   ```
   Or deploy updates to an existing app:
   ```sh
   fly deploy
   ```

The included `fly.toml` configures:
- Container build via `Dockerfile` (with `uv`, `yt-dlp`, `ffmpeg`, and OpenCV runtime libraries)
- `HOST=0.0.0.0` and `PORT=8000` mapped to Fly's `http_service` with HTTPS enforced
- Health checks on `GET /`
- `1gb` shared-CPU VM with auto-stop/auto-start enabled

---

## Run Locally

Install Python 3.14 and [uv](https://docs.astral.sh/uv/), then run:

```sh
uv sync --no-dev
uv run --no-dev python main.py
```

Open `http://127.0.0.1:8000`. `HOST` and `PORT` override the localhost-only
defaults; for containers, explicitly set `HOST=0.0.0.0`. On minimal Linux systems,
the OpenCV wheel also requires the distribution's OpenGL and GLib runtime
libraries (Debian: `libgl1` and `libglib2.0-0`), and `ffmpeg` is recommended for
`yt-dlp`.

### Docker

The `Dockerfile` includes `uv`, `yt-dlp`, `ffmpeg`, and OpenCV runtime libraries:

```sh
docker build -t video-to-slides .
docker run -p 8000:8000 video-to-slides
```

Videos (uploaded or downloaded via `yt-dlp`) are capped at 500 MiB inside a
private session directory.
Session files are deleted after the response has been delivered, including on
processing failures. Configure an ingress/reverse-proxy request-body limit as
well: FastAPI parses multipart uploads into temporary storage before the route
handler runs. No authentication or per-user quotas are provided.

---

## Frontend Assets

Both pages serve committed local CSS and the upload page uses a local JavaScript
module-free script. No CDN scripts or browser-side Tailwind compiler are needed.
Native `fetch` handles PDF blobs without HTMX's text-response swapping; all status
and error messages are rendered as text.

After editing template classes or `static/input.css`, rebuild the committed CSS
using the pinned Tailwind version (Node.js/npm required only for this step):

```sh
npx --yes tailwindcss@3.4.17 -i ./static/input.css -o ./static/styles.css --content './templates/*.html' --minify
```

## Test

```sh
uv sync --group dev
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
node --check static/upload.js
```

Tests cover invalid/missing upload types, untrusted filenames, size boundaries,
generic error responses, session cleanup, invalid video metadata, capture release
on failures, YouTube URL validation and download handling, timestamp parsing and
frame extraction, and actual video-to-AVIF-to-PDF conversion.