from unittest.mock import Mock

import cv2
import numpy as np
import pytest
from PIL import Image

import extract_slides
import utils


@pytest.fixture(params=[utils, extract_slides])
def extractor(request):
    """Exercise the shared server behavior and standalone CLI implementation."""
    module = request.param
    function = (
        module.extract_slides_from_video if module is utils else module.extract_slides
    )
    return module, function


def fake_capture(fps=30, opened=True):
    """Create a capture with one frame followed by EOF."""
    cap = Mock()
    cap.isOpened.return_value = opened
    cap.get.return_value = fps
    cap.read.side_effect = [(True, np.zeros((8, 8, 3), dtype=np.uint8)), (False, None)]
    return cap


@pytest.mark.parametrize("fps", [0, -1, float("nan"), float("inf"), 0.01, 30])
def test_sampling_fps_fallback_and_clamp(extractor, monkeypatch, tmp_path, fps):
    """Invalid or low FPS must never produce a zero or non-finite interval."""
    module, function = extractor
    cap = fake_capture(fps)
    monkeypatch.setattr(module.cv2, "VideoCapture", Mock(return_value=cap))
    save = Mock()
    monkeypatch.setattr(module, "save_frame_as_avif", save)
    function("video", tmp_path, sample_rate_seconds=0.01)
    save.assert_called_once()
    cap.release.assert_called_once()


@pytest.mark.parametrize("interval", [0, -1, float("nan"), float("inf")])
def test_invalid_interval_releases_capture(extractor, monkeypatch, tmp_path, interval):
    """Reject invalid sampling intervals and still release the capture."""
    module, function = extractor
    cap = fake_capture()
    monkeypatch.setattr(module.cv2, "VideoCapture", Mock(return_value=cap))
    with pytest.raises(ValueError, match="positive and finite"):
        function("video", tmp_path, sample_rate_seconds=interval)
    cap.release.assert_called_once()


@pytest.mark.parametrize("stage", ["save", "color", "read", "metadata"])
def test_failure_releases_capture(extractor, monkeypatch, tmp_path, stage):
    """Release native resources if reading, metadata, conversion or encoding fails."""
    module, function = extractor
    cap = fake_capture()
    monkeypatch.setattr(module.cv2, "VideoCapture", Mock(return_value=cap))
    if stage == "save":
        monkeypatch.setattr(
            module, "save_frame_as_avif", Mock(side_effect=RuntimeError)
        )
    elif stage == "color":
        monkeypatch.setattr(module.cv2, "cvtColor", Mock(side_effect=RuntimeError))
    else:
        getattr(cap, "read" if stage == "read" else "get").side_effect = RuntimeError
    with pytest.raises(RuntimeError):
        function("video", tmp_path)
    cap.release.assert_called_once()


def test_unopened_capture_released(extractor, monkeypatch, tmp_path):
    """Even captures that fail to open must be released."""
    module, function = extractor
    cap = fake_capture(opened=False)
    monkeypatch.setattr(module.cv2, "VideoCapture", Mock(return_value=cap))
    if module is utils:
        with pytest.raises(ValueError):
            function("bad", tmp_path)
    else:
        function("bad", tmp_path)
    cap.release.assert_called_once()


def test_real_video_to_pdf(tmp_path):
    """Exercise actual OpenCV decoding, AVIF encoding and PDF assembly."""
    video = tmp_path / "input.avi"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 1, (64, 64))
    assert writer.isOpened()
    try:
        for value in (0, 255):
            writer.write(np.full((64, 64, 3), value, dtype=np.uint8))
    finally:
        writer.release()
    slides = tmp_path / "slides"
    assert utils.extract_slides_from_video(video, slides, sample_rate_seconds=1) == 2
    pdf = utils.convert_avif_to_pdf(slides, tmp_path / "slides.pdf")
    assert pdf.read_bytes().startswith(b"%PDF")
    assert pdf.read_bytes().count(b"/Type /Page\n") == 2


def test_natural_order_and_empty_pdf(tmp_path):
    """Order slide numbers naturally and reject empty slide collections."""
    paths = [tmp_path / f"slide_{number}.avif" for number in (10, 2, 1)]
    assert [p.stem for p in sorted(paths, key=utils.natural_sort_key)] == [
        "slide_1",
        "slide_2",
        "slide_10",
    ]
    with pytest.raises(ValueError, match="No AVIF"):
        utils.convert_avif_to_pdf(tmp_path, tmp_path / "empty.pdf")
    for path in paths:
        Image.new("RGB", (8, 8), "white").save(path, "AVIF")
    assert utils.convert_avif_to_pdf(tmp_path, tmp_path / "output.pdf").is_file()
