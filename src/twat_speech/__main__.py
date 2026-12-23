# this_file: src/twat_speech/__main__.py
"""Fire CLI entry point for twat-speech."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import NoReturn, TypeVar

import fire  # type: ignore[import-untyped]

# Fire adds parser metadata without changing the decorated function's signature.
_F = TypeVar("_F")
_parse: Callable[..., Callable[[_F], _F]] = fire.decorators.SetParseFns


def _parse_bool(value: str) -> bool:
    """Parse Fire boolean values without accepting truthy strings."""
    match value.casefold():
        case "true":
            return True
        case "false":
            return False
        case _:
            msg = f"Expected true or false, got {value!r}"
            raise ValueError(msg)


def _exit_with(run: Callable[[], subprocess.CompletedProcess[str]]) -> NoReturn:
    """Exit with the child's status; a signal becomes 128 + its number."""
    try:
        code = run().returncode
    except (OSError, RuntimeError, ValueError) as exc:
        sys.exit(str(exc))
    sys.exit(128 - code if code < 0 else code)


def _version() -> str:
    """Print the installed twat-speech version."""
    from twat_speech.__version__ import __version__  # noqa: PLC0415

    return __version__


@_parse(audio_path=str, tool=str, text_out=str, preprocess=_parse_bool, overwrite=_parse_bool)
def _transcribe(
    audio_path: str,
    *,
    tool: str | None = None,
    text_out: str | None = None,
    preprocess: bool = False,
    overwrite: bool = False,
    **options: object,
) -> None:
    """Transcribe an audio file to a text file; extra flags go to the adapter."""
    from twat_speech import audioflexy  # noqa: PLC0415

    _exit_with(
        lambda: audioflexy.transcribe(
            str(audio_path),
            tool=tool or audioflexy.ASR_TOOL,
            text_out=text_out,
            preprocess=preprocess,
            overwrite=overwrite,
            **options,
        )
    )


@_parse(audio_path=str, tool=str, text_out=str, overwrite=_parse_bool)
def _translate(
    audio_path: str,
    *,
    tool: str | None = None,
    text_out: str | None = None,
    overwrite: bool = False,
    **options: object,
) -> None:
    """Translate speech to a text file (English by default); extra flags go to the adapter."""
    from twat_speech import audioflexy  # noqa: PLC0415

    _exit_with(
        lambda: audioflexy.translate(
            str(audio_path),
            tool=tool or audioflexy.ASR_TOOL,
            text_out=text_out,
            overwrite=overwrite,
            **options,
        )
    )


@_parse(text=str, output_path=str, tool=str, overwrite=_parse_bool)
def _tts(
    text: str,
    output_path: str | None = None,
    *,
    tool: str | None = None,
    overwrite: bool = False,
    **options: object,
) -> None:
    """Synthesize text to speech (TTS); extra flags go to the adapter."""
    from twat_speech import audioflexy  # noqa: PLC0415

    _exit_with(
        lambda: audioflexy.synthesize(
            str(text), output_path, tool=tool or audioflexy.TTS_TOOL, overwrite=overwrite, **options
        )
    )


@_parse(audio_path=str, output_dir=str, tool=str, overwrite=_parse_bool)
def _diarize(
    audio_path: str,
    output_dir: str | None = None,
    *,
    tool: str | None = None,
    overwrite: bool = False,
    **options: object,
) -> None:
    """Find who speaks when; --overwrite replaces only result files of the same name."""
    from twat_speech import audioflexy  # noqa: PLC0415

    _exit_with(
        lambda: audioflexy.diarize(
            str(audio_path), output_dir, tool=tool or audioflexy.DIARIZE_TOOL, overwrite=overwrite, **options
        )
    )


def _restore(input_path: str, *args: str) -> None:
    """Restore speech with `vexy-speakup run INPUT_PATH [ARGS...]` (macOS)."""
    from twat_speech import audioflexy  # noqa: PLC0415

    _exit_with(lambda: audioflexy.restore(input_path, *args))


