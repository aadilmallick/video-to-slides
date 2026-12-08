from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Isolate all request session files in a temporary directory."""
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path)
    with TestClient(main.app) as client:
        yield client
    assert list(tmp_path.iterdir()) == []


def test_pages_and_local_assets(client):
    """Serve both pages and production assets without runtime CDN dependencies."""
    response = client.get("/")
    assert response.status_code == 200
    assert 'aria-label="Upload presentation video"' in response.text
    assert 'type="file" class="hidden"' not in response.text
    assert "https://" not in response.text
    assert client.get("/missing").status_code == 404
    for asset in ("styles.css", "upload.js"):
        assert client.get(f"/static/{asset}").status_code == 200


@pytest.mark.parametrize(
    "content_type", [None, "text/plain", "application/octet-stream"]
)
def test_invalid_content_type(client, content_type):
    """Missing and non-video MIME types must fail cleanly, not raise a 500."""
    response = client.post(
        "/video-upload", files={"file": ("test", b"bad", content_type)}
    )
    assert response.status_code == 400
    assert response.headers["content-type"].startswith("text/plain")


def test_missing_part_content_type(client):
    """Exercise a multipart file part without a Content-Type header at all."""
    body = (
        b'--boundary\r\nContent-Disposition: form-data; name="file"; '
        b'filename="test.mp4"\r\n\r\nbad\r\n--boundary--\r\n'
    )
    response = client.post(
        "/video-upload",
        content=body,
        headers={"Content-Type": "multipart/form-data; boundary=boundary"},
    )
    assert response.status_code == 400


@pytest.mark.parametrize(
    "filename", ["../../escape.mp4", "/tmp/escape.mp4", "test.mp4"]
)
def test_safe_upload_path_and_download(client, monkeypatch, filename):
    """Ignore client filenames and clean up only after the PDF is delivered."""

    def extract(video, slides, *_):
        """Inspect the bounded, server-generated upload path."""
        assert video.name == "input_video"
        assert video.parent.parent == main.UPLOAD_DIR
        assert video.read_bytes() == b"video data"
        return 1

    def convert(slides, pdf):
        """Create a small fixture PDF for response delivery."""
        pdf.write_bytes(b"%PDF-1.4\nfixture")

    monkeypatch.setattr(main, "extract_slides_from_video", extract)
    monkeypatch.setattr(main, "convert_avif_to_pdf", convert)
    response = client.post(
        "/video-upload", files={"file": (filename, b"video data", "video/mp4")}
    )
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")
    assert response.headers["content-type"] == "application/pdf"
    assert "extracted_slides.pdf" in response.headers["content-disposition"]
    assert not list(main.UPLOAD_DIR.iterdir())


@pytest.mark.parametrize("size, expected", [(4, 200), (5, 413)])
def test_size_boundary(client, monkeypatch, size, expected):
    """Stop oversized uploads, including multi-chunk requests, before extraction."""
    monkeypatch.setattr(main, "MAX_UPLOAD_BYTES", 4)
    monkeypatch.setattr(main, "UPLOAD_CHUNK_BYTES", 2)
    extract = Mock(return_value=0)
    monkeypatch.setattr(main, "extract_slides_from_video", extract)
    response = client.post(
        "/video-upload", files={"file": ("test.mp4", b"x" * size, "video/mp4")}
    )
    assert response.status_code == expected
    assert extract.call_count == (1 if expected == 200 else 0)
    assert not list(main.UPLOAD_DIR.iterdir())


@pytest.mark.parametrize("stage", ["extract", "convert", "write"])
@pytest.mark.parametrize("error, expected", [(ValueError, 400), (RuntimeError, 500)])
def test_errors_are_generic_and_cleanup(
    client, monkeypatch, caplog, stage, error, expected
):
    """Log details server-side without reflecting markup or paths in responses."""
    secret = "<script>alert('xss')</script>/private/server/path"
    monkeypatch.setattr(main, "extract_slides_from_video", Mock(return_value=1))
    if stage == "write":
        monkeypatch.setattr(Path, "open", Mock(side_effect=error(secret)))
    else:
        target = (
            "extract_slides_from_video" if stage == "extract" else "convert_avif_to_pdf"
        )
        monkeypatch.setattr(main, target, Mock(side_effect=error(secret)))
    response = client.post(
        "/video-upload", files={"file": ("test.mp4", b"bad", "video/mp4")}
    )
    assert response.status_code == expected
    assert secret not in response.text
    assert secret in caplog.text
    assert not list(main.UPLOAD_DIR.iterdir())


def test_video_upload_with_timestamps(client, monkeypatch):
    """Extract frames at provided timestamps for uploaded videos."""
    captured = {}

    def extract_ts(video, slides, timestamps):
        captured["timestamps"] = timestamps
        return 2

    def convert(slides, pdf):
        pdf.write_bytes(b"%PDF-1.4\nfixture")

    monkeypatch.setattr(main, "extract_frames_at_timestamps", extract_ts)
    monkeypatch.setattr(main, "convert_avif_to_pdf", convert)
    response = client.post(
        "/video-upload",
        files={"file": ("test.mp4", b"video data", "video/mp4")},
        data={"timestamps": "0:01, 1:02:06"},
    )
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")
    assert captured["timestamps"] == [1.0, 3726.0]


def test_youtube_invalid_url_and_timestamps(client, monkeypatch):
    """Reject invalid YouTube URLs or timestamps before downloading."""
    download = Mock()
    monkeypatch.setattr(main, "download_youtube_video", download)

    bad_url = client.post(
        "/youtube-upload", data={"youtube_url": "https://example.com/video"}
    )
    assert bad_url.status_code == 400
    assert download.call_count == 0

    bad_ts = client.post(
        "/youtube-upload",
        data={
            "youtube_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "timestamps": "invalid",
        },
    )
    assert bad_ts.status_code == 400
    assert download.call_count == 0


@pytest.mark.parametrize("timestamps", [None, "0:01, 2:02"])
def test_youtube_upload_success_and_cleanup(client, monkeypatch, timestamps):
    """Download YouTube video, run auto or timestamp extraction, and clean up."""

    def fake_download(url, output_dir, max_bytes):
        video = output_dir / "youtube_video.mp4"
        video.write_bytes(b"yt-video")
        return video

    extract_auto = Mock(return_value=1)
    extract_ts = Mock(return_value=2)

    def convert(slides, pdf):
        pdf.write_bytes(b"%PDF-1.4\nfixture")

    monkeypatch.setattr(main, "download_youtube_video", fake_download)
    monkeypatch.setattr(main, "extract_slides_from_video", extract_auto)
    monkeypatch.setattr(main, "extract_frames_at_timestamps", extract_ts)
    monkeypatch.setattr(main, "convert_avif_to_pdf", convert)

    data = {"youtube_url": "https://youtu.be/dQw4w9WgXcQ"}
    if timestamps is not None:
        data["timestamps"] = timestamps

    response = client.post("/youtube-upload", data=data)
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")
    if timestamps is None:
        extract_auto.assert_called_once()
        extract_ts.assert_not_called()
    else:
        extract_ts.assert_called_once()
        assert extract_ts.call_args[0][2] == [1.0, 122.0]
        extract_auto.assert_not_called()
    assert not list(main.UPLOAD_DIR.iterdir())


@pytest.mark.parametrize("error, expected", [(ValueError, 400), (RuntimeError, 500)])
def test_youtube_errors_are_generic_and_cleanup(
    client, monkeypatch, caplog, error, expected
):
    """Log YouTube failures server-side without leaking internals and clean up."""
    secret = "<script>alert('xss')</script>/private/server/path"
    monkeypatch.setattr(main, "download_youtube_video", Mock(side_effect=error(secret)))
    response = client.post(
        "/youtube-upload",
        data={"youtube_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
    )
    assert response.status_code == expected
    assert secret not in response.text
    assert secret in caplog.text
    assert not list(main.UPLOAD_DIR.iterdir())
