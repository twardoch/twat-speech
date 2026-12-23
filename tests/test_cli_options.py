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

from twat_speech import audioflexy
from twat_speech import __main__ as cli


if TYPE_CHECKING:
    from conftest import Calls


def _main(monkeypatch: pytest.MonkeyPatch, *args: str) -> object:
    monkeypatch.setattr(sys, "argv", ["twat-speech", *args])
    with pytest.raises(SystemExit) as raised:
        cli.main()
    return raised.value.code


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
    assert code != 0
    assert "true or false" in str(code).lower()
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
    assert "true or false" in str(code).lower()
    assert not output.exists()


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
    assert "option" in str(_main(monkeypatch, "tts", "hi", "safe.wav", "--o=other.wav", "--f=True"))
    assert calls() == []


def test_synthesize_when_output_looks_quoted_then_fire_uses_checked_path(calls: Calls) -> None:
    audioflexy.synthesize("hi", "'file.wav'")
    ((_, args, _),) = calls()
    assert fire.Fire(_say, command=args[5:]) == ("hi", "'file.wav'", False)


@pytest.mark.parametrize("text", ["1,2", "123", "true", "True", '"quoted"', 'don\'t say "yes"', "hello # world"])
def test_cli_when_speaking_then_adapter_fire_receives_literal_text(
    calls: Calls, monkeypatch: pytest.MonkeyPatch, text: str
) -> None:
    assert _main(monkeypatch, "tts", text) == 0
    ((_, args, _),) = calls()
    assert fire.Fire(_say, command=args[5:]) == (text, "speech.wav", False)
