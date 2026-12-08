import math
import os
import re
from pathlib import Path

import cv2
import numpy as np
import pillow_avif  # noqa: F401
from PIL import Image


def save_frame_as_avif(frame, output_path):
    """Converts an OpenCV BGR image to RGB and saves it as an AVIF file using Pillow."""
    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    img = Image.fromarray(rgb_frame)
    img.save(output_path, "AVIF", quality=90, speed=6)


def extract_slides_from_video(
    video_path, output_folder, threshold=0.05, sample_rate_seconds=5
):
    """Extracts slides from a video file based on frame differences."""
    if not os.path.exists(output_folder):
        os.makedirs(output_folder)

    cap = cv2.VideoCapture(str(video_path))
    try:
        if not cap.isOpened():
            raise ValueError(f"Could not open video file {video_path}")

        fps = cap.get(cv2.CAP_PROP_FPS)
        if not math.isfinite(sample_rate_seconds) or sample_rate_seconds <= 0:
            raise ValueError("Sampling interval must be positive and finite")
        if not math.isfinite(fps) or fps <= 0:
            fps = 30
        frame_interval = max(1, int(fps * sample_rate_seconds))

        prev_frame = None
        slide_count = 0
        frame_idx = 0

        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break

            if frame_idx % frame_interval == 0:
                gray_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

                if prev_frame is not None:
                    diff = cv2.absdiff(gray_frame, prev_frame)
                    _, thresh = cv2.threshold(diff, 30, 255, cv2.THRESH_BINARY)
                    non_zero_count = np.count_nonzero(thresh)

                    total_pixels = gray_frame.size
                    change_percentage = non_zero_count / total_pixels

                    if change_percentage > threshold:
                        slide_count += 1
                        slide_path = os.path.join(
                            output_folder, f"slide_{slide_count:03d}.avif"
                        )
                        save_frame_as_avif(frame, slide_path)
                else:
                    slide_count += 1
                    slide_path = os.path.join(
                        output_folder, f"slide_{slide_count:03d}.avif"
                    )
                    save_frame_as_avif(frame, slide_path)

                prev_frame = gray_frame

            frame_idx += 1

    finally:
        cap.release()
    return slide_count


def natural_sort_key(path: Path):
    """Sort numbered slide filenames in numeric rather than lexical order."""
    parts = re.split(r"(\d+)", path.stem)
    return [int(p) if p.isdigit() else p.lower() for p in parts]


def convert_avif_to_pdf(avif_folder, output_pdf_path):
    """Converts a folder of AVIF images into a single PDF file."""
    input_dir = Path(avif_folder)
    output_pdf = Path(output_pdf_path)

    avif_files = sorted(
        input_dir.glob("*.avif"),
        key=natural_sort_key,
    )

    if not avif_files:
        raise ValueError(f"No AVIF files found in {avif_folder}")

    pdf_pages = []

    for avif_file in avif_files:
        img = Image.open(avif_file)

        if img.mode in ("RGBA", "LA"):
            background = Image.new("RGB", img.size, (255, 255, 255))
            background.paste(
                img,
                mask=img.getchannel("A") if img.mode == "RGBA" else img.getchannel("L"),
            )
            img = background
        else:
            img = img.convert("RGB")

        pdf_pages.append(img)

    if not pdf_pages:
        raise ValueError("No pages to save to PDF")

    first_page = pdf_pages[0]
    remaining_pages = pdf_pages[1:]

    first_page.save(
        output_pdf,
        "PDF",
        resolution=300.0,
        save_all=True,
        append_images=remaining_pages,
    )
    return output_pdf


_TIMESTAMP_RE = re.compile(
    r"^(?:(\d+):)?([0-5]?\d):([0-5]?\d(?:\.\d+)?)$|^(\d+(?:\.\d+)?)$"
)


