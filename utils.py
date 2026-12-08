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
