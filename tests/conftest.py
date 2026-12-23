"""Test path setup for local src imports."""
# this_file: tests/conftest.py

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

type Calls = Callable[[], list[tuple[str, list[str], list[bool]]]]
type Run = Callable[..., subprocess.CompletedProcess[str]]


# A shell wrapper, because a shebang cannot hold an interpreter path with spaces.
# Windows cannot launch it, so it gets a batch file that `shutil.which` finds through PATHEXT.
WRAPPER = '#!/bin/sh\nexec "{python}" "{fake}" {name} "$@"\n'
BATCH = '@"{python}" "{fake}" {name} %*\n@exit /b %ERRORLEVEL%\n'
FAKE = """import json, os, shutil, sys
from pathlib import Path
name, args = sys.argv[1], sys.argv[2:]
source = [Path(a) for a in args if a.endswith(".wav") and not a.startswith("--")]
with open(os.environ["FAKE_LOG"], "a") as log:
    log.write(json.dumps([name, args, [p.exists() for p in source]]) + "\\n")
if name == "vafx" and args[4:5] == ["run"]:
    # Like the real diarize adapters: destroy the destination, then write it anew.
    destination = Path(args[6])
    shutil.rmtree(destination, ignore_errors=True)
    destination.mkdir(parents=True)
    for result in ("native.json", "report.json", "engine.log"):
        (destination / result).write_text("new")
sys.exit(int(os.environ.get("FAKE_EXIT", "0")))
"""


@pytest.fixture
def calls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Calls:
    """Put only the fake executables on PATH, run in `tmp_path` and return the recorded calls."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = tmp_path / "fake.py"
    fake.write_text(FAKE)
    for name in ("vafx", "vexy-speakup"):
        script = bin_dir / (f"{name}.cmd" if os.name == "nt" else name)
        wrapper = BATCH if os.name == "nt" else WRAPPER
        script.write_text(wrapper.format(python=sys.executable, fake=fake, name=name))
        script.chmod(0o755)
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("PATH", str(bin_dir))
    monkeypatch.setenv("FAKE_LOG", str(log))
    monkeypatch.chdir(tmp_path)
    return lambda: [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
