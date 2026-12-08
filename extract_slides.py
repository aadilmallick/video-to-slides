import argparse
import math
import os

import cv2
import numpy as np
from PIL import Image


def save_frame_as_avif(frame, output_path):
    """Converts an OpenCV BGR image to RGB and saves it as an AVIF file using Pillow."""
    # OpenCV uses BGR, Pillow uses RGB
    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    img = Image.fromarray(rgb_frame)
    # Save with high quality (90) and good compression speed (speed 6)
    img.save(output_path, "AVIF", quality=90, speed=6)


def extract_slides(video_path, output_folder, threshold=0.05, sample_rate_seconds=5):
    """Extract changed slide frames from a video into AVIF files."""
    if not os.path.exists(output_folder):
        os.makedirs(output_folder)

    cap = cv2.VideoCapture(video_path)
    try:
        if not cap.isOpened():
            print(f"Error: Could not open video file {video_path}")
            return

        fps = cap.get(cv2.CAP_PROP_FPS)
        if not math.isfinite(sample_rate_seconds) or sample_rate_seconds <= 0:
            raise ValueError("Sampling interval must be positive and finite")
        if not math.isfinite(fps) or fps <= 0:
            fps = 30
        frame_interval = max(1, int(fps * sample_rate_seconds))

        prev_frame = None
        slide_count = 0
        frame_idx = 0

        print(f"Processing video at {sample_rate_seconds}s intervals...")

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
                        print(
                            f"Saved slide {slide_count:03d} (Change: {change_percentage:.2%})"
                        )
                else:
                    # Save the first frame as slide 1
                    slide_count += 1
                    slide_path = os.path.join(
                        output_folder, f"slide_{slide_count:03d}.avif"
                    )
                    save_frame_as_avif(frame, slide_path)
                    print(f"Saved initial slide {slide_count:03d}")

                prev_frame = gray_frame

            frame_idx += 1

    finally:
        cap.release()
    print(f"\nDone! Extracted {slide_count} slides to '{output_folder}'")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Extract slide transitions from a presentation video as AVIF images."
    )
    parser.add_argument(
        "video", help="Path to the input video file (e.g., presentation.mp4)"
    )
    parser.add_argument("output", help="Directory where AVIF slides will be saved")
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.05,
        help="Percentage threshold of pixel changes to trigger a new slide (default: 0.05)",
    )
    parser.add_argument(
        "--interval", type=int, default=5, help="Sampling rate in seconds (default: 5)"
    )

    args = parser.parse_args()

    extract_slides(
        video_path=args.video,
        output_folder=args.output,
        threshold=args.threshold,
        sample_rate_seconds=args.interval,
    )
