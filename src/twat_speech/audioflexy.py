"""Speech verbs run by vexy-audioflexy and vexy-speakup through twat_audio.

Each verb runs one audioflexy adapter (`vafx tools run ... TOOL ...`); `tool`
names it and extra keyword options become `--name=value` flags for it. Used by
the `twat-speech` CLI and the package API. A non-zero exit is returned in
`.returncode`, not raised.
"""
# this_file: src/twat_speech/audioflexy.py

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unicodedata
from collections.abc import Iterable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

from fire.parser import DefaultParseValue  # type: ignore[import-untyped]

from twat.common.files import atomic_output, check_output

ASR_TOOL = "asr-whispercpp"
TTS_TOOL = "tts-kokoro-fp16-onnx"
DIARIZE_TOOL = "diarize-native"
# Fire also accepts the first letter of an argument as its flag.
RESERVED = frozenset({"force", "output", "text_out", "f", "o"})


def _literal(value: str | Path) -> str:
    """Keep the adapter's Fire parser from changing speech or a checked path."""
    raw = str(value)
    try:
        return raw if DefaultParseValue(raw) == raw else repr(raw)
    except TypeError:  # Fire evaluates "{{}}" as a set containing an unhashable dict.
        return repr(raw)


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
    audio = audio.resolve()
    output, flags = _flags(options, output, audio, overwrite=overwrite)
    with _input(audio, preprocess=preprocess) as source:
        return _run(["asr", tool, "transcribe", _literal(source), f"--text_out={_literal(output)}", *flags])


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
    audio = audio.resolve()
    output, flags = _flags(options, output, audio, overwrite=overwrite)
    if tool == ASR_TOOL:
        if "translate" in options:
            msg = "The translate verb already sets --translate"
            raise ValueError(msg)
        flags.insert(0, "--translate=True")
    return _run(["asr", tool, "transcribe", _literal(audio), f"--text_out={_literal(output)}", *flags])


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
    output, flags = _flags(options, output, None, overwrite=overwrite)
    return _run(["tts", tool, "say", f"--text={_literal(text)}", f"--output={_literal(output)}", *flags])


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
    files are then moved into `output_dir`. Nothing else there is removed.
    Result paths must resolve to distinct files inside it, even with `overwrite=True`.
    """
    audio = Path(audio_path)
    output = Path(output_dir) if output_dir else audio.with_name(f"{audio.stem}-speakers")
    audio = audio.resolve()
    output = output.resolve()
    names = ("report.json", "native.json", "engine.log") if tool == DIARIZE_TOOL else ("report.json",)
    _check_targets(output, map(Path, names), audio, overwrite=overwrite)
    flags = _options(options, {"audio", "a"})
    parent = output.parent
    parent.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix=".twat-speech-", dir=parent))
    results = folder / "results"
    keep = False
    try:
        done = _run(["asr", tool, "run", _literal(audio), str(results), *flags])
        if done.returncode == 0:
            try:
                published = _move(results, output, audio, overwrite=overwrite)
            except (OSError, ValueError, RuntimeError, KeyboardInterrupt) as exc:
                keep = True
                recovery = f"Remaining results: {results}"
                if isinstance(exc, KeyboardInterrupt):
                    print(recovery, file=sys.stderr)
                if isinstance(exc, OSError) and len(exc.args) == 2:
                    exc.strerror = f"{exc.strerror}. {recovery}"
                else:
                    exc.args = (f"{exc}. {recovery}",)
                raise
            if not published:
                msg = "The diarization adapter succeeded but wrote no files"
                raise RuntimeError(msg)
        return done
    finally:
        if not keep:
            shutil.rmtree(folder)


def restore(input_path: str | Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run `vexy-speakup run INPUT_PATH [ARGS...]` through twat_audio (macOS)."""
    from twat_audio.vexy import run_speakup  # noqa: PLC0415

    return run_speakup([str(Path(input_path).resolve()), *args])


def _check_target(output: Path, relative: Path, audio: Path, *, overwrite: bool) -> Path:
    """Require a planned file to resolve inside the trusted output root."""
    for parent in reversed(relative.parents):
        directory = output / parent
        if (directory.exists() or directory.is_symlink()) and not directory.is_dir():
            msg = f"Output path component is not a directory: {directory}"
            raise FileExistsError(msg)
    target = output / relative
    resolved = target.resolve()
    if not resolved.is_relative_to(output):
        msg = f"Result resolves outside output directory: {target}"
        raise ValueError(msg)
    if target.exists() and not target.is_file():
        msg = f"Result is not a regular file: {target}"
        raise FileExistsError(msg)
    check_output(target, [audio], overwrite=overwrite)
    return resolved


def _check_targets(output: Path, paths: Iterable[Path], audio: Path, *, overwrite: bool) -> None:
    """Require every result name to have a distinct valid destination."""
    targets: set[str | tuple[int, int]] = set()
    for relative in paths:
        target = _check_target(output, relative, audio, overwrite=overwrite)
        keys: set[str | tuple[int, int]] = {unicodedata.normalize("NFC", str(target)).casefold()}
        with suppress(FileNotFoundError):
            info = target.stat()
            keys.add((info.st_dev, info.st_ino))
        if targets & keys:
            msg = f"Results resolve to the same output file: {target}"
            raise ValueError(msg)
        targets.update(keys)


def _staged_files(folder: Path) -> Iterator[Path]:
    """Use iterdir so a failed scan cannot silently omit results before cleanup."""
    for entry in sorted(folder.iterdir()):
        if entry.is_symlink():
            msg = f"Staged entry is a symlink: {entry}"
            raise ValueError(msg)
        if entry.is_dir():
            yield from _staged_files(entry)
        elif entry.is_file():
            yield entry
        else:
            msg = f"Invalid staged entry: {entry}"
            raise ValueError(msg)


def _move(results: Path, output: Path, audio: Path, *, overwrite: bool) -> bool:
    """Validate all targets before publication. Return False for empty results."""
    if results.is_symlink():
        msg = f"Staging directory is a symlink: {results}"
        raise ValueError(msg)
    paths = [source.relative_to(results) for source in _staged_files(results)] if results.is_dir() else []
    for relative in paths:
        check_output(results / relative, [audio], overwrite=True)
    _check_targets(output, paths, audio, overwrite=overwrite)
    for relative in paths:
        source, target = results / relative, output / relative
        # An earlier publication can replace a later result's parent with a link.
        _check_target(output, relative, audio, overwrite=overwrite)
        with atomic_output(target, inputs=[audio, source], overwrite=overwrite) as temp:
            shutil.copyfile(source, temp)
        source.unlink()
    return bool(paths)


def _options(options: dict[str, object], owned: set[str]) -> list[str]:
    """Reject Fire aliases for arguments already supplied by the wrapper."""
    reserved = RESERVED | owned
    for name in options:
        if name.startswith("-") or "=" in name or name.replace("-", "_") in reserved:
            msg = f"Do not pass adapter option {name!r} directly"
            raise ValueError(msg)
    return [f"--{name}={value}" for name, value in options.items()]


def _flags(options: dict[str, object], output: Path, source: Path | None, *, overwrite: bool) -> tuple[Path, list[str]]:
    """Check that `output` may be written and render the adapter's flags."""
    flags = _options(options, {"audio", "a", "t"} if source else {"text", "t"})
    output = output.parent.resolve() / output.name
    check_output(output, [source] if source else (), overwrite=overwrite)
    if overwrite is True:
        flags.append("--force")
    return output.resolve(), flags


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
