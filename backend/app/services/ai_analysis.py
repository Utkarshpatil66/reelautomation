import base64
import copy
import json
import logging
import os
from pathlib import Path
import shutil
import time
from urllib.parse import urlsplit

import httpx

from ..schemas import HeadlineOption, VideoAnalysisResult

DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"


def normalize_ollama_base_url(value: str | None) -> str:
    base_url = (value or DEFAULT_OLLAMA_BASE_URL).strip().rstrip("/")
    try:
        parsed = urlsplit(base_url)
        if parsed.hostname == "localhost" and parsed.port == 11434 and not parsed.username and not parsed.password:
            base_url = parsed._replace(netloc="127.0.0.1:11434").geturl().rstrip("/")
    except ValueError:
        pass
    return base_url


OLLAMA_BASE_URL = normalize_ollama_base_url(os.getenv("OLLAMA_BASE_URL"))
OLLAMA_VISION_MODEL = os.getenv("OLLAMA_VISION_MODEL", "llava")
OLLAMA_TIMEOUT_SECONDS = max(60, float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "1200")))
# Vision frames consume context as well as generated JSON. Keep output concise
# and reserve enough context/output for both headline options and analysis.
OLLAMA_NUM_CTX = max(4096, min(16384, int(os.getenv("OLLAMA_NUM_CTX", "12288"))))
OLLAMA_NUM_PREDICT = max(512, min(4096, int(os.getenv("OLLAMA_NUM_PREDICT", "3072"))))
logger = logging.getLogger("reelautomation.ai")


class AIAnalysisError(RuntimeError):
    def __init__(self, message: str, *, headline_options: list[HeadlineOption] | None = None):
        super().__init__(message)
        self.headline_options = headline_options or []


def ollama_status(*, client: httpx.Client | None = None) -> dict[str, object]:
    owns_client = client is None
    session = client or httpx.Client(timeout=5)
    try:
        try:
            response = session.get(f"{OLLAMA_BASE_URL}/api/tags")
            response.raise_for_status()
            payload = response.json()
            models = payload.get("models", []) if isinstance(payload, dict) else []
            names = [str(model.get("name", "")) for model in models if isinstance(model, dict)]
            available = any(name == OLLAMA_VISION_MODEL or name.startswith(f"{OLLAMA_VISION_MODEL}:") for name in names)
            return {
                "provider": "Ollama",
                "installed": shutil.which("ollama") is not None,
                "base_url": OLLAMA_BASE_URL,
                "model": OLLAMA_VISION_MODEL,
                "connected": True,
                "model_available": available,
                "error": None if available else f"Vision model '{OLLAMA_VISION_MODEL}' is not installed. Run `ollama pull {OLLAMA_VISION_MODEL}`.",
            }
        except (httpx.HTTPError, ValueError, AttributeError, TypeError) as exc:
            return {"provider": "Ollama", "installed": shutil.which("ollama") is not None, "base_url": OLLAMA_BASE_URL, "model": OLLAMA_VISION_MODEL, "connected": False, "model_available": False, "error": f"Cannot connect to Ollama at {OLLAMA_BASE_URL}: {exc}"}
    finally:
        if owns_client:
            session.close()


def _prompt() -> str:
    return """You are an evidence-grounded short-video analyst and headline writer. Inspect every supplied frame as samples of one video. Describe only what is visible; do not infer names, claims, events, or context not shown. Put uncertainty in uncertainties. Include the most interesting visible moment, important objects/details, main message/takeaway, and likely audience only when reasonably inferable in key_observations. Keep summary and descriptions to one short sentence, with no more than three key observations and three uncertainties.

Write exactly two distinct, specific headlines based on the frames. Use the headline_options object with these EXACT two keys, once each: curiosity and informational. Put the headline text and reason under the matching key. Never repeat a key or use a different style label. Keep each headline about 5–12 words, avoid misleading clickbait and unsupported claims, and avoid generic phrases. Return only JSON matching the supplied schema. The recommended_headline must exactly equal one headline text."""


