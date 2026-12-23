"""Verbs run through the real twat_audio against fake `vafx` and `vexy-speakup` executables."""
# this_file: tests/test_audioflexy.py

from __future__ import annotations

import os
import subprocess
import sys
import wave
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import twat_audio

from twat_speech import diarize, restore, synthesize, transcribe, translate

if TYPE_CHECKING:
    from conftest import Calls, Run


def argv(calls: Calls) -> list[str]:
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
        (lambda: transcribe("a.wav"), "asr asr-whispercpp transcribe {cwd}/a.wav --text_out={cwd}/a.txt"),
        (
            lambda: transcribe("fresh/../a.wav", tool="asr-funasr", text_out="fresh/../o.txt", lang="pl"),
            "asr asr-funasr transcribe {cwd}/a.wav --text_out={cwd}/o.txt --lang=pl",
        ),
        (
            lambda: translate("a.wav"),
            "asr asr-whispercpp transcribe {cwd}/a.wav --text_out={cwd}/a.translation.txt --translate=True",
        ),
        (
            lambda: translate("fresh/../a.wav", tool="asr-indexecho", target="es"),
            "asr asr-indexecho transcribe {cwd}/a.wav --text_out={cwd}/a.translation.txt --target=es",
        ),
        (lambda: synthesize("-hi"), "tts tts-kokoro-fp16-onnx say --text=-hi --output={cwd}/speech.wav"),
        (
            lambda: synthesize("hi", "fresh/../o.wav", tool="tts-reverb-mlx", voice="angry_male"),
            "tts tts-reverb-mlx say --text=hi --output={cwd}/o.wav --voice=angry_male",
        ),
    ],
)
def test_verb_when_called_then_exact_argv(calls: Calls, run: Run, expected: str) -> None:
    assert run().returncode == 0
    assert argv(calls) == [
        "tools",
        "run",
        *(arg.format(cwd=Path.cwd()).replace("/", os.sep) for arg in expected.split()),
    ]


@pytest.mark.parametrize(
    ("run", "expected"),
    [
        (transcribe, "interview.txt"),
        (translate, "interview.translation.txt"),
        (diarize, "interview-speakers"),
    ],
)
def test_default_output_uses_typed_symlink_path(calls: Calls, tmp_path: Path, run: Run, expected: str) -> None:
    actual = tmp_path / "archive/master.wav"
    actual.parent.mkdir()
    actual.write_bytes(b"audio")
    alias = tmp_path / "work/interview.wav"
    alias.parent.mkdir()
    alias.symlink_to(actual)

    assert run(alias).returncode == 0
    args = argv(calls)
    assert str(actual) in args
    output = alias.with_name(expected)
    if run is diarize:
        assert output.is_dir()
    else:
        assert f"--text_out={output}" in args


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
def test_verb_when_child_fails_then_status_returned(calls: Calls, monkeypatch: pytest.MonkeyPatch, run: Run) -> None:
    monkeypatch.setenv("FAKE_EXIT", "7")
    assert run().returncode == 7
    assert len(calls()) == 1


@pytest.mark.parametrize(
    ("run", "output"),
    [
        (lambda **kw: transcribe("a.wav", **kw), "a.txt"),
        (lambda **kw: translate("a.wav", **kw), "a.translation.txt"),
        (lambda **kw: synthesize("hi", **kw), "speech.wav"),
    ],
)
def test_verb_when_output_exists_then_refused_unless_overwrite(calls: Calls, run: Run, output: str) -> None:
    Path(output).write_text("keep")
    with pytest.raises(FileExistsError):
        run()
    assert calls() == []
    run(overwrite=True)
    assert argv(calls)[-1] == "--force"


@pytest.mark.parametrize(
    ("run", "expected"),
    [
        (lambda: diarize("a.wav"), ("diarize-native", "a-speakers", [])),
        (
            lambda: diarize("fresh/../a.wav", "fresh/../turns", tool="diarize-mlx", package="x"),
            ("diarize-mlx", "turns", ["--package=x"]),
        ),
    ],
)
def test_diarize_when_called_then_temporary_destination_beside_output(
    calls: Calls, tmp_path: Path, run: Run, expected: tuple[str, str, list[str]]
) -> None:
    tool, output, flags = expected
    assert run().returncode == 0
    args = argv(calls)
    assert args[:6] == ["tools", "run", "asr", tool, "run", str(Path.cwd() / "a.wav")]
    assert args[7:] == flags
    assert not Path("fresh").exists()
    destination = Path(args[6])
    assert destination.parent.parent == tmp_path.resolve() and not destination.parent.exists()
    assert sorted(p.name for p in Path(output).iterdir()) == ["engine.log", "native.json", "report.json"]


