# this_file: tests/test_diarize.py
"""Filesystem-safety tests for speech output publication."""

from __future__ import annotations

import errno
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO
from unittest.mock import Mock

import fire  # type: ignore[import-untyped]
import pytest

from twat_speech import audioflexy

if TYPE_CHECKING:
    from conftest import Calls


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


@pytest.mark.parametrize("spelling", ["turns", "turns/fresh/..", "fresh/../turns"])
def test_diarize_when_output_root_resolves_through_symlink_then_publishes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, spelling: str
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    actual = tmp_path / "actual"
    actual.mkdir()
    linked = tmp_path / "turns"
    linked.symlink_to(actual, target_is_directory=True)
    staged: list[Path] = []
    _successful_adapter(monkeypatch, _write_report, staged)

    assert audioflexy.diarize(audio, tmp_path / spelling).returncode == 0
    assert (actual / "report.json").read_bytes() == b"new"
    assert not staged[0].exists()


@pytest.mark.parametrize("exists", [False, True])
def test_diarize_when_planned_file_resolves_outside_root_then_refused_before_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, exists: bool
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    output = tmp_path / "turns"
    output.mkdir()
    outside = tmp_path / "outside.json"
    if exists:
        outside.write_text("outside")
    (output / "report.json").symlink_to(outside)
    _forbid_adapter(monkeypatch)

    with pytest.raises(ValueError, match="outside"):
        audioflexy.diarize(audio, output, overwrite=True)


def test_diarize_when_planned_file_link_stays_inside_root_then_publishes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "turns"
    output.mkdir()
    target = output / "stored-report.json"
    target.write_text("old")
    (output / "report.json").symlink_to(target)
    _successful_adapter(monkeypatch, _write_report, [])

    assert audioflexy.diarize(tmp_path / "audio.wav", output, overwrite=True).returncode == 0
    assert (output / "report.json").is_symlink()
    assert target.read_bytes() == b"new"


@pytest.mark.parametrize(("tool", "runs"), [(audioflexy.DIARIZE_TOOL, 0), ("diarize-other", 1)])
@pytest.mark.parametrize("alias", ["symlink", "hardlink"])
def test_diarize_when_results_resolve_to_same_file_then_refused_before_moving(
    calls: Calls, tool: str, runs: int, alias: str
) -> None:
    output = Path("turns")
    output.mkdir()
    target = output / "native.json"
    target.write_text("old")
    report = output / "report.json"
    if alias == "symlink":
        report.symlink_to(target.resolve())
    else:
        report.hardlink_to(target)

    with pytest.raises(ValueError, match="same output"):
        audioflexy.diarize("audio.wav", output, tool=tool, overwrite=True)
    assert target.read_text() == "old"
    assert len(calls()) == runs


@pytest.mark.parametrize(("left", "right"), [("A", "a"), ("é", "e\u0301"), ("ß", "ss")])
def test_diarize_when_resolved_names_collide_then_nothing_is_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, left: str, right: str
) -> None:
    output = tmp_path / "turns"
    (output / "right").mkdir(parents=True)
    (output / "left").symlink_to("right", target_is_directory=True)
    paths = [Path("left") / f"{left}.json", Path("right") / f"{right}.json"]
    staged: list[Path] = []

    def write_results(results: Path) -> None:
        for path in paths:
            (results / path).parent.mkdir()
            (results / path).write_text(path.name, encoding="utf-8")

    _successful_adapter(monkeypatch, write_results, staged)
    with pytest.raises(ValueError, match="same output"):
        audioflexy.diarize(tmp_path / "audio.wav", output, tool="other", overwrite=True)
    assert not list((output / "right").iterdir())
    assert all((staged[0] / path).read_text(encoding="utf-8") == path.name for path in paths)


