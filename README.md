# Video to PDF Slide Extractor

Upload a presentation video or provide a YouTube URL and download its extracted slides as a PDF. Supports automatic slide-change detection or extracting frames at specific timestamps (e.g. `0:01, 2:02, 25:43, 1:02:06`).

## Run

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

## Frontend assets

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
on failures, and actual video-to-AVIF-to-PDF conversion.