# this_file: tests/test_diarize.py
"""Filesystem-safety tests for speech output publication."""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path

import fire  # type: ignore[import-untyped]
import pytest

from twat_speech import audioflexy


def _successful_adapter(
    monkeypatch: pytest.MonkeyPatch,
    write_results: Callable[[Path], None],
    staged: list[Path],
    after_write: Callable[[Path], None] | None = None,
) -> None:
    def run(args: list[str]) -> subprocess.CompletedProcess[str]:
        results = Path(args[4])
        results.mkdir(parents=True)
        write_results(results)
        staged.append(results)
        if after_write:
            after_write(results)
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(audioflexy, "_run", run)


def _forbid_adapter(monkeypatch: pytest.MonkeyPatch) -> None:
    def run(_args: list[str]) -> subprocess.CompletedProcess[str]:
        message = "adapter must not run"
        raise AssertionError(message)

    monkeypatch.setattr(audioflexy, "_run", run)


@pytest.mark.parametrize("kind", ["root", "destination"])
def test_diarize_when_destination_contains_symlink_then_refused_before_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    output = tmp_path / "turns"
    actual = tmp_path / "actual"
    actual.mkdir()
    if kind == "root":
        output.symlink_to(actual, target_is_directory=True)
    if kind == "destination":
        output.mkdir()
        (output / "report.json").symlink_to(tmp_path / "missing.json")
    _forbid_adapter(monkeypatch)

    with pytest.raises((FileExistsError, ValueError), match=r"[Ss]ymlink"):
        audioflexy.diarize(audio, output, overwrite=True)


def test_diarize_when_staged_target_uses_destination_symlink_then_nothing_is_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    output = tmp_path / "turns"
    output.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    sentinel = outside / "report.json"
    sentinel.write_text("outside")
    (output / "nested").symlink_to(outside, target_is_directory=True)
    staged: list[Path] = []

    def write_results(results: Path) -> None:
        (results / "first.json").write_text("first")
        (results / "nested").mkdir()
        (results / "nested" / "report.json").write_text("new")

    _successful_adapter(monkeypatch, write_results, staged)

    with pytest.raises((OSError, RuntimeError, ValueError)) as caught:
        audioflexy.diarize(audio, output, overwrite=True)

    assert str(staged[0].resolve()) in str(caught.value)
    assert (staged[0] / "first.json").read_text() == "first"
    assert (staged[0] / "nested" / "report.json").read_text() == "new"
    assert sentinel.read_text() == "outside"
    assert not (output / "first.json").exists()


@pytest.mark.parametrize("kind", ["file", "directory"])
def test_diarize_when_staged_entry_is_symlink_then_results_are_retained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    output = tmp_path / "turns"
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "data").write_text("outside")
    staged: list[Path] = []

    def write_results(results: Path) -> None:
        (results / "report.json").write_text("new")
        target = outside / "data" if kind == "file" else outside
        (results / "linked").symlink_to(target, target_is_directory=kind == "directory")

    _successful_adapter(monkeypatch, write_results, staged)

    with pytest.raises((OSError, RuntimeError, ValueError)) as caught:
        audioflexy.diarize(audio, output)

    assert str(staged[0].resolve()) in str(caught.value)
    assert staged[0].exists() and (staged[0] / "linked").is_symlink()
    assert not output.exists()


def test_diarize_when_unexpected_collision_appears_then_results_are_retained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    output = tmp_path / "turns"
    staged: list[Path] = []

    def write_results(results: Path) -> None:
        (results / "unexpected.json").write_text("new")

    def collide(_results: Path) -> None:
        output.mkdir()
        (output / "unexpected.json").write_text("racer")

    _successful_adapter(monkeypatch, write_results, staged, collide)

    with pytest.raises(FileExistsError) as caught:
        audioflexy.diarize(audio, output)

    assert str(staged[0].resolve()) in str(caught.value)
    assert (staged[0] / "unexpected.json").read_text() == "new"
    assert (output / "unexpected.json").read_text() == "racer"


