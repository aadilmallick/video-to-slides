import logging
import os
import re
import shutil
import uuid
from pathlib import Path
from typing import Annotated
from fastapi import FastAPI, UploadFile, File, Request, BackgroundTasks
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
import anyio
from utils import extract_slides_from_video, convert_avif_to_pdf

app = FastAPI()
logger = logging.getLogger(__name__)

# Setup directories
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)
MAX_UPLOAD_SIZE = 500 * 1024 * 1024

# Templates
templates = Jinja2Templates(directory="templates")

# Pydantic model for processing settings (demonstrating usage)
class ExtractionSettings(BaseModel):
    threshold: float = Field(0.05, ge=0.0, le=1.0)
    sample_rate: int = Field(5, ge=1)

def cleanup_session(session_dir: Path):
    """Background task to remove processed files."""
    if session_dir.exists():
        shutil.rmtree(session_dir)

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(request, "index.html")

@app.post("/video-upload")
async def upload_video(
    background_tasks: BackgroundTasks,
    file: Annotated[UploadFile, File(...)]
):
    # Validate file type
    content_type = file.content_type or ""
    if not content_type.startswith("video/"):
        return HTMLResponse(
            content='<div class="p-4 bg-red-100 text-red-700 rounded-lg">Error: Please upload a valid video file.</div>',
            status_code=400
        )

    session_id = str(uuid.uuid4())
    session_dir = UPLOAD_DIR / session_id
    session_dir.mkdir()

    extension = Path(file.filename or "").suffix
    if not re.fullmatch(r"\.[A-Za-z0-9]{1,10}", extension):
        extension = ""
    video_path = session_dir / f"upload{extension}"
    slides_dir = session_dir / "slides"
    pdf_path = session_dir / "extracted_slides.pdf"

    try:
        # Save uploaded file
        too_large = False
        with video_path.open("wb") as buffer:
            size = 0
            while chunk := file.file.read(min(1024 * 1024, MAX_UPLOAD_SIZE + 1 - size)):
                size += len(chunk)
                if size > MAX_UPLOAD_SIZE:
                    too_large = True
                    break
                buffer.write(chunk)

        if too_large:
            video_path.unlink(missing_ok=True)
            cleanup_session(session_dir)
            return HTMLResponse(
                content='<div class="p-4 bg-red-100 text-red-700 rounded-lg">Error: The uploaded video is too large.</div>',
                status_code=413
            )

        # Offload heavy CPU tasks to a threadpool to avoid blocking the event loop
        # Default settings used here, could be passed from form if needed
        settings = ExtractionSettings()

        slide_count = await anyio.to_thread.run_sync(
            extract_slides_from_video,
            video_path,
            slides_dir,
            settings.threshold,
            settings.sample_rate
        )

        if slide_count == 0:
            background_tasks.add_task(cleanup_session, session_dir)
            return HTMLResponse(
                content='<div class="p-4 bg-yellow-100 text-yellow-700 rounded-lg">No slides were detected in the video. Try a different video or adjust settings.</div>',
                status_code=200
            )

        # Convert to PDF in threadpool
        await anyio.to_thread.run_sync(convert_avif_to_pdf, slides_dir, pdf_path)

        # Schedule cleanup after sending the file
        background_tasks.add_task(cleanup_session, session_dir)

        # Return PDF as download
        return FileResponse(
            path=pdf_path,
            filename="extracted_slides.pdf",
            media_type="application/pdf",
            headers={"Content-Disposition": "attachment; filename=extracted_slides.pdf"}
        )

    except Exception:
        logger.exception("Error processing uploaded video")
        background_tasks.add_task(cleanup_session, session_dir)
        return HTMLResponse(
            content='<div class="p-4 bg-red-100 text-red-700 rounded-lg">Unable to process the video. Please try another file.</div>',
            status_code=500
        )

@app.get("/{full_path:path}", response_class=HTMLResponse)
async def catch_all(request: Request, full_path: str):
    return templates.TemplateResponse(request, "404.html", status_code=404)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=os.getenv("HOST", "127.0.0.1"), port=8000)