def _ollama_response_schema() -> dict[str, object]:
    """Use named style slots so models cannot repeat or omit a headline style."""
    schema = copy.deepcopy(VideoAnalysisResult.model_json_schema())
    definitions = schema.get("$defs", {})
    option_schema = copy.deepcopy(definitions.get("HeadlineOption", {}))
    properties = schema.get("properties", {})
    headline_options = properties.get("headline_options", {})
    if not isinstance(option_schema, dict) or not isinstance(headline_options, dict):
        return schema
    if isinstance(properties, dict):
        for field in ("key_observations", "uncertainties"):
            array_schema = properties.get(field)
            if isinstance(array_schema, dict):
                array_schema["maxItems"] = 3
    option_properties = option_schema.get("properties")
    if isinstance(option_properties, dict):
        option_properties.pop("style", None)
    required = option_schema.get("required")
    if isinstance(required, list):
        option_schema["required"] = [field for field in required if field != "style"]
    headline_options.clear()
    headline_options.update({
        "type": "object",
        "properties": {style: option_schema for style in ("curiosity", "informational")},
        "required": ["curiosity", "informational"],
        "additionalProperties": False,
    })
    return schema


def _normalize_ollama_payload(payload: object) -> object:
    """Convert named provider slots to the stable API/database array shape."""
    if not isinstance(payload, dict):
        return payload
    options = payload.get("headline_options")
    styles = ("curiosity", "informational")
    normalized = dict(payload)
    if isinstance(options, dict):
        normalized["headline_options"] = [
            {**options[style], "style": style}
            for style in styles
            if isinstance(options.get(style), dict)
        ]
    normalized_options = normalized.get("headline_options")
    if isinstance(normalized_options, list) and normalized_options:
        valid_texts = [
            option.get("text", "").strip()
            for option in normalized_options
            if isinstance(option, dict) and isinstance(option.get("text"), str)
        ]
        recommendation = normalized.get("recommended_headline")
        exact_match = next(
            (text for text in valid_texts if isinstance(recommendation, str) and text.casefold() == recommendation.strip().casefold()),
            None,
        )
        if exact_match is not None:
            normalized["recommended_headline"] = exact_match
        elif valid_texts:
            # Local vision models often paraphrase the recommendation instead
            # of copying it verbatim. Keep the analysis usable by selecting a
            # generated option that is guaranteed to exist.
            normalized["recommended_headline"] = valid_texts[0]
            normalized["recommendation_reason"] = "Selected from the generated options because the model recommendation did not exactly match either headline."
    return normalized


def _extract_usable_headlines(payload: object) -> list[HeadlineOption]:
    """Keep headline text a model produced even when the full analysis fails validation."""
    if not isinstance(payload, dict):
        return []
    options = payload.get("headline_options")
    entries: list[tuple[str | None, object]] = []
    if isinstance(options, dict):
        entries.extend((str(style), value) for style, value in options.items())
    elif isinstance(options, list):
        entries.extend((None, value) for value in options)

    if not entries and isinstance(payload.get("recommended_headline"), str):
        entries.append(("curiosity", {"text": payload["recommended_headline"], "reason": "Headline recovered from the AI response; the rest of the analysis did not validate."}))

    allowed = ("curiosity", "informational", "bold", "educational", "emotional")
    used_styles: set[str] = set()
    used_texts: set[str] = set()
    recovered: list[HeadlineOption] = []
    for source_style, raw in entries:
        if not isinstance(raw, dict) or not isinstance(raw.get("text"), str):
            continue
        text = raw["text"].strip()[:180]
        if len(text) < 3 or text.casefold() in used_texts:
            continue
        style = raw.get("style") if isinstance(raw.get("style"), str) else source_style
        if style not in allowed or style in used_styles:
            style = next((candidate for candidate in ("curiosity", "informational") if candidate not in used_styles), "bold")
        reason = raw.get("reason")
        if not isinstance(reason, str) or len(reason.strip()) < 3:
            reason = "Recovered from the AI response; review this suggestion before using it."
        try:
            option = HeadlineOption.model_validate({"text": text, "style": style, "reason": reason.strip()[:500]})
        except (TypeError, ValueError):
            continue
        recovered.append(option)
        used_styles.add(option.style)
        used_texts.add(text.casefold())
        if len(recovered) == 2:
            break
    return recovered


