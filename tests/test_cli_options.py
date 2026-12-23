# this_file: tests/test_cli_options.py
"""CLI boundary tests for literal values and safe output options."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import Mock

import fire  # type: ignore[import-untyped]
import pytest

from twat_speech import audioflexy, main
from twat_speech import __main__ as cli


if TYPE_CHECKING:
    from conftest import Calls


def _main(monkeypatch: pytest.MonkeyPatch, *args: str) -> object:
    monkeypatch.setattr(sys, "argv", ["twat-speech", *args])
    with pytest.raises(SystemExit) as raised:
        cli.main()
    return raised.value.code


@pytest.mark.parametrize("verb", cli.COMMANDS)
@pytest.mark.parametrize("position", [0, 1, 2], ids=["first", "middle", "last"])
def test_dedicated_help_never_calls_command(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], verb: str, position: int
) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail(f"{verb} ran during help")

    suffix = verb.replace("-", "_")
    monkeypatch.setattr(cli, f"_{suffix}", forbidden)
    args = ["input", "output"]
    args.insert(position, "--help")
    name = f"twat-speech-{verb}"
    monkeypatch.setattr(sys, "argv", [name, *args])
    getattr(cli, f"cmd_{suffix}")()
    captured = capsys.readouterr()
    assert f"SYNOPSIS\n    {name}" in captured.out + captured.err


@pytest.mark.parametrize("dedicated", [True, False])
@pytest.mark.parametrize(
    "args",
    [
        ["--help", "in.srt", "existing.srt", "--overwrite"],
        ["in.srt", "existing.srt", "--overwrite", "--help"],
    ],
)
def test_repair_help_preserves_existing_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, dedicated: bool, args: list[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    Path("in.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nnew\n")
    Path("existing.srt").write_text("keep")
    command = ["twat-speech-repair-srt"] if dedicated else ["twat-speech", "repair-srt"]
    monkeypatch.setattr(sys, "argv", [*command, *args])
    (cli.cmd_repair_srt if dedicated else main)()
    assert Path("existing.srt").read_text() == "keep"


@pytest.mark.parametrize(
    ("verb", "function", "args"),
    [
        ("transcribe", "transcribe", ("audio.wav",)),
        ("translate", "translate", ("audio.wav",)),
        ("tts", "synthesize", ("hello",)),
        ("diarize", "diarize", ("audio.wav",)),
    ],
)
def test_cli_when_overwrite_false_then_adapter_receives_false(
    monkeypatch: pytest.MonkeyPatch,
    verb: str,
    function: str,
    args: tuple[str, ...],
) -> None:
    fake = Mock(return_value=subprocess.CompletedProcess([], 0))
    monkeypatch.setattr(audioflexy, function, fake)
    assert _main(monkeypatch, verb, *args, "--overwrite=false") == 0
    assert fake.call_args.kwargs["overwrite"] is False


def test_cli_when_preprocess_false_then_adapter_receives_false(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Mock(return_value=subprocess.CompletedProcess([], 0))
    monkeypatch.setattr(audioflexy, "transcribe", fake)
    assert _main(monkeypatch, "transcribe", "audio.wav", "--preprocess=false") == 0
    assert fake.call_args.kwargs["preprocess"] is False


@pytest.mark.parametrize(("spelling", "expected"), [("TRUE", True), ("FaLsE", False)])
def test_cli_when_boolean_has_mixed_case_then_it_is_parsed(
    monkeypatch: pytest.MonkeyPatch, spelling: str, expected: bool
) -> None:
    fake = Mock(return_value=subprocess.CompletedProcess([], 0))
    monkeypatch.setattr(audioflexy, "translate", fake)
    assert _main(monkeypatch, "translate", "audio.wav", f"--overwrite={spelling}") == 0
    assert fake.call_args.kwargs["overwrite"] is expected


@pytest.mark.parametrize(
    ("verb", "function", "args", "option"),
    [
        ("transcribe", "transcribe", ("audio.wav",), "overwrite"),
        ("transcribe", "transcribe", ("audio.wav",), "preprocess"),
        ("translate", "translate", ("audio.wav",), "overwrite"),
        ("tts", "synthesize", ("hello",), "overwrite"),
        ("diarize", "diarize", ("audio.wav",), "overwrite"),
    ],
)
def test_cli_when_boolean_is_invalid_then_it_is_rejected_before_adapter(
    monkeypatch: pytest.MonkeyPatch,
    verb: str,
    function: str,
    args: tuple[str, ...],
    option: str,
) -> None:
    fake = Mock(return_value=subprocess.CompletedProcess([], 0))
    monkeypatch.setattr(audioflexy, function, fake)
    code = _main(monkeypatch, verb, *args, f"--{option}=sometimes")
    assert code == 2
    fake.assert_not_called()


@pytest.mark.parametrize("text", ["1,2", "123", "true", 'say "hello"'])
def test_cli_when_tts_text_looks_typed_then_adapter_receives_literal_text(
    monkeypatch: pytest.MonkeyPatch, text: str
) -> None:
    fake = Mock(return_value=subprocess.CompletedProcess([], 0))
    monkeypatch.setattr(audioflexy, "synthesize", fake)
    assert _main(monkeypatch, "tts", text) == 0
    assert fake.call_args.args[0] == text


@pytest.mark.parametrize(
    ("verb", "function", "args", "expected"),
    [
        ("transcribe", "transcribe", ("123", "--text_out=456", "--tool=789"), (("123",), "456", "789")),
        ("translate", "translate", ("123", "--text_out=456", "--tool=789"), (("123",), "456", "789")),
        ("tts", "synthesize", ("hello", "123", "--tool=789"), (("hello", "123"), None, "789")),
        ("diarize", "diarize", ("123", "456", "--tool=789"), (("123", "456"), None, "789")),
    ],
)
def test_cli_when_paths_look_typed_then_wrapper_receives_strings(
    monkeypatch: pytest.MonkeyPatch,
    verb: str,
    function: str,
    args: tuple[str, ...],
    expected: tuple[tuple[str, ...], str | None, str],
) -> None:
    fake = Mock(return_value=subprocess.CompletedProcess([], 0))
    monkeypatch.setattr(audioflexy, function, fake)
    assert _main(monkeypatch, verb, *args) == 0
    assert (fake.call_args.args, fake.call_args.kwargs.get("text_out"), fake.call_args.kwargs["tool"]) == expected


def test_cli_when_diarize_publication_interrupted_then_reports_staged_results(
    calls: Calls, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    staged: list[Path] = []

    def interrupt(results: Path, *_args: object, **_kwargs: object) -> bool:
        staged.append(results)
        raise KeyboardInterrupt

    monkeypatch.setattr(audioflexy, "_move", interrupt)

    assert _main(monkeypatch, "diarize", "audio.wav", "turns") == 130
    assert len(calls()) == 1
    assert f"Remaining results: {staged[0]}" in capsys.readouterr().err
    assert (staged[0] / "report.json").read_text() == "new"


def test_cli_repair_when_overwrite_false_then_existing_output_is_kept(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source = tmp_path / "input.srt"
    output = tmp_path / "output.srt"
    source.write_text("1\n00:00:01,000 --> 00:00:02,000\nnew\n")
    output.write_text("keep")
    assert _main(monkeypatch, "repair-srt", str(source), str(output), "--overwrite=false") != 0
    assert output.read_text() == "keep"


def test_cli_repair_when_boolean_is_invalid_then_output_is_not_created(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source = tmp_path / "input.srt"
    output = tmp_path / "output.srt"
    source.write_text("1\n00:00:01,000 --> 00:00:02,000\nnew\n")
    code = _main(monkeypatch, "repair-srt", str(source), str(output), "--overwrite=sometimes")
    assert code == 2
    assert not output.exists()


def test_repair_when_publication_fails_then_existing_file_is_intact(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source, output = tmp_path / "in.srt", tmp_path / "out.srt"
    source.write_text("1\n0:00:01.2 --> 0:00:02.3\nHi\n")
    output.write_text("keep")
    monkeypatch.setattr(os, "replace", Mock(side_effect=PermissionError))
    assert _main(monkeypatch, "repair-srt", str(source), str(output), "--overwrite") == 1
    assert output.read_text() == "keep"
    assert set(tmp_path.iterdir()) == {source, output}


def test_cli_repair_when_output_is_hard_link_to_input_then_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source = tmp_path / "input.srt"
    output = tmp_path / "output.srt"
    original = b"1\n00:00:01,000 --> 00:00:02,000\nkeep\n"
    source.write_bytes(original)
    os.link(source, output)
    assert _main(monkeypatch, "repair-srt", str(source), str(output), "--overwrite=true") != 0
    assert source.read_bytes() == output.read_bytes() == original


@pytest.mark.parametrize("name", ["o", "f", "t", "output", "text-out", "text_out", "--force", "o=other.wav"])
def test_synthesize_when_option_can_override_owned_argument_then_rejected(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    run = Mock()
    monkeypatch.setattr(audioflexy, "_run", run)
    options: dict[str, Any] = {name: "other"}
    with pytest.raises(ValueError, match=name):
        audioflexy.synthesize("hi", **options)
    run.assert_not_called()


@pytest.mark.parametrize("name", ["audio", "a", "translate", "text-out", "t"])
def test_translate_when_option_overrides_adapter_argument_then_rejected(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    run = Mock()
    monkeypatch.setattr(audioflexy, "_run", run)
    options: dict[str, Any] = {name: "other"}
    with pytest.raises(ValueError, match=name):
        audioflexy.translate("a.wav", **options)
    run.assert_not_called()


def _say(text: str, output: str, force: bool = False) -> tuple[str, str, bool]:
    return text, output, force


def test_cli_when_fire_accepts_aliases_then_wrapper_blocks_them(calls: Calls, monkeypatch: pytest.MonkeyPatch) -> None:
    args = ["--text=hi", "--output=safe.wav", "--o=other.wav", "--f=True"]
    assert fire.Fire(_say, command=args) == ("hi", "other.wav", True)
    assert _main(monkeypatch, "tts", "hi", "safe.wav", "--o=other.wav", "--f=True") == 2
    assert calls() == []


def test_synthesize_when_output_looks_quoted_then_fire_uses_checked_path(calls: Calls) -> None:
    audioflexy.synthesize("hi", "'file.wav'")
    ((_, args, _),) = calls()
    assert fire.Fire(_say, command=args[5:]) == ("hi", str(Path.cwd() / "'file.wav'"), False)


@pytest.mark.parametrize(
    "text",
    [
        "1,2",
        "123",
        "true",
        "True",
        '"quoted"',
        'don\'t say "yes"',
        "hello # world",
        "{{}}",
        "{[1]}",
        "[1,2]",
        "None",
        "1e5",
    ],
)
def test_cli_when_speaking_then_adapter_fire_receives_literal_text(
    calls: Calls, monkeypatch: pytest.MonkeyPatch, text: str
) -> None:
    assert _main(monkeypatch, "tts", text) == 0
    ((_, args, _),) = calls()
    assert fire.Fire(_say, command=args[5:]) == (text, str(Path.cwd() / "speech.wav"), False)


@pytest.mark.parametrize("dedicated", [True, False])
@pytest.mark.parametrize("options", [[], ["--voice", "af_heart"], ["--overwrite", "false"]])
def test_tts_after_separator_speaks_leading_dash(
    calls: Calls, monkeypatch: pytest.MonkeyPatch, dedicated: bool, options: list[str]
) -> None:
    command = ["twat-speech-tts"] if dedicated else ["twat-speech", "tts"]
    monkeypatch.setattr(sys, "argv", [*command, *options, "--", "-hello"])
    with pytest.raises(SystemExit) as raised:
        (cli.cmd_tts if dedicated else cli.main)()
    assert raised.value.code == 0
    ((_, args, _),) = calls()
    assert fire.Fire(_say, command=args[5:7]) == ("-hello", str(Path.cwd() / "speech.wav"), False)
    assert args[7:] == (["--voice=af_heart"] if "--voice" in options else [])


def test_tts_when_output_follows_separator_then_it_is_literal(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Mock(return_value=subprocess.CompletedProcess([], 0))
    monkeypatch.setattr(audioflexy, "synthesize", fake)
    assert _main(monkeypatch, "tts", "hello", "--", "--verbose") == 0
    assert fake.call_args.args == ("hello", "--verbose")