def _folder(**files: str) -> Path:
    folder = Path("turns")
    folder.mkdir()
    for name, text in files.items():
        (folder / name.replace("_", ".")).write_text(text)
    return folder


def _contents(folder: Path) -> dict[str, str]:
    return {p.name: p.read_text() for p in folder.iterdir()}


def _no_leftovers() -> bool:
    return not list(Path().glob(".twat-speech-*"))


def test_diarize_when_output_has_other_files_then_they_are_kept(calls: Calls) -> None:
    folder = _folder(notes_txt="mine")
    assert diarize("a.wav", folder).returncode == 0
    assert _contents(folder) == {"notes.txt": "mine", "native.json": "new", "report.json": "new", "engine.log": "new"}
    assert _no_leftovers()


@pytest.mark.parametrize("existing", ["report_json", "native_json", "engine_log"])
def test_diarize_when_result_name_exists_then_refused_and_untouched(calls: Calls, existing: str) -> None:
    folder = _folder(notes_txt="mine", **{existing: "old"})
    before = _contents(folder)
    with pytest.raises(FileExistsError):
        diarize("a.wav", folder)
    assert _contents(folder) == before and _no_leftovers()
    assert calls() == []


def test_diarize_when_overwrite_then_only_same_names_replaced(calls: Calls) -> None:
    folder = _folder(notes_txt="mine", report_json="old")
    assert diarize("a.wav", folder, overwrite=True).returncode == 0
    assert _contents(folder) == {"notes.txt": "mine", "native.json": "new", "report.json": "new", "engine.log": "new"}
    assert "--force" not in argv(calls) and _no_leftovers()


