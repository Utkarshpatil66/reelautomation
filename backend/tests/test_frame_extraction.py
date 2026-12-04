from pathlib import Path
import subprocess

import pytest

from backend.app.services import frame_extraction as frames


def test_extracts_spread_resized_frames_and_cleans_temp_dir(tmp_path: Path, monkeypatch):
    video = tmp_path / "source.mp4"
    video.write_bytes(b"video")
    monkeypatch.setattr(frames.shutil, "which", lambda name: f"/fake/{name}")
    signature_index = 0

    def fake_run(command, **_kwargs):
        nonlocal signature_index
        if Path(command[0]).name == "ffprobe":
            return subprocess.CompletedProcess(command, 0, stdout=b"12.0", stderr=b"")
        if command[-3:] == ["-f", "rawvideo", "pipe:1"]:
            signature_index += 1
            return subprocess.CompletedProcess(command, 0, stdout=bytes([signature_index * 10]) * 1024, stderr=b"")
        Path(command[-1]).write_bytes(Path(command[-1]).name.encode())
        return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")

    monkeypatch.setattr(frames.subprocess, "run", fake_run)
    with frames.extract_representative_frames(video, temp_root=tmp_path) as extracted:
        assert len(extracted) == 8
        assert all(frame.suffix == ".jpg" and frame.is_file() for frame in extracted)
        temp_directory = extracted[0].parent
        assert temp_directory.exists()
    assert not temp_directory.exists()


def test_missing_ffmpeg_is_reported(tmp_path: Path, monkeypatch):
    video = tmp_path / "source.mp4"
    video.write_bytes(b"video")
    monkeypatch.setattr(frames.shutil, "which", lambda _name: None)
    with pytest.raises(frames.FrameExtractionError, match="FFmpeg is not installed"):
        with frames.extract_representative_frames(video):
            pass


def test_corrupted_video_error_is_readable(tmp_path: Path, monkeypatch):
    video = tmp_path / "broken.mp4"
    video.write_bytes(b"broken")
    monkeypatch.setattr(frames.shutil, "which", lambda name: f"/fake/{name}")

    def fail_run(command, **_kwargs):
        raise subprocess.CalledProcessError(1, command, stderr=b"moov atom not found")

    monkeypatch.setattr(frames.subprocess, "run", fail_run)
    with pytest.raises(frames.FrameExtractionError, match="moov atom not found"):
        frames.video_duration(video)
