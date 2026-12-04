from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import textwrap
from threading import Thread
from typing import Callable
from uuid import uuid4

from ..database import DATA_DIR
from .brand_templates import BACKEND_DIR, resolve_asset, resolve_font

EDITED_DIR = DATA_DIR / "edited"
PREVIEW_DIR = DATA_DIR / "previews"
RENDER_TIMEOUT_SECONDS = max(120, int(os.getenv("RENDER_TIMEOUT_SECONDS", "3600")))
MAX_LOGO_PIXELS = 16_000_000


class VideoRenderError(RuntimeError):
    pass


@dataclass(frozen=True)
class VideoInfo:
    width: int
    height: int
    duration: float
    has_audio: bool


def _binary(name: str) -> str:
    value = shutil.which(name)
    if not value:
        raise VideoRenderError(f"{name} is not installed or is not available on PATH.")
    return value


def probe_video(path: Path) -> VideoInfo:
    if not path.is_file():
        raise VideoRenderError("The original video file is missing.")
    command = [
        _binary("ffprobe"), "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
        "-of", "json", str(path),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=True, timeout=30)
        import json

        payload = json.loads(result.stdout)
        streams = payload.get("streams", [])
        video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
        duration = float(payload.get("format", {}).get("duration", 0))
        if not video or not video.get("width") or not video.get("height") or duration <= 0:
            raise VideoRenderError("FFprobe could not read the source video dimensions and duration.")
        return VideoInfo(int(video["width"]), int(video["height"]), duration, any(stream.get("codec_type") == "audio" for stream in streams))
    except VideoRenderError:
        raise
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError, TypeError, KeyError) as exc:
        raise VideoRenderError("FFprobe could not read this video. The file may be incomplete or corrupted.") from exc


def _filter_path(path: Path) -> str:
    value = path.resolve().as_posix()
    value = value.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'").replace(",", "\\,").replace("[", "\\[").replace("]", "\\]")
    return f"'{value}'"


