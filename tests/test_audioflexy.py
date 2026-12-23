"""Verbs run through the real twat_audio against fake `vafx` and `vexy-speakup` executables."""
# this_file: tests/test_audioflexy.py

import json
import os
import subprocess
import sys
import wave
from pathlib import Path

import pytest

from twat_speech import diarize, restore, synthesize, transcribe, translate

# A shell wrapper, because a shebang cannot hold an interpreter path with spaces.
WRAPPER = '#!/bin/sh\nexec "{python}" "{fake}" {name} "$@"\n'
FAKE = """import json, os, sys
from pathlib import Path
name, args = sys.argv[1], sys.argv[2:]
source = [Path(a) for a in args if a.endswith(".wav") and not a.startswith("--")]
with open(os.environ["FAKE_LOG"], "a") as log:
    log.write(json.dumps([name, args, [p.exists() for p in source]]) + "\\n")
sys.exit(int(os.environ.get("FAKE_EXIT", "0")))
"""


@pytest.fixture
def calls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Put the fakes first on PATH, run in `tmp_path` and return the recorded calls."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = tmp_path / "fake.py"
    fake.write_text(FAKE)
    for name in ("vafx", "vexy-speakup"):
        script = bin_dir / name
        script.write_text(WRAPPER.format(python=sys.executable, fake=fake, name=name))
        script.chmod(0o755)
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_LOG", str(log))
    monkeypatch.chdir(tmp_path)
    return lambda: [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def argv(calls) -> list[str]:
    ((_, args, _),) = calls()
    return args


def _cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-m", "twat_speech", *args], capture_output=True, text=True, check=False)


def _wav(path: Path) -> Path:
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        stream.writeframes(b"\0\0" * 800)
    return path


@pytest.mark.parametrize(
    ("run", "expected"),
    [
        (lambda: transcribe("a.wav"), "asr asr-whispercpp transcribe a.wav --text_out=a.txt"),
        (
            lambda: transcribe("a.wav", tool="asr-funasr", text_out="o.txt", lang="pl"),
            "asr asr-funasr transcribe a.wav --text_out=o.txt --lang=pl",
        ),
        (
            lambda: translate("a.wav"),
            "asr asr-whispercpp transcribe a.wav --text_out=a.translation.txt --translate=True",
        ),
        (
            lambda: translate("a.wav", tool="asr-indexecho", target="es"),
            "asr asr-indexecho transcribe a.wav --text_out=a.translation.txt --target=es",
        ),
        (lambda: synthesize("-hi"), "tts tts-kokoro-fp16-onnx say --text=-hi --output=speech.wav"),
        (
            lambda: synthesize("hi", "o.wav", tool="tts-reverb-mlx", voice="angry_male"),
            "tts tts-reverb-mlx say --text=hi --output=o.wav --voice=angry_male",
        ),
        (lambda: diarize("a.wav"), "asr diarize-native run a.wav a-speakers"),
        (
            lambda: diarize("a.wav", "turns", tool="diarize-mlx", package="x"),
            "asr diarize-mlx run a.wav turns --package=x",
        ),
    ],
)
def test_verb_when_called_then_exact_argv(calls, run, expected: str) -> None:
    assert run().returncode == 0
    assert argv(calls) == ["tools", "run", *expected.split()]


@pytest.mark.parametrize(
    "run",
    [
        lambda: transcribe("a.wav"),
        lambda: translate("a.wav"),
        lambda: synthesize("hi"),
        lambda: diarize("a.wav"),
        lambda: restore("a.wav"),
    ],
)
def test_verb_when_child_fails_then_status_returned(calls, monkeypatch: pytest.MonkeyPatch, run) -> None:
    monkeypatch.setenv("FAKE_EXIT", "7")
    assert run().returncode == 7
    assert len(calls()) == 1


@pytest.mark.parametrize(
    ("run", "output"),
    [
        (lambda **kw: transcribe("a.wav", **kw), "a.txt"),
        (lambda **kw: translate("a.wav", **kw), "a.translation.txt"),
        (lambda **kw: synthesize("hi", **kw), "speech.wav"),
        (lambda **kw: diarize("a.wav", **kw), "a-speakers"),
    ],
)
def test_verb_when_output_exists_then_refused_unless_overwrite(calls, run, output: str) -> None:
    Path(output).write_text("keep")
    with pytest.raises(FileExistsError):
        run()
    assert calls() == []
    run(overwrite=True)
    assert argv(calls)[-1] == "--force"


def test_verb_when_reserved_option_or_output_is_input_then_value_error(calls) -> None:
    with pytest.raises(ValueError, match="force"):
        transcribe("a.wav", force=True)
    with pytest.raises(ValueError, match="replace the input"):
        transcribe("a.wav", text_out="a.wav", overwrite=True)
    assert calls() == []


def test_transcribe_when_preprocessed_twice_then_temporary_input_removed(calls, tmp_path: Path) -> None:
    source = _wav(tmp_path / "a.wav")
    for _ in range(2):
        assert transcribe(source, preprocess=True).returncode == 0
    for _, args, existed in calls():
        prepared = Path(args[5])
        assert existed == [True] and prepared != source and not prepared.exists()
        assert args[6] == f"--text_out={source.with_suffix('.txt')}"
    assert sorted(p.name for p in tmp_path.glob("*.wav")) == ["a.wav"]


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (("transcribe", "a.wav", "--lang=en"), "asr asr-whispercpp transcribe a.wav --text_out=a.txt --lang=en"),
        (("translate", "a.wav", "--tool=asr-x"), "asr asr-x transcribe a.wav --text_out=a.translation.txt"),
        (("tts", "123", "o.wav", "--speed=1.5"), "tts tts-kokoro-fp16-onnx say --text=123 --output=o.wav --speed=1.5"),
        (("diarize", "a.wav", "turns"), "asr diarize-native run a.wav turns"),
    ],
)
def test_cli_when_child_fails_then_exit_status_and_argv(
    calls, monkeypatch: pytest.MonkeyPatch, args: tuple[str, ...], expected: str
) -> None:
    monkeypatch.setenv("FAKE_EXIT", "5")
    assert _cli(*args).returncode == 5
    assert argv(calls) == ["tools", "run", *expected.split()]


def test_cli_restore_when_given_flags_then_forwarded_untouched(calls, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_EXIT", "3")
    flags = ["--target_lufs=-16", "--suffix", "1,2", "-o", "out.wav", "--help"]
    assert _cli("restore", "in.wav", *flags).returncode == 3
    ((name, args, _),) = calls()
    assert (name, args) == ("vexy-speakup", ["run", "in.wav", *flags])


def test_cli_when_output_exists_then_message_without_traceback(calls) -> None:
    Path("speech.wav").write_text("keep")
    result = _cli("tts", "hi")
    assert result.returncode == 1
    assert "overwrite" in result.stderr and "Traceback" not in result.stderr
    assert calls() == []


def test_cli_repair_srt_when_output_exists_then_kept_unless_overwrite(calls) -> None:
    Path("in.srt").write_text("1\n0:00:01.2 --> 0:00:02.3\nHi\n")
    Path("out.srt").write_text("keep")
    assert _cli("repair-srt", "in.srt", "out.srt").returncode == 1
    assert Path("out.srt").read_text() == "keep"
    assert _cli("repair-srt", "in.srt", "out.srt", "--overwrite").returncode == 0
    assert "00:00:01,200" in Path("out.srt").read_text()
