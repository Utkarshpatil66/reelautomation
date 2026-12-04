import json
from pathlib import Path

import httpx
import pytest

from backend.app.schemas import VideoAnalysisResult
from backend.app.services.ai_analysis import AIAnalysisError, analyze_frames, normalize_ollama_base_url, ollama_status


def valid_result() -> dict:
    headlines = [
        {"text": "Why the baker folds this dough twice", "style": "curiosity", "reason": "Points to the visible repeated fold."},
        {"text": "A quick look at shaping sourdough", "style": "informational", "reason": "Names the visible preparation step."},
    ]
    return {
        "video_summary": "Hands fold dough on a floured counter.",
        "main_subject": "Dough being shaped by hands",
        "main_activity": "Folding and shaping dough",
        "visual_setting": "A kitchen work surface",
        "mood": "Calm and focused",
        "key_observations": ["The surface is dusted with flour", "The dough is folded more than once"],
        "uncertainties": ["The exact type of bread is not visible"],
        "headline_options": headlines,
        "recommended_headline": headlines[0]["text"],
        "recommendation_reason": "It points to the repeated fold visible in the frames.",
    }


def ollama_result() -> dict:
    result = valid_result()
    return {
        **{key: value for key, value in result.items() if key != "headline_options"},
        "headline_options": {
            option["style"]: {"text": option["text"], "reason": option["reason"]}
            for option in result["headline_options"]
        },
    }


def test_successful_ollama_vision_response_is_validated(tmp_path: Path):
    frame = tmp_path / "frame.jpg"
    frame.write_bytes(b"fake-image")

    def handler(request: httpx.Request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "llava:latest"}]})
        if request.url.path == "/api/generate":
            body = json.loads(request.content)
            assert body["images"]
            assert body["format"]["properties"]["headline_options"]["type"] == "object"
            assert body["format"]["properties"]["headline_options"]["required"] == ["curiosity", "informational"]
            return httpx.Response(200, json={"response": json.dumps(ollama_result())})
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = analyze_frames([frame], client=client)
    assert isinstance(result, VideoAnalysisResult)
    assert len(result.headline_options) == 2
    assert result.recommended_headline == result.headline_options[0].text


def test_invalid_model_json_gets_one_controlled_retry(tmp_path: Path):
    frame = tmp_path / "frame.jpg"
    frame.write_bytes(b"fake-image")
    generation_calls = 0

    def handler(request: httpx.Request):
        nonlocal generation_calls
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "llava:latest"}]})
        generation_calls += 1
        text = "{invalid" if generation_calls == 1 else json.dumps(ollama_result())
        return httpx.Response(200, json={"response": text})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = analyze_frames([frame], client=client)
    assert len(result.headline_options) == 2
    assert generation_calls == 2


