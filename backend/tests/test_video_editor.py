import subprocess
from pathlib import Path

import pytest

from backend.app.services.brand_templates import BRANDING_DIR, available_fonts
from backend.app.services.video_editor import VideoRenderError, probe_video, render_preview, render_video, wrap_headline


def _run(command: list[str]) -> None:
    subprocess.run(command, capture_output=True, check=True, timeout=30)


def make_video(path: Path, size: str, with_audio: bool) -> None:
    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=blue:s={size}:d=1:r=15"]
    if with_audio:
        command.extend(["-f", "lavfi", "-i", "sine=frequency=880:duration=1"])
    command.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p"])
    if with_audio:
        command.extend(["-c:a", "aac", "-shortest"])
    command.extend(["-y", str(path)])
    _run(command)


def make_logo(path: Path) -> None:
    _run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=red:s=64x32", "-frames:v", "1", "-y", str(path)])


def render_settings(template_id: str) -> dict:
    fonts = available_fonts()
    if not fonts:
        pytest.skip("No system fonts are available for FFmpeg drawtext.")
    return {
        "headline_settings": {
            "font_family": fonts[0]["family"], "font_size": 6, "font_weight": "bold", "color": "#FFFFFF",
            "alignment": "center", "position": "lower_center", "x": 0.5, "y": 0.72,
            "line_spacing": 1.15, "letter_spacing": 0, "outline_enabled": True,
            "outline_color": "#000000", "outline_width": 2, "shadow_enabled": True,
            "shadow_color": "#000000", "shadow_offset": 2, "background_enabled": True,
            "background_color": "#000000", "background_opacity": 0.55, "background_padding": 12,
        },
        "logo_settings": {"asset_filename": "brand.png", "size_percent": 16, "opacity": 0.8, "position": "top_right", "x": 0.9, "y": 0.08},
        "username_settings": {
            "text": "@creator", "font_family": fonts[0]["family"], "font_size": 3,
            "color": "#FFFFFF", "position": "bottom", "alignment": "center", "x": 0.5, "y": 0.94,
            "background_enabled": True, "background_color": "#000000", "background_opacity": 0.4,
            "include_logo_icon": False,
        },
        "video_settings": {"codec": "libx264", "output_format": "mp4", "quality": "high", "preserve_aspect_ratio": True},
    }


@pytest.mark.parametrize(("size", "audio", "dimensions"), [("320x568", True, (320, 568)), ("640x360", False, (640, 360)), ("480x480", False, (480, 480))])
def test_render_preserves_aspect_and_source_audio(tmp_path: Path, size: str, audio: bool, dimensions: tuple[int, int]):
    source = tmp_path / "original.mp4"
    output = tmp_path / "edited.mp4"
    make_video(source, size, audio)
    asset_dir = BRANDING_DIR / "test_brand_render"
    asset_dir.mkdir(parents=True, exist_ok=True)
    logo = asset_dir / "brand.png"
    make_logo(logo)
    settings = render_settings("test_brand_render")

    render_video(
        source=source,
        headline="A very long headline about safely editing a creator video without overwriting the original source",
        template_id="test_brand_render",
        **settings,
        output=output,
    )

    result = probe_video(output)
    assert (result.width, result.height) == dimensions
    assert result.has_audio is audio
    assert source.is_file() and source.stat().st_size > 0
    assert output.is_file() and output.stat().st_size > 0
    logo.unlink(missing_ok=True)
    asset_dir.rmdir()


def test_render_escapes_special_headline_text_and_creates_actual_frame_preview(tmp_path: Path):
    source = tmp_path / "source.mp4"
    make_video(source, "320x568", False)
    template_id = "test_brand_preview"
    asset_dir = BRANDING_DIR / template_id
    asset_dir.mkdir(parents=True, exist_ok=True)
    logo = asset_dir / "brand.png"
    make_logo(logo)
    settings = render_settings(template_id)
    preview = render_preview(
        source=source,
        headline="AI: don't trust %{unsafe} headline input",
        template_id=template_id,
        **settings,
    )
    assert preview.is_file() and preview.stat().st_size > 0
    preview.unlink()
    logo.unlink(missing_ok=True)
    asset_dir.rmdir()


def test_long_headline_wraps_into_multiple_lines():
    wrapped = wrap_headline("This headline should wrap into readable lines on a portrait video", width=320, font_size=24)
    assert "\n" in wrapped


def test_missing_original_video_is_reported(tmp_path: Path):
    with pytest.raises(VideoRenderError, match="original video file is missing"):
        probe_video(tmp_path / "missing.mp4")


def test_render_removes_temporary_text_assets_after_success(tmp_path: Path, monkeypatch):
    from backend.app.services import video_editor

    source = tmp_path / "source.mp4"
    output = tmp_path / "edited.mp4"
    source.write_bytes(b"original")
    monkeypatch.setattr(video_editor, "probe_video", lambda _path: video_editor.VideoInfo(320, 568, 1.0, False))
    seen = {}

    def build_command(**kwargs):
        seen["text_dir"] = kwargs["text_dir"]
        (kwargs["text_dir"] / "headline.txt").write_text("test headline", encoding="utf-8")
        return ["fake-ffmpeg"]

    def fake_run(_command, **_kwargs):
        output.write_bytes(b"rendered")

    monkeypatch.setattr(video_editor, "_render_command", build_command)
    monkeypatch.setattr(video_editor, "_run_render", fake_run)
    monkeypatch.setattr(video_editor, "DATA_DIR", tmp_path)
    video_editor.render_video(
        source=source, headline="A headline", template_id="test", headline_settings={},
        logo_settings={}, username_settings={}, video_settings={}, output=output,
    )
    assert output.is_file()
    assert source.read_bytes() == b"original"
    assert not seen["text_dir"].exists()
