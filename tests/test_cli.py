# this_file: tests/test_cli.py
"""CLI smoke tests for twat-speech entry points."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "twat_speech", *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_help_exits_zero() -> None:
    """twat_speech --help exits 0."""
    result = _run("--help")
    assert result.returncode == 0, result.stderr


def test_help_lists_commands() -> None:
    """--help output mentions known subcommands."""
    result = _run("--help")
    assert result.returncode == 0
    out = result.stdout + result.stderr
    assert "version" in out
    assert "transcribe" in out
    assert "tts" in out


def test_version_exits_zero() -> None:
    """twat_speech version exits 0."""
    result = _run("version")
    assert result.returncode == 0, result.stderr


def test_version_prints_semver() -> None:
    """version subcommand prints a semver-ish string."""
    result = _run("version")
    assert result.returncode == 0
    out = (result.stdout + result.stderr).strip()
    assert out, "version output must not be empty"
    assert "." in out, f"Expected semver, got: {out!r}"


@pytest.mark.parametrize(
    "command", ["transcribe", "tts", "repair-srt", "dub", "subtitle-transcript", "translate", "diarize", "restore"]
)
def test_verb_help_exits_zero(command: str) -> None:
    """Each verb has local help."""
    result = _run(command, "--help")
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    ("verb", "args", "expected"),
    [
        ("repair-srt", ["fresh/../in.srt", "fresh/../out.srt"], "out.srt"),
        ("subtitle-transcript", ["fresh/../in.srt"], "Hi"),
        ("dub", ["movie.mp4", "fresh/../in.srt", "--audio-dir=fresh/../dub"], "dub/0001-en.wav"),
    ],
)
def test_subtitle_cli_when_parent_is_missing_then_resolves_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verb: str, args: list[str], expected: str
) -> None:
    monkeypatch.chdir(tmp_path)
    Path("in.srt").write_text("1\n0:00:01.2 --> 0:00:02.3\nHi\n")
    result = _run(verb, *args)
    assert result.returncode == 0, result.stderr
    if verb != "dub":
        assert (expected if verb == "subtitle-transcript" else str(Path.cwd() / expected)) in result.stdout
    else:
        assert json.loads(result.stdout) == [
            {
                "index": 1,
                "start": "00:00:01,200",
                "end": "00:00:02,300",
                "audio_path": str(Path.cwd() / expected),
                "text": "Hi",
            }
        ]
    assert not Path("fresh").exists()


@pytest.mark.parametrize("option", ["--unknown", "-o"])
def test_repair_when_option_is_unknown_then_nothing_runs(tmp_path: Path, option: str) -> None:
    source, output = tmp_path / "input.srt", tmp_path / "out.srt"
    source.write_text("1\n0:00:01.2 --> 0:00:02.3\nHi\n")
    result = _run("repair-srt", str(source), str(output), option)
    assert not output.exists()
    assert result.returncode == 2 and option in result.stderr


def test_repair_when_paths_look_numeric_then_names_stay_literal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    Path("2024_01").write_text("1\n0:00:01.2 --> 0:00:02.3\nHi\n")
    result = _run("repair-srt", "2024_01", "123", "--overwrite=false")
    assert result.returncode == 0, result.stderr
    assert "Hi" in Path("123").read_text()