def test_diarize_when_staging_scan_fails_then_no_results_are_lost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "turns"
    staged: list[Path] = []

    def write_results(results: Path) -> None:
        (results / "report.json").write_text("new")
        (results / "nested").mkdir()
        (results / "nested" / "data").write_text("keep")

    _successful_adapter(monkeypatch, write_results, staged)
    iterdir = Path.iterdir

    def fail_nested(path: Path) -> Iterator[Path]:
        if path.name == "nested":
            raise PermissionError
        return iterdir(path)

    monkeypatch.setattr(Path, "iterdir", fail_nested)
    with pytest.raises(OSError) as caught:
        audioflexy.diarize(tmp_path / "a.wav", output)
    assert str(staged[0]) in str(caught.value)
    assert (staged[0] / "nested" / "data").read_text() == "keep"
    assert not output.exists()


def test_diarize_when_second_overwrite_move_fails_then_remaining_results_are_retained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    output = tmp_path / "turns"
    output.mkdir()
    (output / "a.json").write_text("old-a")
    (output / "b.json").write_text("old-b")
    staged: list[Path] = []

    def write_results(results: Path) -> None:
        (results / "a.json").write_text("new-a")
        (results / "b.json").write_text("new-b")

    _successful_adapter(monkeypatch, write_results, staged)
    replace = Path.replace

    def fail_second(source: Path, target: Path) -> Path:
        if source.name == "b.json":
            message = "injected second-move failure"
            raise OSError(message)
        return replace(source, target)

    monkeypatch.setattr(Path, "replace", fail_second)

    with pytest.raises(OSError) as caught:
        audioflexy.diarize(audio, output, overwrite=True)

    assert str(staged[0].resolve()) in str(caught.value)
    assert (output / "a.json").read_text() == "new-a"
    assert (output / "b.json").read_text() == "old-b"
    assert (staged[0] / "b.json").read_text() == "new-b"


def test_diarize_without_overwrite_when_target_appears_during_publish_then_not_replaced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    output = tmp_path / "turns"
    staged: list[Path] = []

    def write_results(results: Path) -> None:
        (results / "turn.json").write_text("new")

    _successful_adapter(monkeypatch, write_results, staged)
    hardlink_to = Path.hardlink_to

    def collide(target: Path, source: Path) -> None:
        target.write_text("racer")
        hardlink_to(target, source)

    monkeypatch.setattr(Path, "hardlink_to", collide)

    with pytest.raises(FileExistsError) as caught:
        audioflexy.diarize(audio, output)

    assert str(staged[0].resolve()) in str(caught.value)
    assert (output / "turn.json").read_text() == "racer"
    assert (staged[0] / "turn.json").read_text() == "new"


def test_diarize_output_when_hard_linked_to_input_then_refused_even_with_overwrite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    _forbid_adapter(monkeypatch)
    output = tmp_path / "turns"
    output.mkdir()
    destination = output / "report.json"
    destination.hardlink_to(audio)

    with pytest.raises(ValueError, match="input"):
        audioflexy.diarize(audio, output, overwrite=True)


def test_diarize_when_staged_file_aliases_input_then_refuse_before_moving(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    audio = tmp_path / "input.wav"
    audio.write_bytes(b"audio")
    output = tmp_path / "turns"
    staged: list[Path] = []

    def write_results(results: Path) -> None:
        (results / "first.json").write_text("new")
        (results / "report.json").hardlink_to(audio)

    _successful_adapter(monkeypatch, write_results, staged)
    with pytest.raises(ValueError, match="input") as caught:
        audioflexy.diarize(audio, output, overwrite=True)
    assert str(staged[0]) in str(caught.value)
    assert not output.exists() and (staged[0] / "first.json").exists()
    assert audio.read_bytes() == b"audio"


def test_diarize_when_timeout_is_abbreviated_then_fire_receives_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def run(audio: str, output: str, timeout: int = 900, force: bool = False) -> int:
        return timeout

    def write_results(results: Path) -> None:
        (results / "report.json").write_text("new")

    _successful_adapter(monkeypatch, write_results, [])
    done = audioflexy.diarize(tmp_path / "a.wav", t=120)
    assert fire.Fire(run, command=done.args[3:]) == 120
