# this_file: src/twat_speech/__main__.py
"""CLI entry point for twat-speech."""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any, NoReturn

from twat.common.cli import run_cli
from twat.common.files import atomic_output

from twat_speech import audioflexy


def _exit_with(result: subprocess.CompletedProcess[str]) -> NoReturn:
    """Exit with the child's status. A signal becomes 128 + its number."""
    code = result.returncode
    sys.exit(128 - code if code < 0 else code)


def _version() -> str:
    """Print the installed twat-speech version."""
    from twat_speech.__version__ import __version__  # noqa: PLC0415

    return __version__


def _transcribe(
    audio_path: str,
    *,
    tool: str | None = None,
    text_out: str | None = None,
    preprocess: bool = False,
    overwrite: bool = False,
    **options: Any,
) -> None:
    """Transcribe an audio file to a text file; extra flags go to the adapter."""
    _exit_with(
        audioflexy.transcribe(
            audio_path,
            tool=tool or audioflexy.ASR_TOOL,
            text_out=text_out,
            preprocess=preprocess,
            overwrite=overwrite,
            **options,
        )
    )


def _translate(
    audio_path: str,
    *,
    tool: str | None = None,
    text_out: str | None = None,
    overwrite: bool = False,
    **options: Any,
) -> None:
    """Translate speech to a text file (English by default); extra flags go to the adapter."""
    _exit_with(
        audioflexy.translate(
            audio_path,
            tool=tool or audioflexy.ASR_TOOL,
            text_out=text_out,
            overwrite=overwrite,
            **options,
        )
    )


def _tts(
    text: str,
    output_path: str | None = None,
    *,
    tool: str | None = None,
    overwrite: bool = False,
    **options: Any,
) -> None:
    """Synthesize text to speech (TTS); extra flags go to the adapter."""
    _exit_with(
        audioflexy.synthesize(text, output_path, tool=tool or audioflexy.TTS_TOOL, overwrite=overwrite, **options)
    )


def _diarize(
    audio_path: str,
    output_dir: str | None = None,
    *,
    tool: str | None = None,
    overwrite: bool = False,
    **options: Any,
) -> None:
    """Find who speaks when; --overwrite replaces only result files of the same name."""
    _exit_with(
        audioflexy.diarize(audio_path, output_dir, tool=tool or audioflexy.DIARIZE_TOOL, overwrite=overwrite, **options)
    )


def _restore(input_path: str, *args: str) -> None:
    """Restore speech on macOS. Put Speakup arguments after --."""
    _exit_with(audioflexy.restore(input_path, *args))


def _repair_srt(input_path: str, output_path: str | None = None, *, overwrite: bool = False) -> str:
    """Repair and normalize an SRT subtitle file."""
    from twat_speech.twat_speech import repair_subtitles  # noqa: PLC0415

    source = Path(input_path).resolve()
    repaired = repair_subtitles(source.read_text(encoding="utf-8"))
    if not output_path:
        return repaired
    output = Path(output_path)
    output = output.parent.resolve() / output.name
    with atomic_output(output, inputs=[source], overwrite=overwrite) as temp:
        temp.write_text(repaired, encoding="utf-8")
    return str(output.resolve())


def _dub(
    media: str,
    srt: str,
    language: str = "en",
    audio_dir: str = "dub-audio",
) -> str:
    """Create a dubbing plan from media and SRT file."""
    from twat_speech.twat_speech import dub_plan  # noqa: PLC0415

    source = Path(media).resolve()
    subtitles = Path(srt).resolve()
    output = Path(audio_dir).resolve()
    plan = dub_plan(source, subtitles.read_text(encoding="utf-8"), language=language, audio_dir=output)
    return json.dumps([asdict(seg) for seg in plan.segments], default=str, ensure_ascii=False)


def _subtitle_transcript(input_path: str) -> str:
    """Extract plain transcript text from an SRT file."""
    from twat_speech.twat_speech import subtitle_transcript  # noqa: PLC0415

    return subtitle_transcript(Path(input_path).resolve().read_text(encoding="utf-8"))


COMMANDS: dict[str, object] = {
    "version": _version,
    "transcribe": _transcribe,
    "translate": _translate,
    "tts": _tts,
    "diarize": _diarize,
    "restore": _restore,
    "repair-srt": _repair_srt,
    "dub": _dub,
    "subtitle-transcript": _subtitle_transcript,
}


def main() -> None:
    """CLI dispatcher for twat-speech."""
    run_cli(COMMANDS, name="twat-speech")


def cmd_version() -> None:
    """Print the installed twat-speech version."""
    run_cli(_version, name="twat-speech-version")


def cmd_transcribe() -> None:
    """Transcribe an audio file to a text file."""
    run_cli(_transcribe, name="twat-speech-transcribe")


def cmd_translate() -> None:
    """Translate speech to a text file."""
    run_cli(_translate, name="twat-speech-translate")


def cmd_tts() -> None:
    """Synthesize text to speech (TTS)."""
    run_cli(_tts, name="twat-speech-tts")


def cmd_diarize() -> None:
    """Find who speaks when."""
    run_cli(_diarize, name="twat-speech-diarize")


def cmd_restore() -> None:
    """Restore speech with vexy-speakup."""
    run_cli(_restore, name="twat-speech-restore")


def cmd_repair_srt() -> None:
    """Repair and normalize an SRT subtitle file."""
    run_cli(_repair_srt, name="twat-speech-repair-srt")


def cmd_dub() -> None:
    """Create a dubbing plan from media and SRT file."""
    run_cli(_dub, name="twat-speech-dub")


def cmd_subtitle_transcript() -> None:
    """Extract plain transcript text from an SRT file."""
    run_cli(_subtitle_transcript, name="twat-speech-subtitle-transcript")


if __name__ == "__main__":
    main()