def test_duplicate_headline_styles_get_retried_and_normalized(tmp_path: Path):
    frame = tmp_path / "frame.jpg"
    frame.write_bytes(b"fake-image")
    generation_calls = 0

    def named_result() -> dict:
        return ollama_result()

    def handler(request: httpx.Request):
        nonlocal generation_calls
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "llava:latest"}]})
        generation_calls += 1
        body = json.loads(request.content)
        if generation_calls == 1:
            malformed = valid_result()
            malformed["headline_options"][1]["style"] = "curiosity"
            return httpx.Response(200, json={"response": json.dumps(malformed), "done_reason": "stop"})
        assert "exactly these two keys" in body["prompt"]
        return httpx.Response(200, json={"response": json.dumps(named_result()), "done_reason": "stop"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = analyze_frames([frame], client=client)
    assert generation_calls == 2
    assert [option.style for option in result.headline_options] == ["curiosity", "informational"]


def test_mismatched_recommendation_is_reconciled_to_a_generated_option(tmp_path: Path):
    frame = tmp_path / "frame.jpg"
    frame.write_bytes(b"fake-image")
    response_payload = ollama_result()
    response_payload["recommended_headline"] = "A paraphrase that is not an option"

    def handler(request: httpx.Request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "llava:latest"}]})
        return httpx.Response(200, json={"response": json.dumps(response_payload), "done_reason": "stop"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = analyze_frames([frame], client=client)
    assert result.recommended_headline == result.headline_options[0].text
    assert "did not exactly match" in result.recommendation_reason


def test_truncated_model_output_gets_more_tokens_and_concise_retry(tmp_path: Path):
    frame = tmp_path / "frame.jpg"
    frame.write_bytes(b"fake-image")
    generation_calls = 0
    generation_options = []

    def handler(request: httpx.Request):
        nonlocal generation_calls
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "llava:latest"}]})
        generation_calls += 1
        body = json.loads(request.content)
        generation_options.append(body["options"])
        if generation_calls == 1:
            return httpx.Response(200, json={"response": '{"video_summary":"cut off', "done_reason": "length"})
        assert "COMPLETE JSON object" in body["prompt"]
        return httpx.Response(200, json={"response": json.dumps(ollama_result()), "done_reason": "stop"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = analyze_frames([frame], client=client)
    assert len(result.headline_options) == 2
    assert generation_options[0]["num_ctx"] >= 4096
    assert generation_options[1]["num_ctx"] > generation_options[0]["num_ctx"]
    assert generation_options[0]["num_predict"] >= 512
    assert generation_options[1]["num_predict"] > generation_options[0]["num_predict"]


def test_invalid_response_after_retry_fails_cleanly(tmp_path: Path):
    frame = tmp_path / "frame.jpg"
    frame.write_bytes(b"fake-image")

    def handler(request: httpx.Request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "llava:latest"}]})
        return httpx.Response(200, json={"response": "not json"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(AIAnalysisError, match="invalid analysis JSON"):
            analyze_frames([frame], client=client)


def test_validation_failure_keeps_usable_ai_headlines(tmp_path: Path):
    frame = tmp_path / "frame.jpg"
    frame.write_bytes(b"fake-image")
    invalid = valid_result()
    invalid["headline_options"][1]["style"] = "curiosity"

    def handler(request: httpx.Request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "llava:latest"}]})
        return httpx.Response(200, json={"response": json.dumps(invalid), "done_reason": "stop"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(AIAnalysisError, match="exactly two distinct headlines") as failure:
            analyze_frames([frame], client=client)
    assert [option.text for option in failure.value.headline_options] == [item["text"] for item in invalid["headline_options"]]


def test_ollama_timeout_is_reported_for_retry(tmp_path: Path):
    frame = tmp_path / "frame.jpg"
    frame.write_bytes(b"fake-image")

    def handler(request: httpx.Request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "llava:latest"}]})
        raise httpx.ReadTimeout("mock slow inference", request=request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(AIAnalysisError, match="timed out"):
            analyze_frames([frame], client=client)


def test_missing_model_and_unavailable_ollama_are_reported():
    missing = httpx.Client(transport=httpx.MockTransport(lambda _request: httpx.Response(200, json={"models": []})))
    try:
        status = ollama_status(client=missing)
        assert status["connected"] is True
        assert status["model_available"] is False
        with pytest.raises(AIAnalysisError, match="not installed"):
            analyze_frames([Path("unused")], client=missing)
    finally:
        missing.close()

    unavailable = httpx.Client(transport=httpx.MockTransport(lambda _request: httpx.Response(503)))
    try:
        assert ollama_status(client=unavailable)["connected"] is False
    finally:
        unavailable.close()


def test_ollama_url_defaults_to_ipv4_and_normalizes_localhost():
    assert normalize_ollama_base_url(None) == "http://127.0.0.1:11434"
    assert normalize_ollama_base_url("http://localhost:11434/") == "http://127.0.0.1:11434"
    assert normalize_ollama_base_url("http://ollama-server:11434/") == "http://ollama-server:11434"


def test_ollama_health_check_uses_ipv4_url(monkeypatch):
    from backend.app.services import ai_analysis

    monkeypatch.setattr(ai_analysis, "OLLAMA_BASE_URL", "http://127.0.0.1:11434")

    def handler(request: httpx.Request):
        assert request.url.host == "127.0.0.1"
        assert request.url.port == 11434
        return httpx.Response(200, json={"models": [{"name": "llava:latest"}]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        status = ollama_status(client=client)
    assert status["base_url"] == "http://127.0.0.1:11434"
    assert status["connected"] is True
