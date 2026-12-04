import pytest

from backend.app.models import Reel
from backend.app.services.caption_generator import MAX_CAPTION_LENGTH, generate_caption_draft


def reel(**updates) -> Reel:
    values = {
        "id": "caption-test",
        "original_url": "https://www.instagram.com/reel/caption-test/",
        "platform": "Instagram",
        "analysis_status": "Analysis Completed",
        "video_summary": "A close look at a robotic arm placing components on a circuit board.",
        "main_subject": "robotic assembly",
        "key_observations": ["The arm places components with precise movements."],
        "selected_headline": "How robots place tiny components with precision",
        "recommended_headline": None,
    }
    values.update(updates)
    return Reel(**values)


def test_caption_uses_saved_analysis_headline_and_natural_follow_cta():
    draft = generate_caption_draft(reel())
    assert draft["source"] == "analysis"
    assert "How robots place tiny components with precision" in draft["caption"]
    assert "robotic arm placing components" in draft["caption"]
    assert "precise movements" in draft["caption"]
    assert "Follow @airoboticworld for more on robotic assembly." in draft["caption"]


def test_caption_falls_back_to_headline_when_analysis_failed():
    draft = generate_caption_draft(reel(
        analysis_status="Analysis Failed",
        video_summary="This partial description must not be treated as verified analysis.",
        key_observations=["Partial, unverified detail"],
    ))
    assert draft["source"] == "headline_fallback"
    assert "How robots place tiny components with precision" in draft["caption"]
    assert "What detail stood out to you most?" in draft["caption"]
    assert "Follow @airoboticworld for more stories like this." in draft["caption"]
    assert "unverified" not in draft["caption"]


def test_caption_keeps_follow_cta_within_meta_caption_limit():
    draft = generate_caption_draft(reel(
        video_summary="A detailed observation. " * 200,
        key_observations=["Another detailed observation. " * 100],
    ))
    assert len(draft["caption"]) <= MAX_CAPTION_LENGTH
    assert "Follow @airoboticworld" in draft["caption"]


def test_caption_requires_a_saved_headline():
    with pytest.raises(ValueError, match="headline"):
        generate_caption_draft(reel(selected_headline=None, recommended_headline=None))