@pytest.mark.parametrize("late", [False, True])
def test_diarize_when_destination_symlink_appears_then_outside_file_survives(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, late: bool
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    output = tmp_path / "turns"
    output.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    sentinel = outside / "report.json"
    sentinel.write_text("outside")
    nested = output / "nested"
    replace = os.replace

    def redirect_next(source: Path, target: Path) -> None:
        replace(source, target)
        nested.symlink_to(outside, target_is_directory=True)

    if late:
        monkeypatch.setattr(os, "replace", redirect_next)
    else:
        nested.symlink_to(outside, target_is_directory=True)
    staged: list[Path] = []

    def write_results(results: Path) -> None:
        (results / "first.json").write_text("first")
        (results / "nested").mkdir()
        (results / "nested" / "report.json").write_text("new")

    _successful_adapter(monkeypatch, write_results, staged)

    with pytest.raises((OSError, RuntimeError, ValueError)) as caught:
        audioflexy.diarize(audio, output, overwrite=True)

    assert str(staged[0].resolve()) in str(caught.value)
    assert ((output if late else staged[0]) / "first.json").read_text() == "first"
    assert (staged[0] / "nested" / "report.json").read_text() == "new"
    assert sentinel.read_text() == "outside"
    assert (output / "first.json").exists() is late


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


@pytest.mark.parametrize("code", [errno.EIO, None])
def test_diarize_when_second_overwrite_move_fails_then_remaining_results_are_retained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int | None
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    output = tmp_path / "turns"
    output.mkdir()
    (output / "a.json").write_text("old-a")
    (output / "a.json").chmod(0o600)
    mode = (output / "a.json").stat().st_mode & 0o777  # Windows keeps only read-only
    (output / "b.json").write_text("old-b")
    staged: list[Path] = []

    def write_results(results: Path) -> None:
        (results / "a.json").write_text("new-a")
        (results / "b.json").write_text("new-b")

    _successful_adapter(monkeypatch, write_results, staged)
    replace = os.replace

    def fail_second(source: Path, target: Path) -> None:
        if target.name == "b.json":
            message = "injected second-move failure"
            raise OSError(code, message, str(source), None, str(target))
        replace(source, target)

    monkeypatch.setattr(os, "replace", fail_second)

    with pytest.raises(OSError) as caught:
        audioflexy.diarize(audio, output, overwrite=True)

    assert f"Remaining results: {staged[0]}" in str(caught.value)
    assert caught.value.errno == code
    assert str(output / "b.json") in (caught.value.filename, caught.value.filename2)
    assert sorted(output.iterdir()) == [output / "a.json", output / "b.json"]
    assert (output / "a.json").read_text() == "new-a"
    assert (output / "a.json").stat().st_mode & 0o777 == mode
    assert not (staged[0] / "a.json").exists()
    assert (output / "b.json").read_text() == "old-b"
    assert (staged[0] / "b.json").read_text() == "new-b"


@pytest.mark.parametrize("fallback", [False, True])
def test_diarize_without_overwrite_when_target_appears_during_publish_then_not_replaced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fallback: bool
) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    output = tmp_path / "turns"
    staged: list[Path] = []

    def write_results(results: Path) -> None:
        (results / "turn.json").write_text("new")

    _successful_adapter(monkeypatch, write_results, staged)
    link = os.link

    def collide(source: Path, target: Path) -> None:
        target.write_text("racer")
        if fallback:
            raise OSError(errno.EPERM, os.strerror(errno.EPERM))
        link(source, target)

    monkeypatch.setattr(os, "link", collide)

    with pytest.raises(FileExistsError) as caught:
        audioflexy.diarize(audio, output)

    assert str(staged[0].resolve()) in str(caught.value)
    assert (output / "turn.json").read_text() == "racer"
    assert (staged[0] / "turn.json").read_text() == "new"


def _write_report(results: Path) -> None:
    (results / "report.json").write_bytes(b"new")


@pytest.mark.parametrize("error", [KeyboardInterrupt, RuntimeError])
def test_diarize_when_copy_interrupted_then_staged_results_remain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: type[BaseException]
) -> None:
    staged: list[Path] = []
    _successful_adapter(monkeypatch, _write_report, staged)
    monkeypatch.setattr(os, "link", Mock(side_effect=OSError(errno.EPERM, os.strerror(errno.EPERM))))
    monkeypatch.setattr(shutil, "copyfileobj", Mock(side_effect=error))
    with pytest.raises(error) as caught:
        audioflexy.diarize(tmp_path / "audio.wav", tmp_path / "turns")
    assert (staged[0] / "report.json").read_bytes() == b"new"
    assert str(staged[0]) in str(caught.value)
    assert not (tmp_path / "turns/report.json").exists()


@pytest.mark.parametrize("code", sorted({errno.EOPNOTSUPP, errno.EPERM, errno.ENOTSUP}))
def test_diarize_when_hardlinks_unsupported_then_copies_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    output = tmp_path / "turns"
    staged: list[Path] = []
    _successful_adapter(monkeypatch, _write_report, staged)
    monkeypatch.setattr(os, "link", Mock(side_effect=OSError(code, os.strerror(code))))

    assert audioflexy.diarize(tmp_path / "audio.wav", output).returncode == 0
    assert (output / "report.json").read_bytes() == b"new"
    assert not staged[0].exists()


@pytest.mark.parametrize(
    "replaced",
    [
        False,
        pytest.param(
            True,
            marks=pytest.mark.skipif(
                sys.platform == "win32", reason="Windows does not let another program replace a file that is open"
            ),
        ),
    ],
)
def test_diarize_when_copy_fails_then_only_own_partial_file_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replaced: bool
) -> None:
    output = tmp_path / "turns"
    target = output / "report.json"
    staged: list[Path] = []
    _successful_adapter(monkeypatch, _write_report, staged)
    monkeypatch.setattr(os, "link", Mock(side_effect=OSError(errno.EPERM, os.strerror(errno.EPERM))))

    copy = shutil.copyfileobj

    def fail(source: BinaryIO, destination: BinaryIO) -> None:
        if Path(destination.name) != target:
            return copy(source, destination)
        destination.write(source.read(1))
        if replaced:
            target.unlink()
            target.write_bytes(b"racer")
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC), str(target))

    monkeypatch.setattr(shutil, "copyfileobj", fail)
    with pytest.raises(OSError) as caught:
        audioflexy.diarize(tmp_path / "audio.wav", output)

    assert caught.value.errno == errno.ENOSPC and caught.value.filename == str(target)
    assert str(staged[0]) in str(caught.value)
    assert (staged[0] / "report.json").read_bytes() == b"new"
    if replaced:
        assert target.read_bytes() == b"racer"
    else:
        assert not target.exists()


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