def suggest_highlight_phrase(headline: str) -> str:
    cleaned = " ".join(headline.replace("\x00", "").split())
    money = re.search(r"(?:[$€£]\s*)?\d[\d,.]*(?:\s?(?:[KMB]|million|billion))?\s+[\w'-]+(?:\s+[\w'-]+)?", cleaned, re.IGNORECASE)
    if money:
        return money.group(0).strip()
    proper = re.search(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+\b", cleaned)
    if proper:
        return proper.group(0)
    stopwords = {"a", "an", "the", "this", "that", "these", "those", "is", "are", "was", "were", "why", "how", "what", "when", "where", "who", "which", "with", "from", "into", "about", "over", "under", "your", "their", "and", "but", "for", "one", "its"}
    words = re.findall(r"[\w$€£'-]+", cleaned)
    meaningful = [word for word in words if word.casefold() not in stopwords and len(word.strip("$€£'")) > 2]
    return " ".join(meaningful[:2]) if meaningful else ""


def _ass_escape(value: str) -> str:
    return " ".join(value.replace("\x00", "").replace("\r", " ").replace("\n", " ").split()).replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")


def _ass_color(value: str) -> str:
    color = value.lstrip("#")
    return f"&H00{color[4:6]}{color[2:4]}{color[0:2]}&"


def _write_headline_ass(
    path: Path,
    *,
    headline: str,
    highlighted_phrase: str | None,
    font_family: str,
    font_size: int,
    width: int,
    height: int,
    left_margin: int,
    right_margin: int,
    top_margin: int,
    line_spacing: float,
    base_color: str,
    highlight_color: str,
    letter_spacing: int,
) -> None:
    safe_headline = _ass_escape(headline)
    safe_family = re.sub(r"[\r\n,{}]", "", font_family).strip() or "Arial"
    phrase_markup = safe_headline
    phrase = " ".join((highlighted_phrase or "").split())
    if phrase and phrase.casefold() in headline.casefold():
        index = headline.casefold().find(phrase.casefold())
        end = index + len(phrase)
        raw_before = headline[:index]
        before_space = len(raw_before) - len(raw_before.rstrip())
        before = _ass_escape(raw_before.rstrip()) + r"\h" * before_space
        matched = _ass_escape(headline[index:end])
        raw_after = headline[end:]
        after_space = len(raw_after) - len(raw_after.lstrip())
        after = r"\h" * after_space + _ass_escape(raw_after.lstrip())
        phrase_markup = f"{before}{{\\c{_ass_color(highlight_color)}\\b1}}{matched}{{\\c{_ass_color(base_color)}\\b0}}{after}"
    font_size = max(12, min(font_size, round(height * 0.12)))
    spacing = max(0, min(int(letter_spacing), 12))
    content = f"""[Script Info]
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
PlayResX: {width}
PlayResY: {height}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Headline,{safe_family},{font_size},{_ass_color(base_color)},&H000000FF&,&H00000000&,&H00000000&,0,0,0,0,100,100,{spacing},0,1,0,0,7,{left_margin},{right_margin},{top_margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,9:59:59.00,Headline,,0,0,0,,{phrase_markup}
"""
    path.write_text(content, encoding="utf-8-sig")


def _drawtext_at(textfile: Path, fontfile: Path, *, x: int, y: int, size: int, color: str) -> str:
    return "drawtext=" + ":".join((
        f"fontfile={_filter_path(fontfile)}", f"textfile={_filter_path(textfile)}",
        "expansion=none", f"fontsize={size}", f"fontcolor=0x{color.lstrip('#')}",
        f"x={x}", f"y={y}", "fix_bounds=1",
    ))


def wrap_headline(text: str, *, width: int, font_size: int, letter_spacing: int = 0) -> str:
    cleaned = " ".join(text.replace("\x00", "").split())
    if not cleaned:
        raise VideoRenderError("A headline is required before rendering.")
    max_chars = max(8, int(width * 0.88 / max(font_size * 0.58 + letter_spacing * 0.16, 1)))
    return "\n".join(textwrap.wrap(cleaned, width=max_chars, break_long_words=True, break_on_hyphens=False))


def _spaced_text(text: str, spacing: int) -> str:
    if spacing <= 0:
        return text
    thin_space = "\u200a" * max(1, round(spacing / 3))
    return "\n".join(thin_space.join(line) for line in text.splitlines())


def _opacity_color(value: str, opacity: float) -> str:
    return f"{value}@{opacity:.3f}"


def _drawtext_filter(
    *,
    text: str,
    textfile: Path,
    fontfile: Path,
    font_size: int,
    color: str,
    alignment: str,
    position: str,
    x: float,
    y: float,
    width: int,
    height: int,
    outline_enabled: bool = False,
    outline_color: str = "#000000",
    outline_width: int = 0,
    shadow_enabled: bool = False,
    shadow_color: str = "#000000",
    shadow_offset: int = 0,
    background_enabled: bool = False,
    background_color: str = "#000000",
    background_opacity: float = 0,
    background_padding: int = 0,
    line_spacing: float = 1.15,
    letter_spacing: int = 0,
) -> str:
    textfile.write_text(_spaced_text(text, letter_spacing), encoding="utf-8")
    margin = max(12, round(width * 0.045))
    box_width = max(32, round(width * 0.91))
    pos_y = {
        "top": str(margin),
        "upper_center": f"(h-text_h)*0.25",
        "center": "(h-text_h)/2",
        "lower_center": "(h-text_h)*0.68",
        "bottom": f"h-text_h-{margin}",
        "custom": f"h*{y:.5f}-text_h/2",
    }.get(position, "(h-text_h)*0.68")
    # Use an explicit bounding width to keep every wrapped line and its box inside safe margins.
    pos_x = f"{margin}+(w-boxw-{margin * 2})*{x:.5f}" if position == "custom" else str(margin)
    parts = [
        f"fontfile={_filter_path(fontfile)}",
        f"textfile={_filter_path(textfile)}",
        "expansion=none",
        f"fontsize={font_size}",
        f"fontcolor={color}",
        f"text_align={'middle' if alignment == 'center' else alignment}",
        f"boxw={box_width}",
        f"line_spacing={max(0, round(font_size * (line_spacing - 1)))}",
        f"x={pos_x}",
        f"y={pos_y}",
        "fix_bounds=1",
    ]
    if outline_enabled and outline_width:
        parts.extend([f"borderw={outline_width}", f"bordercolor={outline_color}"])
    if shadow_enabled and shadow_offset:
        parts.extend([
            f"shadowx={shadow_offset}", f"shadowy={shadow_offset}",
            f"shadowcolor={_opacity_color(shadow_color, 0.75)}",
        ])
    if background_enabled:
        parts.extend([
            "box=1",
            f"boxcolor={_opacity_color(background_color, background_opacity)}",
            f"boxborderw={background_padding}",
        ])
    return "drawtext=" + ":".join(parts)


def _overlay_position(position: str, x: float, y: float, margin: int) -> tuple[str, str]:
    positions = {
        "top_left": (str(margin), str(margin)),
        "top_right": (f"main_w-overlay_w-{margin}", str(margin)),
        "bottom_left": (str(margin), f"main_h-overlay_h-{margin}"),
        "bottom_right": (f"main_w-overlay_w-{margin}", f"main_h-overlay_h-{margin}"),
        "top": ("(main_w-overlay_w)/2", str(margin)),
        "upper_center": ("(main_w-overlay_w)/2", "main_h*0.25-overlay_h/2"),
        "center": ("(main_w-overlay_w)/2", "(main_h-overlay_h)/2"),
        "lower_center": ("(main_w-overlay_w)/2", "main_h*0.70-overlay_h/2"),
        "bottom": ("(main_w-overlay_w)/2", f"main_h-overlay_h-{margin}"),
        "custom": (f"main_w*{x:.5f}-overlay_w/2", f"main_h*{y:.5f}-overlay_h/2"),
    }
    return positions.get(position, positions["top_right"])


def _render_command(
    *,
    source: Path,
    output: Path,
    template_id: str,
    headline: str,
    highlighted_phrase: str | None,
    branding_settings: dict,
    original_header_settings: dict,
    headline_settings: dict,
    logo_settings: dict,
    username_settings: dict,
    video_settings: dict,
    duration: float,
    width: int,
    height: int,
    text_dir: Path,
    preview: bool,
) -> list[str]:
    ffmpeg = _binary("ffmpeg")
    hs = headline_settings
    branding = branding_settings or {}
    header = original_header_settings or {}
    if header.get("unit", "percentage") == "percentage":
        header_height = round(height * float(header.get("height_percent", 34.375)) / 100)
    else:
        header_height = int(header.get("height_pixels", 660))
    if header_height < 1 or header_height >= height:
        raise VideoRenderError("Original header boundary must be inside the source video frame.")

    left_margin = max(0, round(width * float(hs.get("margin_left_percent", branding.get("horizontal_margin_percent", 7.7))) / 100))
    right_margin = max(0, round(width * float(hs.get("margin_right_percent", branding.get("horizontal_margin_percent", 7.7))) / 100))
    title_y = round(header_height * float(hs.get("y", 0.652)))
    name = str(branding.get("page_name", "")).strip()
    username = str(branding.get("username", "")).strip()
    headline_font_family = str(hs.get("font_family", "Arial"))
    headline_font = resolve_font(template_id, headline_font_family, hs.get("font_asset"), "normal")
    name_font = resolve_font(template_id, headline_font_family, hs.get("font_asset"), "bold")
    username_font = headline_font
    headline_size = max(12, round(width * float(hs.get("font_size", 4.3)) / 100))
    available_width = max(100, width - left_margin - right_margin)
    available_height = max(1, header_height - title_y - max(8, round(header_height * 0.02)))
    def line_count(size: int) -> int:
        chars = max(8, int(available_width / max(size * 0.55 + int(hs.get("letter_spacing", 0)), 1)))
        return len(textwrap.wrap(" ".join(headline.split()), width=chars, break_long_words=False, break_on_hyphens=False))
    while headline_size > 12 and line_count(headline_size) * headline_size * float(hs.get("line_spacing", 1.12)) > available_height:
        headline_size -= 2
    if line_count(headline_size) * headline_size * float(hs.get("line_spacing", 1.12)) > available_height:
        # Short/landscape source frames have a shallower black header. Move a
        # long title upward before rejecting a layout that can still fit.
        title_y = min(title_y, round(header_height * 0.4))
        available_height = max(1, header_height - title_y - max(8, round(header_height * 0.02)))
    if line_count(headline_size) * headline_size * float(hs.get("line_spacing", 1.12)) > available_height:
        raise VideoRenderError("The selected headline is too long for this header height. Shorten the headline or increase the header boundary.")

    logo_name = branding.get("logo_asset_filename") or logo_settings.get("asset_filename")
    logo_path = resolve_asset(template_id, logo_name)
    badge_path = resolve_asset(template_id, branding.get("verified_badge_filename")) if branding.get("verified_badge_enabled", True) else None
    inputs: list[str] = ["-ss", f"{duration * 0.5:.3f}", "-i", str(source)] if preview else ["-i", str(source)]
    image_indexes: dict[str, int] = {}
    input_index = 1
    for label, path in (("logo", logo_path), ("badge", badge_path)):
        if path is not None:
            inputs.extend(["-stream_loop", "-1", "-framerate", "30", "-i", str(path)])
            image_indexes[label] = input_index
            input_index += 1
    background_index = input_index
    inputs.extend(["-f", "lavfi", "-i", f"color=c=black:s={width}x{height}:r=30:d={duration:.6f}"])

    filters = [
        f"[0:v]crop={width}:{height - header_height}:0:{header_height}[body]",
        f"[{background_index}:v][body]overlay=0:{header_height}:shortest=1[background]",
    ]
    current = "background"
    brand_x = max(0, round(width * float(branding.get("horizontal_margin_percent", 7.7)) / 100))
    brand_top = round(header_height * float(branding.get("vertical_position_percent", 35.6)) / 100)
    logo_size = max(24, round(header_height * float(branding.get("logo_size_percent", 16.67)) / 100))
    name_size = max(16, round(header_height * float(branding.get("name_font_size_percent", 5.45)) / 100))
    username_size = max(12, round(header_height * float(branding.get("username_font_size_percent", 4.1)) / 100))
    badge_size = max(16, round(header_height * float(branding.get("badge_size_percent", 5.45)) / 100))
    name_x = brand_x + logo_size + round(width * 0.0185)
    name_y = brand_top + round(logo_size * 0.255)
    if logo_path is not None:
        index = image_indexes["logo"]
        filters.append(f"[{index}:v]scale={logo_size}:{logo_size}:force_original_aspect_ratio=decrease,format=rgba,colorchannelmixer=aa={float(branding.get('logo_opacity', 1)):.3f}[brandlogo]")
        filters.append(f"[{current}][brandlogo]overlay={brand_x}:{brand_top}:eof_action=repeat:shortest=0[vlogo]")
        current = "vlogo"
    if name:
        name_file = text_dir / "brand-name.txt"
        name_file.write_text(name, encoding="utf-8")
        filters.append(f"[{current}]{_drawtext_at(name_file, name_font, x=name_x, y=name_y, size=name_size, color=str(branding.get('page_name_color', '#FFFFFF')))}[brandname]")
        current = "brandname"
    if username:
        username_file = text_dir / "brand-username.txt"
        username_file.write_text(username, encoding="utf-8")
        username_y = name_y + name_size + max(2, round(header_height * 0.012))
        filters.append(f"[{current}]{_drawtext_at(username_file, username_font, x=name_x, y=username_y, size=username_size, color=str(branding.get('username_color', '#AEB4BE')))}[branduser]")
        current = "branduser"
    if badge_path is not None:
        badge_x = round(width * float(branding.get("badge_x_percent", 43.8)) / 100)
        badge_y = name_y
        index = image_indexes["badge"]
        filters.append(f"[{index}:v]scale={badge_size}:{badge_size}:force_original_aspect_ratio=decrease,format=rgba[verifiedbadge]")
        filters.append(f"[{current}][verifiedbadge]overlay={badge_x}:{badge_y}:eof_action=repeat:shortest=0[vbadge]")
        current = "vbadge"

    ass_path = text_dir / "headline.ass"
    _write_headline_ass(
        ass_path,
        headline=headline,
        highlighted_phrase=highlighted_phrase,
        font_family=headline_font_family,
        font_size=headline_size,
        width=width,
        height=height,
        left_margin=left_margin,
        right_margin=right_margin,
        top_margin=title_y,
        line_spacing=float(hs.get("line_spacing", 1.12)),
        base_color=str(hs.get("color", "#FFFFFF")),
        highlight_color=str(hs.get("highlight_color", "#00D5FF")),
        letter_spacing=int(hs.get("letter_spacing", 0)),
    )
    filters.append(f"[{current}]ass=filename={_filter_path(ass_path)}:fontsdir={_filter_path(ass_path.parent)}[vout]")
    graph = ";".join(filters)
    command = [ffmpeg, "-hide_banner", "-loglevel", "error"]
    command.extend(inputs)
    command.extend(["-filter_complex", graph, "-map", "[vout]", "-progress", "pipe:1", "-nostats"])
    if not preview:
        command.extend(["-map", "0:a?", "-c:a", "aac", "-b:a", "192k"])
    if preview:
        command.extend(["-frames:v", "1", "-an", "-y", str(output)])
    else:
        quality = str(video_settings.get("quality", "high"))
        crf = {"high": "18", "balanced": "21", "small": "25"}.get(quality, "18")
        command.extend([
            "-c:v", "libx264", "-preset", "medium", "-crf", crf,
            "-fps_mode", "vfr", "-movflags", "+faststart", "-t", f"{duration:.6f}", "-y", str(output),
        ])
    return command


def _run_render(command: list[str], *, duration: float, progress: Callable[[float], None] | None = None) -> None:
    errors: list[str] = []
    try:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        assert process.stdout is not None

        def read_output() -> None:
            for line in process.stdout or []:
                line = line.strip()
                if line.startswith("out_time_ms=") and progress and duration > 0:
                    try:
                        value = int(line.partition("=")[2]) / 1_000_000
                        progress(min(99.0, max(0.0, value / duration * 100)))
                    except ValueError:
                        pass
                elif line and "=" not in line:
                    errors.append(line[-400:])
                    errors[:] = errors[-8:]

        reader = Thread(target=read_output, name="ffmpeg-progress-reader", daemon=True)
        reader.start()
        try:
            code = process.wait(timeout=RENDER_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired as exc:
            process.kill()
            process.wait()
            reader.join(timeout=2)
            raise VideoRenderError("FFmpeg render timed out. Try a smaller quality setting and retry.") from exc
        reader.join(timeout=2)
    except FileNotFoundError as exc:
        raise VideoRenderError("FFmpeg is not installed or is not available on PATH.") from exc
    if code != 0:
        detail = " ".join(errors)[-1000:]
        detail = re.sub(r"[A-Za-z]:\\[^\s']+", "[file]", detail)
        raise VideoRenderError(f"FFmpeg could not render this video: {detail or 'unsupported source or render settings.'}")


def render_video(
    *,
    source: Path,
    headline: str,
    template_id: str,
    headline_settings: dict,
    logo_settings: dict,
    username_settings: dict,
    video_settings: dict,
    branding_settings: dict | None = None,
    original_header_settings: dict | None = None,
    highlighted_phrase: str | None = None,
    output: Path | None = None,
    progress: Callable[[float], None] | None = None,
) -> Path:
    if not headline.strip():
        raise VideoRenderError("Select and save a headline before rendering.")
    info = probe_video(source)
    EDITED_DIR.mkdir(parents=True, exist_ok=True)
    output = output or (EDITED_DIR / f"reel-{uuid4().hex}.mp4")
    text_dir = Path(tempfile.mkdtemp(prefix="reel-edit-text-", dir=DATA_DIR))
    try:
        command = _render_command(
            source=source, output=output, template_id=template_id, headline=headline,
            highlighted_phrase=highlighted_phrase,
            branding_settings=branding_settings or {},
            original_header_settings=original_header_settings or {},
            headline_settings=headline_settings, logo_settings=logo_settings,
            username_settings=username_settings, video_settings=video_settings,
            duration=info.duration, width=info.width, height=info.height,
            text_dir=text_dir, preview=False,
        )
        _run_render(command, duration=info.duration, progress=progress)
        if not output.is_file() or output.stat().st_size <= 0:
            raise VideoRenderError("FFmpeg finished without producing a valid edited video.")
        return output
    except Exception:
        if output.exists():
            output.unlink(missing_ok=True)
        raise
    finally:
        shutil.rmtree(text_dir, ignore_errors=True)


def render_preview(
    *,
    source: Path,
    headline: str,
    template_id: str,
    headline_settings: dict,
    logo_settings: dict,
    username_settings: dict,
    video_settings: dict,
    branding_settings: dict | None = None,
    original_header_settings: dict | None = None,
    highlighted_phrase: str | None = None,
) -> Path:
    if not headline.strip():
        raise VideoRenderError("Select a headline before previewing the template.")
    info = probe_video(source)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    output = PREVIEW_DIR / f"preview-{uuid4().hex}.png"
    text_dir = Path(tempfile.mkdtemp(prefix="reel-preview-text-", dir=DATA_DIR))
    try:
        command = _render_command(
            source=source, output=output, template_id=template_id, headline=headline,
            highlighted_phrase=highlighted_phrase,
            branding_settings=branding_settings or {},
            original_header_settings=original_header_settings or {},
            headline_settings=headline_settings, logo_settings=logo_settings,
            username_settings=username_settings, video_settings=video_settings,
            duration=info.duration, width=info.width, height=info.height,
            text_dir=text_dir, preview=True,
        )
        _run_render(command, duration=max(info.duration, 1))
        if not output.is_file() or output.stat().st_size <= 0:
            raise VideoRenderError("FFmpeg could not create the template preview.")
        return output
    except Exception:
        output.unlink(missing_ok=True)
        raise
    finally:
        shutil.rmtree(text_dir, ignore_errors=True)
