"""Build an editable publishing caption from saved Reel analysis and headlines."""
import re

from ..models import Reel

MAX_CAPTION_LENGTH = 2200


def _clean(value: str | None) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def _trim_to_limit(parts: list[str], limit: int = MAX_CAPTION_LENGTH) -> str:
    parts = [part for part in parts if part]
    caption = "\n\n".join(parts)
    if len(caption) <= limit:
        return caption
    call_to_action = parts[-1]
    prefix = "\n\n".join(parts[:-1])
    available = max(1, limit - len(call_to_action) - 3)
    if len(prefix) > available:
        prefix = f"{prefix[:available - 1].rsplit(' ', 1)[0].rstrip(' ,;:')}…"
    return f"{prefix}\n\n{call_to_action}"


def generate_caption_draft(reel: Reel) -> dict[str, str]:
    """Return a concise caption draft and identify whether analysis informed it.

    This intentionally reuses the already-saved local AI analysis. It does not
    make another model call, so Ollama outages do not block scheduling.
    """
    headline = _clean(reel.selected_headline or reel.recommended_headline)
    if not headline:
        raise ValueError("Select or save a reel headline before generating a caption.")

    analysis_available = reel.analysis_status == "Analysis Completed" and bool(_clean(reel.video_summary))
    if analysis_available:
        summary = _clean(reel.video_summary)
        observations = reel.key_observations or []
        detail = next(
            (
                _clean(item)
                for item in observations
                if isinstance(item, str)
                and _clean(item)
                and _clean(item).casefold() not in {headline.casefold(), summary.casefold()}
                and _clean(item).casefold() not in headline.casefold()
            ),
            "",
        )
        subject = _clean(reel.main_subject)
        call_to_action = f"Follow @airoboticworld for more on {subject.rstrip('.')}" + "." if subject else "Follow @airoboticworld for more insights like this."
        source = "analysis"
        body = [headline, summary, detail, call_to_action]
    else:
        body = [
            headline,
            "What detail stood out to you most?",
            "Follow @airoboticworld for more stories like this.",
        ]
        source = "headline_fallback"

    return {"caption": _trim_to_limit(body), "source": source}
