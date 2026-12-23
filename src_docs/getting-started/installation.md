# Installation

## Requirements

- Python 3.12 or later
- `twat >= 1.8.1` (installed automatically)

## Install from PyPI

```bash
pip install twat-speech
```

Or with `uv`:

```bash
uv add twat-speech
```

## Optional extras

| Extra     | Installs                         | Use case                  |
| --------- | -------------------------------- | ------------------------- |
| `speakup` | `vexy-speakup` (macOS)           | `restore`                 |
| `all`     | `twat` + `twat-audio[all]`       | Everything                |
| `docs`    | mkdocs-material + mkdocstrings   | Build this documentation  |
| `dev`     | ruff, mypy, pre-commit           | Development               |
| `test`    | pytest, pytest-cov, pytest-xdist | Running tests             |

```bash
pip install "twat-speech[speakup]"
```

## Engines

The speech verbs run `vafx` (from `PATH`, else `uvx`) through `twat-audio`, which is installed
automatically. Running an adapter may install its dependencies and download models.
The subtitle and dubbing-plan functions need none of this.

## Verify installation

```bash
python -m twat_speech version
```