def test_diarize_when_adapter_fails_then_output_untouched(calls: Calls, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_EXIT", "7")
    folder = _folder(notes_txt="mine", report_json="old")
    assert diarize("a.wav", folder, overwrite=True).returncode == 7
    assert _contents(folder) == {"notes.txt": "mine", "report.json": "old"} and _no_leftovers()
    assert diarize("a.wav", "fresh").returncode == 7
    assert not Path("fresh").exists()


def test_diarize_when_result_name_is_a_directory_then_refused(calls: Calls) -> None:
    folder = _folder()
    (folder / "native.json").mkdir()
    (folder / "native.json" / "mine").write_text("mine")
    with pytest.raises(FileExistsError):
        diarize("a.wav", folder, overwrite=True)
    assert (folder / "native.json" / "mine").read_text() == "mine"
    assert not (folder / "report.json").exists() and _no_leftovers()


def test_verb_when_reserved_option_or_output_is_input_then_value_error(calls: Calls) -> None:
    with pytest.raises(ValueError, match="force"):
        transcribe("a.wav", force=True)
    with pytest.raises(ValueError, match="input"):
        transcribe("a.wav", text_out="a.wav", overwrite=True)
    assert calls() == []


def test_synthesize_when_output_is_dangling_symlink_then_refused(calls: Calls) -> None:
    Path("speech.wav").symlink_to("missing.wav")
    with pytest.raises(FileExistsError):
        synthesize("hi")
    assert calls() == []


def test_transcribe_when_preprocessed_twice_then_temporary_input_removed(calls: Calls, tmp_path: Path) -> None:
    source = _wav(tmp_path / "a.wav")
    original = source.read_bytes()
    for _ in range(2):
        assert transcribe(source, preprocess=True).returncode == 0
    for _, args, existed in calls():
        prepared = Path(args[5])
        assert existed == [True] and prepared != source and not prepared.exists()
        assert args[6] == f"--text_out={source.with_suffix('.txt')}"
    assert source.read_bytes() == original
    assert sorted(p.name for p in tmp_path.glob("*.wav")) == ["a.wav"]


def test_transcribe_when_resampling_fails_then_partial_copy_removed(
    calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _wav(Path("a.wav"))
    original = source.read_bytes()
    copies: list[Path] = []

    def fail(config: twat_audio.AudioProcessConfig) -> None:
        copies.append(Path(config.output_file))
        copies[0].write_bytes(b"partial")
        msg = "resampling failed"
        raise OSError(msg)

    monkeypatch.setattr(twat_audio, "resample_audio", fail)
    with pytest.raises(OSError, match="resampling failed"):
        transcribe(source, preprocess=True)
    assert calls() == [] and not copies[0].parent.exists()
    assert source.read_bytes() == original


def test_transcribe_when_child_fails_then_copy_removed(calls: Calls, monkeypatch: pytest.MonkeyPatch) -> None:
    source = _wav(Path("a.wav"))
    original = source.read_bytes()
    monkeypatch.setenv("FAKE_EXIT", "7")
    assert transcribe(source, preprocess=True).returncode == 7
    ((_, args, existed),) = calls()
    assert existed == [True] and not Path(args[5]).parent.exists()
    assert source.read_bytes() == original


@pytest.mark.parametrize("verb", [transcribe, translate])
@pytest.mark.parametrize("output", ["out.txt", "fresh/../out.txt"])
def test_transcript_when_output_hardlinks_input_then_refused(calls: Calls, verb: Run, output: str) -> None:
    source = _wav(Path("a.wav"))
    original = source.read_bytes()
    Path("out.txt").hardlink_to(source)
    with pytest.raises(ValueError, match="input"):
        verb(source, text_out=output, overwrite=True)
    assert calls() == [] and source.read_bytes() == original


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (
            ("transcribe", "a.wav", "--lang=en"),
            "asr asr-whispercpp transcribe {cwd}/a.wav --text_out={cwd}/a.txt --lang=en",
        ),
        (("translate", "a.wav", "--tool=asr-x"), "asr asr-x transcribe {cwd}/a.wav --text_out={cwd}/a.translation.txt"),
        (
            ("tts", "123", "o.wav", "--speed=1.5"),
            "tts tts-kokoro-fp16-onnx say --text='123' --output={cwd}/o.wav --speed=1.5",
        ),
    ],
)
def test_cli_when_child_fails_then_exit_status_and_argv(
    calls: Calls, monkeypatch: pytest.MonkeyPatch, args: tuple[str, ...], expected: str
) -> None:
    monkeypatch.setenv("FAKE_EXIT", "5")
    assert _cli(*args).returncode == 5
    assert argv(calls) == [
        "tools",
        "run",
        *(arg.format(cwd=Path.cwd()).replace("/", os.sep) for arg in expected.split()),
    ]


def test_cli_restore_when_given_flags_then_forwarded_untouched(calls: Calls, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_EXIT", "3")
    flags = ["--target_lufs=-16", "--suffix", "1,2", "-o", "out.wav"]
    assert _cli("restore", "fresh/../in.wav", "--", *flags).returncode == 3
    ((name, args, _),) = calls()
    assert (name, args) == ("vexy-speakup", ["run", str(Path.cwd() / "in.wav"), *flags])


@pytest.mark.parametrize(
    ("args", "output"),
    [
        (("tts", "hi"), "speech.wav"),
        (("tts", "hi", "--overwrite=false"), "speech.wav"),
        (("transcribe", "a.wav", "--overwrite=false"), "a.txt"),
        (("translate", "a.wav", "--overwrite=false"), "a.translation.txt"),
        (("diarize", "a.wav", "--overwrite=false"), "a-speakers/report.json"),
    ],
)
def test_cli_when_output_exists_then_message_without_traceback(
    calls: Calls, args: tuple[str, ...], output: str
) -> None:
    Path(output).parent.mkdir(exist_ok=True)
    Path(output).write_text("keep")
    result = _cli(*args)
    assert Path(output).read_text() == "keep"
    assert result.returncode == 1
    assert "overwrite" in result.stderr and "Traceback" not in result.stderr
    assert calls() == []


def test_cli_repair_srt_when_output_exists_then_kept_unless_overwrite(calls: Calls) -> None:
    Path("in.srt").write_text("1\n0:00:01.2 --> 0:00:02.3\nHi\n")
    Path("out.srt").write_text("keep")
    assert _cli("repair-srt", "in.srt", "out.srt").returncode == 1
    assert Path("out.srt").read_text() == "keep"
    assert _cli("repair-srt", "in.srt", "out.srt", "--overwrite").returncode == 0
    assert "00:00:01,200" in Path("out.srt").read_text()