def parse_timestamps(raw_timestamps: str) -> list[float]:
    """Parse comma- or whitespace-separated timestamps into seconds."""
    if not raw_timestamps or not raw_timestamps.strip():
        raise ValueError("Please provide at least one timestamp.")

    tokens = [
        token.strip()
        for token in re.split(r"[\s,]+", raw_timestamps.strip())
        if token.strip()
    ]
    if not tokens:
        raise ValueError("Please provide at least one timestamp.")

    parsed: list[float] = []
    for token in tokens:
        match = _TIMESTAMP_RE.match(token)
        if not match:
            raise ValueError(
                f"Invalid timestamp '{token}'. Use SS, MM:SS, or HH:MM:SS format."
            )
        hours_str, minutes_str, seconds_str, total_seconds_str = match.groups()
        if total_seconds_str is not None:
            seconds = float(total_seconds_str)
        else:
            hours = int(hours_str) if hours_str is not None else 0
            minutes = int(minutes_str)
            sec = float(seconds_str)
            if sec >= 60:
                raise ValueError(
                    f"Invalid timestamp '{token}'. Seconds must be less than 60."
                )
            seconds = hours * 3600 + minutes * 60 + sec

        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError(f"Invalid timestamp '{token}'.")
        parsed.append(seconds)

    return parsed


def extract_frames_at_timestamps(
    video_path, output_folder, timestamps: list[float]
) -> int:
    """Extract specific video frames at the given timestamps (in seconds) as AVIF files."""
    if not timestamps:
        raise ValueError("Please provide at least one timestamp.")
    for ts in timestamps:
        if not math.isfinite(ts) or ts < 0:
            raise ValueError("Timestamps must be non-negative and finite.")

    if not os.path.exists(output_folder):
        os.makedirs(output_folder)

    cap = cv2.VideoCapture(str(video_path))
    try:
        if not cap.isOpened():
            raise ValueError(f"Could not open video file {video_path}")

        slide_count = 0
        for ts_seconds in timestamps:
            cap.set(cv2.CAP_PROP_POS_MSEC, ts_seconds * 1000.0)
            ret, frame = cap.read()
            if not ret or frame is None:
                raise ValueError(
                    f"Timestamp {ts_seconds:.2f}s is out of range for this video."
                )
            slide_count += 1
            slide_path = os.path.join(output_folder, f"slide_{slide_count:03d}.avif")
            save_frame_as_avif(frame, slide_path)
    finally:
        cap.release()

    return slide_count


_ALLOWED_YOUTUBE_HOSTS = frozenset(
    {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "music.youtube.com",
        "youtube-nocookie.com",
        "www.youtube-nocookie.com",
        "youtu.be",
    }
)


def validate_youtube_url(url: str) -> str:
    """Validate that a URL is an HTTP(S) YouTube URL."""
    from urllib.parse import urlparse

    cleaned = (url or "").strip()
    parsed = urlparse(cleaned)
    hostname = (parsed.hostname or "").lower()
    if (
        parsed.scheme not in ("http", "https")
        or hostname not in _ALLOWED_YOUTUBE_HOSTS
        or (not parsed.path.strip("/") and not parsed.query)
    ):
        raise ValueError("Please enter a valid YouTube URL.")
    return cleaned


def download_youtube_video(
    url: str, output_dir: Path, max_bytes: int = 500 * 1024 * 1024
) -> Path:
    """Download a YouTube video into output_dir using yt-dlp and return its path."""
    import yt_dlp

    valid_url = validate_youtube_url(url)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    ydl_opts = {
        "format": "bestvideo[ext=mp4]/best[ext=mp4]/best",
        "outtmpl": str(output_path / "youtube_video.%(ext)s"),
        "noplaylist": True,
        "max_filesize": max_bytes,
        "quiet": True,
        "no_warnings": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(valid_url, download=True)
            downloaded = Path(ydl.prepare_filename(info)) if info else None
    except yt_dlp.utils.DownloadError as exc:
        raise ValueError("Could not download the YouTube video.") from exc

    if downloaded is None or not downloaded.is_file():
        candidates = list(output_path.glob("youtube_video.*"))
        downloaded = candidates[0] if candidates else None

    if downloaded is None or not downloaded.is_file():
        raise ValueError("Could not download the YouTube video.")

    size = downloaded.stat().st_size
    if size == 0:
        raise ValueError("Downloaded YouTube video is empty.")
    if size > max_bytes:
        raise ValueError("Downloaded YouTube video exceeds the maximum allowed size.")

    return downloaded