@_parse(input_path=str, output_path=str, overwrite=_parse_bool)
def _repair_srt(input_path: str, output_path: str | None = None, *, overwrite: bool = False) -> object:
    """Repair and normalize an SRT subtitle file."""
    from twat_speech.audioflexy import _check_output  # noqa: PLC0415
    from twat_speech.twat_speech import repair_subtitles  # noqa: PLC0415

    source = Path(input_path)
    repaired = repair_subtitles(source.read_text(encoding="utf-8"))
    if not output_path:
        return repaired
    output = Path(output_path)
    try:
        _check_output(output, source, overwrite=overwrite)
        with output.open("w" if overwrite else "x", encoding="utf-8") as stream:
            stream.write(repaired)
    except (FileExistsError, ValueError) as exc:
        sys.exit(str(exc))
    return output_path


def _dub(
    media: str,
    srt: str,
    language: str = "en",
    audio_dir: str = "dub-audio",
) -> object:
    """Create a dubbing plan from media and SRT file."""
    from twat_speech.twat_speech import dub_plan  # noqa: PLC0415

    plan = dub_plan(media, Path(srt).read_text(encoding="utf-8"), language=language, audio_dir=audio_dir)
    return [
        {
            "index": seg.index,
            "start": seg.start,
            "end": seg.end,
            "audio_path": seg.audio_path,
            "text": seg.text,
        }
        for seg in plan.segments
    ]


def _subtitle_transcript(input_path: str) -> object:
    """Extract plain transcript text from an SRT file."""
    from twat_speech.twat_speech import subtitle_transcript  # noqa: PLC0415

    return subtitle_transcript(Path(input_path).read_text(encoding="utf-8"))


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


def _wants_forwarding(args: list[str]) -> bool:
    """True unless `args` is empty or asks for local help."""
    return bool(args) and args[0] not in ("--help", "-h")


def _fire(component: object, name: str) -> None:
    """Run Fire; a command that takes adapter flags would otherwise read --help as one."""
    args = sys.argv[1:]
    if "--" not in args and {"--help", "-h"} & set(args):
        args = [*(a for a in args if a not in ("--help", "-h")), "--", "--help"]
    try:
        fire.Fire(component, command=args, name=name)
    except ValueError as exc:
        sys.exit(str(exc))


def main() -> None:
    """Fire CLI dispatcher for twat-speech."""
    argv = sys.argv[1:]
    # Forwarded before Fire sees it, so that Fire cannot consume or retype child options.
    if argv[:1] == ["restore"] and _wants_forwarding(argv[1:]):
        _restore(*argv[1:])
    _fire(COMMANDS, "twat-speech")


def cmd_version() -> None:
    """Print the installed twat-speech version."""
    fire.Fire(_version, name="twat-speech-version")


def cmd_transcribe() -> None:
    """Transcribe an audio file to a text file."""
    _fire(_transcribe, "twat-speech-transcribe")


def cmd_translate() -> None:
    """Translate speech to a text file."""
    _fire(_translate, "twat-speech-translate")


def cmd_tts() -> None:
    """Synthesize text to speech (TTS)."""
    _fire(_tts, "twat-speech-tts")


def cmd_diarize() -> None:
    """Find who speaks when."""
    _fire(_diarize, "twat-speech-diarize")


def cmd_restore() -> None:
    """Restore speech with vexy-speakup."""
    args = sys.argv[1:]
    if _wants_forwarding(args):
        _restore(*args)
    fire.Fire(_restore, command=args, name="twat-speech-restore")


def cmd_repair_srt() -> None:
    """Repair and normalize an SRT subtitle file."""
    _fire(_repair_srt, "twat-speech-repair-srt")


def cmd_dub() -> None:
    """Create a dubbing plan from media and SRT file."""
    fire.Fire(_dub, name="twat-speech-dub")


def cmd_subtitle_transcript() -> None:
    """Extract plain transcript text from an SRT file."""
    fire.Fire(_subtitle_transcript, name="twat-speech-subtitle-transcript")


if __name__ == "__main__":
    main()
