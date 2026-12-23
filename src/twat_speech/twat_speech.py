"""Speech-domain API: transcription, subtitles, synthesis, and dubbing plans."""
# this_file: src/twat_speech/twat_speech.py

from __future__ import annotations

from pathlib import Path

from twat_speech.audioflexy import diarize, restore, synthesize, transcribe, translate
from twat_speech.dubbing import DubPlan, create_dub_plan
from twat_speech.subtitles import SubtitleCue, format_srt, parse_srt, repair_srt


def repair_subtitles(text: str) -> str:
    """Repair SRT text and return normalized SRT."""
    return repair_srt(text)


def subtitle_transcript(text: str) -> str:
    """Extract plain transcript text from SRT content."""
    return "\n".join(cue.text for cue in parse_srt(text) if cue.text)


def dub_plan(
    source_media: str | Path, subtitles: str, *, language: str = "en", audio_dir: str | Path = "dub-audio"
) -> DubPlan:
    """Create a provider-agnostic dubbing plan from media and SRT text."""
    return create_dub_plan(source_media, subtitles, language=language, audio_dir=audio_dir)


__all__ = [
    "DubPlan",
    "SubtitleCue",
    "diarize",
    "dub_plan",
    "format_srt",
    "parse_srt",
    "repair_subtitles",
    "restore",
    "subtitle_transcript",
    "synthesize",
    "transcribe",
    "translate",
]
