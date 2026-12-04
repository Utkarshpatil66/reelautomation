from contextlib import contextmanager
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from collections.abc import Iterator


class FrameExtractionError(RuntimeError):
    pass


def _run(command: list[str], *, timeout: int = 45) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(command, capture_output=True, check=True, timeout=timeout)
    except FileNotFoundError as exc:
        raise FrameExtractionError(f"{Path(command[0]).name} is not installed or is not available on PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise FrameExtractionError("FFmpeg timed out while reading the video.") from exc
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode("utf-8", "replace")[-500:] if exc.stderr else ""
        detail = re.sub(r"[A-Za-z]:\\[^\s'\"]+", "[video file]", detail)
        detail = re.sub(r"/(?:[^\s:/]+/)+[^\s:]+", "[video file]", detail)
        raise FrameExtractionError(f"Video frame extraction failed: {detail or 'the video could not be decoded.'}") from exc


def video_duration(video_path: Path) -> float:
    if not video_path.is_file():
        raise FrameExtractionError("The downloaded video file is missing.")
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise FrameExtractionError("FFprobe is not installed or is not available on PATH.")
    result = _run([
        ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(video_path)
    ])
    try:
        duration = float(result.stdout.decode("ascii").strip())
    except (ValueError, UnicodeDecodeError) as exc:
        raise FrameExtractionError("FFprobe could not determine the video duration.") from exc
    if duration <= 0:
        raise FrameExtractionError("The video has no usable duration.")
    return duration


def _signature(ffmpeg: str, video_path: Path, timestamp: float) -> bytes:
    result = _run([
        ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", f"{timestamp:.3f}", "-i", str(video_path),
        "-vf", "scale=32:32:force_original_aspect_ratio=decrease,pad=32:32:(ow-iw)/2:(oh-ih)/2,format=gray",
        "-frames:v", "1", "-f", "rawvideo", "pipe:1",
    ])
    return result.stdout


def _similar(left: bytes, right: bytes) -> bool:
    if len(left) != len(right) or not left:
        return False
    return sum(abs(a - b) for a, b in zip(left, right)) / len(left) < 3.0


@contextmanager
def extract_representative_frames(video_path: Path, *, temp_root: Path | None = None) -> Iterator[list[Path]]:
    """Extract eight spread-out, resized frames; clean the dedicated temp folder on exit."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise FrameExtractionError("FFmpeg is not installed or is not available on PATH.")
    duration = video_duration(video_path)
    with tempfile.TemporaryDirectory(prefix="reel-analysis-frames-", dir=temp_root) as folder:
        frame_dir = Path(folder)
        candidates: list[tuple[Path, bytes]] = []
        for index in range(8):
            timestamp = duration * (index + 0.5) / 8
            signature = _signature(ffmpeg, video_path, timestamp)
            if len(signature) != 32 * 32:
                continue
            output = frame_dir / f"frame_{index + 1:02}.jpg"
            _run([
                ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", f"{timestamp:.3f}", "-i", str(video_path),
                "-vf", "scale=512:512:force_original_aspect_ratio=decrease", "-frames:v", "1", "-q:v", "4", str(output),
            ])
            if output.is_file() and output.stat().st_size:
                candidates.append((output, signature))

        selected: list[tuple[Path, bytes]] = []
        seen: set[str] = set()
        for candidate in candidates:
            digest = hashlib.sha256(candidate[0].read_bytes()).hexdigest()
            if digest in seen:
                continue
            seen.add(digest)
            if all(not _similar(candidate[1], previous[1]) for previous in selected):
                selected.append(candidate)
        if not selected:
            raise FrameExtractionError("FFmpeg could not extract any representative frames from this video.")
        yield [path for path, _ in selected[:12]]
