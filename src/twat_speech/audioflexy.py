"""Speech verbs run by vexy-audioflexy and vexy-speakup through twat_audio.

Each verb runs one audioflexy adapter (`vafx tools run ... TOOL ...`); `tool`
names it and extra keyword options become `--name=value` flags for it. Used by
the `twat-speech` CLI and the package API. A non-zero exit is returned in
`.returncode`, not raised.
"""
# this_file: src/twat_speech/audioflexy.py

from __future__ import annotations

import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

ASR_TOOL = "asr-whispercpp"
TTS_TOOL = "tts-kokoro-fp16-onnx"
DIARIZE_TOOL = "diarize-native"
# Set by the functions themselves; accepting them as options would skip the overwrite check.
RESERVED = frozenset({"force", "output", "text_out"})


def transcribe(
    audio_path: str | Path,
    *,
    tool: str = ASR_TOOL,
    text_out: str | Path | None = None,
    preprocess: bool = False,
    overwrite: bool = False,
    **options: object,
) -> subprocess.CompletedProcess[str]:
    """Write a transcript (default: `audio_path` with `.txt`) with an ASR adapter.

    `preprocess` feeds the adapter a temporary 16 kHz copy made by twat_audio.
    """
    audio = Path(audio_path)
    output = Path(text_out) if text_out else audio.with_suffix(".txt")
    flags = _flags(options, output, audio, overwrite=overwrite)
    with _input(audio, preprocess=preprocess) as source:
        return _run(["asr", tool, "transcribe", str(source), f"--text_out={output}", *flags])


def translate(
    audio_path: str | Path,
    *,
    tool: str = ASR_TOOL,
    text_out: str | Path | None = None,
    overwrite: bool = False,
    **options: object,
) -> subprocess.CompletedProcess[str]:
    """Write a translation (default: `NAME.translation.txt`) with an ASR adapter.

    The default adapter translates to English with Whisper. For another adapter
    pass its own options, e.g. `tool="asr-indexecho", target="es"`.
    """
    audio = Path(audio_path)
    output = Path(text_out) if text_out else audio.with_name(f"{audio.stem}.translation.txt")
    if tool == ASR_TOOL:
        options = {"translate": True, **options}
    flags = _flags(options, output, audio, overwrite=overwrite)
    return _run(["asr", tool, "transcribe", str(audio), f"--text_out={output}", *flags])


def synthesize(
    text: str,
    output_path: str | Path | None = None,
    *,
    tool: str = TTS_TOOL,
    overwrite: bool = False,
    **options: object,
) -> subprocess.CompletedProcess[str]:
    """Speak `text` into `output_path` (default: `speech.wav`) with a TTS adapter."""
    output = Path(output_path or "speech.wav")
    flags = _flags(options, output, None, overwrite=overwrite)
    return _run(["tts", tool, "say", f"--text={text}", f"--output={output}", *flags])


def diarize(
    audio_path: str | Path,
    output_dir: str | Path | None = None,
    *,
    tool: str = DIARIZE_TOOL,
    overwrite: bool = False,
    **options: object,
) -> subprocess.CompletedProcess[str]:
    """Write speaker turns into `output_dir` (default: `NAME-speakers`).

    The adapter deletes its destination, so it gets a fresh temporary one; its
    files are then moved into `output_dir`. Nothing else there is removed, and
    `overwrite=True` replaces only files with the same names.
    """
    audio = Path(audio_path)
    output = Path(output_dir) if output_dir else audio.with_name(f"{audio.stem}-speakers")
    if output.exists() and not output.is_dir():
        msg = f"Output is not a directory: {output}"
        raise FileExistsError(msg)
    # Every adapter writes report.json, so a repeated run is refused before the work.
    flags = _flags(options, output / "report.json", audio, overwrite=overwrite)
    parent = output.resolve().parent
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".twat-speech-", dir=parent) as folder:
        results = Path(folder) / "results"
        done = _run(["asr", tool, "run", str(audio), str(results), *[f for f in flags if f != "--force"]])
        if done.returncode == 0:
            _move(results, output, audio, overwrite=overwrite)
    return done


def restore(input_path: str | Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run `vexy-speakup run INPUT_PATH [ARGS...]` through twat_audio (macOS)."""
    from twat_audio.vexy import run_speakup  # noqa: PLC0415

    return run_speakup([str(input_path), *args])


def _move(results: Path, output: Path, audio: Path, *, overwrite: bool) -> None:
    """Move the files of `results` into `output`; check every target before the first move."""
    moves = [(f, output / f.relative_to(results)) for f in sorted(results.rglob("*")) if not f.is_dir()]
    if not moves:
        msg = "The diarization adapter succeeded but wrote no files"
        raise RuntimeError(msg)
    for _, target in moves:
        blocked = target.is_dir() or any(p.is_file() for p in target.parents)
        if blocked or (target.exists() and not overwrite) or target.resolve() == audio.resolve():
            msg = f"Will not replace {target}; results discarded"
            raise FileExistsError(msg)
    for source, target in moves:
        target.parent.mkdir(parents=True, exist_ok=True)
        source.replace(target)


def _flags(options: dict[str, object], output: Path, source: Path | None, *, overwrite: bool) -> list[str]:
    """Check that `output` may be written and render the adapter's flags."""
    if reserved := sorted(RESERVED & options.keys()):
        msg = f"Do not pass {', '.join(reserved)}; use the output argument and overwrite=True"
        raise ValueError(msg)
    if source and output.resolve() == source.resolve():
        msg = f"Output would replace the input: {output}"
        raise ValueError(msg)
    if output.exists() and not overwrite:
        msg = f"Output exists: {output} (pass overwrite=True to replace it)"
        raise FileExistsError(msg)
    flags = [f"--{name}={value}" for name, value in options.items()]
    return [*flags, "--force"] if overwrite else flags


@contextmanager
def _input(audio: Path, *, preprocess: bool) -> Iterator[Path]:
    """Yield `audio`, or a 16 kHz copy that is removed on exit."""
    if not preprocess:
        yield audio
        return
    from twat_audio import AudioProcessConfig, resample_audio  # noqa: PLC0415

    with tempfile.TemporaryDirectory(prefix="twat-speech-") as folder:
        prepared = Path(folder) / f"{audio.stem}.wav"
        resample_audio(AudioProcessConfig(audio, prepared, target_samplerate=16000.0))
        yield prepared


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    from twat_audio import run_audioflexy  # noqa: PLC0415

    return run_audioflexy(["tools", "run", *args])