def analyze_frames(frames: list[Path], *, client: httpx.Client | None = None, attempts: int = 2) -> VideoAnalysisResult:
    if not frames:
        raise AIAnalysisError("No video frames were available for analysis.")
    status = ollama_status(client=client)
    if not status["connected"]:
        raise AIAnalysisError(str(status["error"]))
    if not status["model_available"]:
        raise AIAnalysisError(str(status["error"]))
    images = [base64.b64encode(frame.read_bytes()).decode("ascii") for frame in frames]
    owns_client = client is None
    session = client or httpx.Client(timeout=httpx.Timeout(OLLAMA_TIMEOUT_SECONDS, connect=15))
    last_error = "The model returned invalid analysis JSON."
    last_headline_options: list[HeadlineOption] = []
    repair_context = ""
    try:
        for attempt in range(max(1, min(attempts, 2))):
            payload = None
            parsed: object | None = None
            started = time.monotonic()
            try:
                logger.info(
                    "Ollama analysis request started model=%s frame_count=%s timeout_seconds=%s attempt=%s",
                    OLLAMA_VISION_MODEL, len(images), OLLAMA_TIMEOUT_SECONDS, attempt + 1,
                )
                response = session.post(
                    f"{OLLAMA_BASE_URL}/api/generate",
                    json={
                        "model": OLLAMA_VISION_MODEL,
                        "prompt": _prompt() + repair_context,
                        "images": images,
                        "stream": False,
                        "format": _ollama_response_schema(),
                        # Ask for concise descriptions so the model reliably
                        # finishes the entire schema instead of cutting JSON.
                        "options": {
                            "temperature": 0.15,
                            "num_ctx": OLLAMA_NUM_CTX if attempt == 0 else min(16384, OLLAMA_NUM_CTX + 4096),
                            "num_predict": OLLAMA_NUM_PREDICT if attempt == 0 else min(4096, OLLAMA_NUM_PREDICT + 1024),
                        },
                    },
                )
                if response.status_code == 404:
                    raise AIAnalysisError(f"Ollama model '{OLLAMA_VISION_MODEL}' is unavailable. Run `ollama pull {OLLAMA_VISION_MODEL}`.")
                response.raise_for_status()
                payload = response.json()
                output = payload.get("response") if isinstance(payload, dict) else None
                parsed = json.loads(output) if isinstance(output, str) else output
                result = VideoAnalysisResult.model_validate(_normalize_ollama_payload(parsed))
                logger.info("Ollama analysis request completed model=%s elapsed_seconds=%.1f", OLLAMA_VISION_MODEL, time.monotonic() - started)
                return result
            except AIAnalysisError:
                raise
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                logger.warning("Ollama analysis request timed out model=%s elapsed_seconds=%.1f", OLLAMA_VISION_MODEL, time.monotonic() - started)
                raise AIAnalysisError(f"Ollama request failed or timed out: {exc}") from exc
            except (httpx.HTTPError, json.JSONDecodeError, TypeError, ValueError) as exc:
                recovered = _extract_usable_headlines(parsed)
                if recovered:
                    last_headline_options = recovered
                done_reason = payload.get("done_reason") if isinstance(payload, dict) else None
                reason = f"; Ollama stopped because {done_reason}" if done_reason else ""
                last_error = f"Ollama returned invalid analysis JSON{reason}: {exc}"
                repair_context = (
                    "\nYour previous JSON was truncated or failed validation. Correct the issue and return the COMPLETE JSON object only. "
                    "Keep each field and reason to one short sentence. Include no more than 3 observations and 3 uncertainties. "
                    "For headline_options return an object with exactly these two keys: curiosity and informational. "
                    "Each key must contain an object with text and reason. Do not add a third option or repeat a style. "
                    f"Validation detail: {str(exc)[:700]}"
                )
        raise AIAnalysisError(last_error, headline_options=last_headline_options)
    finally:
        if owns_client:
            session.close()
