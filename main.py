import logging
import os
import shutil
import uuid
from pathlib import Path
from typing import Annotated

import anyio
from fastapi import BackgroundTasks, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from utils import (
    convert_avif_to_pdf,
    download_youtube_video,
    extract_frames_at_timestamps,
    extract_slides_from_video,
    parse_timestamps,
    validate_youtube_url,
)

app = FastAPI()
logger = logging.getLogger(__name__)
BASE_DIR = Path(__file__).resolve().parent
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

# Setup directories
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)
MAX_UPLOAD_BYTES = 500 * 1024 * 1024
UPLOAD_CHUNK_BYTES = 1024 * 1024

# Templates
templates = Jinja2Templates(directory=BASE_DIR / "templates")


# Pydantic model for processing settings (demonstrating usage)
class ExtractionSettings(BaseModel):
    """Validated defaults for slide extraction."""

    threshold: float = Field(0.05, ge=0.0, le=1.0)
    sample_rate: int = Field(5, ge=1)


def cleanup_session(session_dir: Path):
    """Background task to remove processed files."""
    if session_dir.exists():
        shutil.rmtree(session_dir)


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """Render the upload page."""
    return templates.TemplateResponse(request, "index.html")


@app.post("/video-upload")
async def upload_video(
    background_tasks: BackgroundTasks,
    file: Annotated[UploadFile, File()],
    timestamps: Annotated[str | None, Form()] = None,
):
    """Validate and process a bounded upload, then deliver its PDF and clean up."""
    # Validate file type
    if not (file.content_type or "").startswith("video/"):
        await file.close()
        return PlainTextResponse(
            content="Error: Please upload a valid video file.", status_code=400
        )

    parsed_timestamps: list[float] | None = None
    if timestamps and timestamps.strip():
        try:
            parsed_timestamps = parse_timestamps(timestamps)
        except ValueError:
            await file.close()
            logger.exception("Invalid timestamps provided")
            return PlainTextResponse(
                content="Error: Invalid timestamps. Use SS, MM:SS, or HH:MM:SS format.",
                status_code=400,
            )

    session_id = str(uuid.uuid4())
    session_dir = UPLOAD_DIR / session_id
    session_dir.mkdir()

    video_path = session_dir / "input_video"
    slides_dir = session_dir / "slides"
    pdf_path = session_dir / "extracted_slides.pdf"
    background_tasks.add_task(cleanup_session, session_dir)

    try:
        # Save uploaded file
        bytes_written = 0
        with video_path.open("wb") as buffer:
            while chunk := await file.read(UPLOAD_CHUNK_BYTES):
                bytes_written += len(chunk)
                if bytes_written > MAX_UPLOAD_BYTES:
                    return PlainTextResponse(
                        "Error: Uploaded video is too large (maximum 500 MiB).",
                        status_code=413,
                    )
                await anyio.to_thread.run_sync(buffer.write, chunk)

        if parsed_timestamps is not None:
            slide_count = await anyio.to_thread.run_sync(
                extract_frames_at_timestamps,
                video_path,
                slides_dir,
                parsed_timestamps,
            )
        else:
            # Offload heavy CPU tasks to a threadpool to avoid blocking the event loop
            # Default settings used here, could be passed from form if needed
            settings = ExtractionSettings()

            slide_count = await anyio.to_thread.run_sync(
                extract_slides_from_video,
                video_path,
                slides_dir,
                settings.threshold,
                settings.sample_rate,
            )

        if slide_count == 0:
            return PlainTextResponse(
                content="No slides were detected in the video. Try a different video or adjust settings.",
                status_code=200,
            )

        # Convert to PDF in threadpool
        await anyio.to_thread.run_sync(convert_avif_to_pdf, slides_dir, pdf_path)

        # Return PDF as download
        return FileResponse(
            path=pdf_path,
            filename="extracted_slides.pdf",
            media_type="application/pdf",
            headers={
                "Content-Disposition": "attachment; filename=extracted_slides.pdf"
            },
        )

    except ValueError:
        logger.exception("Invalid video during processing")
        return PlainTextResponse(
            "Error processing video. Please upload a valid video file.",
            status_code=400,
        )
    except Exception:
        logger.exception("Unexpected video processing failure")
        return PlainTextResponse(
            content="Unexpected error processing video.", status_code=500
        )
    finally:
        await file.close()


@app.post("/youtube-upload")
async def process_youtube_video(
    background_tasks: BackgroundTasks,
    youtube_url: Annotated[str, Form()],
    timestamps: Annotated[str | None, Form()] = None,
):
    """Download a YouTube video, extract slides or timestamped frames, and return a PDF."""
    try:
        valid_url = validate_youtube_url(youtube_url)
    except ValueError:
        logger.exception("Invalid YouTube URL")
        return PlainTextResponse(
            content="Error: Please enter a valid YouTube URL.",
            status_code=400,
        )

    parsed_timestamps: list[float] | None = None
    if timestamps and timestamps.strip():
        try:
            parsed_timestamps = parse_timestamps(timestamps)
        except ValueError:
            logger.exception("Invalid timestamps provided")
            return PlainTextResponse(
                content="Error: Invalid timestamps. Use SS, MM:SS, or HH:MM:SS format.",
                status_code=400,
            )

    session_id = str(uuid.uuid4())
    session_dir = UPLOAD_DIR / session_id
    session_dir.mkdir()

    slides_dir = session_dir / "slides"
    pdf_path = session_dir / "extracted_slides.pdf"
    background_tasks.add_task(cleanup_session, session_dir)

    try:
        video_path = await anyio.to_thread.run_sync(
            download_youtube_video,
            valid_url,
            session_dir,
            MAX_UPLOAD_BYTES,
        )

        if parsed_timestamps is not None:
            slide_count = await anyio.to_thread.run_sync(
                extract_frames_at_timestamps,
                video_path,
                slides_dir,
                parsed_timestamps,
            )
        else:
            settings = ExtractionSettings()
            slide_count = await anyio.to_thread.run_sync(
                extract_slides_from_video,
                video_path,
                slides_dir,
                settings.threshold,
                settings.sample_rate,
            )

        if slide_count == 0:
            return PlainTextResponse(
                content="No slides were detected in the video. Try a different video or adjust settings.",
                status_code=200,
            )

        await anyio.to_thread.run_sync(convert_avif_to_pdf, slides_dir, pdf_path)

        return FileResponse(
            path=pdf_path,
            filename="extracted_slides.pdf",
            media_type="application/pdf",
            headers={
                "Content-Disposition": "attachment; filename=extracted_slides.pdf"
            },
        )

    except ValueError:
        logger.exception("Invalid YouTube video or timestamps during processing")
        return PlainTextResponse(
            content="Error processing YouTube video. Please check the URL and timestamps.",
            status_code=400,
        )
    except Exception:
        logger.exception("Unexpected YouTube processing failure")
        return PlainTextResponse(
            content="Unexpected error processing YouTube video.",
            status_code=500,
        )


@app.get("/{full_path:path}", response_class=HTMLResponse)
async def catch_all(request: Request, full_path: str):
    """Render the custom not-found page for unmatched routes."""
    return templates.TemplateResponse(request, "404.html", status_code=404)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app, host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8000"))
    )
