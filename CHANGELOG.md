---
this_file: CHANGELOG.md
---

# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [3.0.1] - 2026-12-24

### Documentation

- The code is the same as in the previous version.
- The tests run on Windows as well as Linux and macOS.
- `AGENTS.md` describes the layout, rules, checks and release of this package.
- Finished and outdated entries are gone from the planning files.

## [3.0.0]

### Changed

- All entry points use the twat 3 launcher. Unknown or repeated options and
  invalid booleans exit with status 2 before dispatch. Use full option names
  instead of one-letter shortcuts. The launcher handles `--verbose` for tracebacks.
  Audio verbs still forward extra long options to adapters.
- Arguments after `--` are literal. Put Speakup flags after it, as in
  `twat-speech restore interview.wav -- -o clean.wav`. Request help before `--`.
- Speech output checks now use the host helpers. Subtitle repair and individual
  diarization results are staged before publication.
- `transcribe` and `synthesize` run vexy-audioflexy adapters through `twat_audio`, take a
  `tool` argument and return a `CompletedProcess`. Existing outputs need `overwrite=True`.
- `twat-audio` is a core dependency; the `audio` extra is gone. Python 3.12 or later.
- `repair-srt` no longer overwrites an existing output without `--overwrite`.

### Fixed

- Reject diarization results before publication if their resolved paths match
  after NFC normalization and case folding, even when the files do not yet exist.
- Derive transcript, translation and speaker output names from the supplied
  audio path so symlinked inputs keep their own names and directories.
- Follow symlinks in the chosen diarization directory. Before starting the
  adapter, reject planned paths that resolve outside it or to the same destination.
- Print the staging path to stderr when diarization publication is interrupted.
  The CLI exits with status 130.
- `dub` prints the documented JSON array with audio paths as strings.
- Resolve speech and subtitle paths before checking or forwarding them, including
  paths such as `fresh/../out.txt` where `fresh` does not exist.
- Show help without running the command, even when file arguments and `--overwrite`
  are present. Preserve literal TTS text such as `{{}}` and leading dashes after `--`.
- Publish diarization files by exclusive copy when hard links are unsupported.
  Publication errors retain the OS error number, filenames and staging location.
- Parse `--overwrite` and `--preprocess` as strict, case-insensitive booleans. Reject
  forwarded adapter options that could override wrapper arguments, including Fire shortcuts.
- Keep speech text and file paths literal through Fire. Refuse input aliases, including
  hard links, even when replacing existing outputs.
- Reject staged symlinks, prevent late overwrites and report where to recover
  remaining results after a collision or failed move.
- Clarify that `restore` forwards Speakup's `--force`. Verify preprocessing cleanup and
  original audio bytes on success, resampler failure and child failure.

### Added

- `translate`, `diarize` and `restore` verbs; `speakup` extra.
- MkDocs Material documentation site (`mkdocs.yml` + `src_docs/`).

### Removed

- `providers.py`, which called `twat_genai` functions that do not exist.

## [v2.7.9] - 2026-06-29

### Added

- Full implementation of `subtitles.py`: `normalize_timestamp`, `parse_srt`,
  `format_srt`, `repair_srt` with robust handling of CRLF, dot-millisecond
  separators, short hour fields, and non-consecutive block indices.
- `SubtitleCue` frozen dataclass for typed cue representation.
- `dubbing.py`: `DubSegment`, `DubPlan` frozen dataclasses and `create_dub_plan`
  that maps SRT cues to deterministic `{audio_dir}/{index:04d}-{language}.wav` paths.
- `providers.py`: lazy-import adapters `transcribe` / `synthesize` delegating to
  `twat_genai.transcribe_audio` / `twat_genai.synthesize_speech` with clear
  `RuntimeError` / `NotImplementedError` messages when the provider is absent.
- `twat_speech.py` domain API: `transcribe` (with optional `twat_audio` preprocessing),
  `synthesize`, `repair_subtitles`, `subtitle_transcript`, `dub_plan`.
- Fire-based CLI in `__main__.py` with subcommands: `version`, `transcribe`, `tts`,
  `repair-srt`, `dub`, `subtitle-transcript`; dedicated entry-point functions for each.
- Full public `__all__` in `__init__.py` re-exporting all types and functions.
- `py.typed` marker for PEP 561 compliance.
- Test suite: 15 tests across `test_twat_speech.py`, `test_speech_domain.py`,
  `test_cli.py` — all passing with no external dependencies required.
- `pyproject.toml` with hatchling + hatch-vcs, ruff, mypy, pytest matrix for
  Python 3.10–3.12.

## [v0.0.1] - 2025-02-15

### Added

- Initial release of the twat-speech package.
- Basic project structure with modern Python packaging (PEP 621 compliance).
- Development workflow using Hatch.
- Type hints and runtime type checking setup.
- Test suite configuration.
- CI/CD configuration in `.github` directory.
- Basic documentation in `README.md`.

### Changed

- Restructured source code: moved `twat_speech.py` into proper package structure.
- Updated `.gitignore` with comprehensive Python-specific ignores.

[unreleased]: https://github.com/twardoch/twat-speech/compare/v2.7.9...HEAD
[v0.0.1]: https://github.com/twardoch/twat-speech/releases/tag/v0.0.1
[v2.7.9]: https://github.com/twardoch/twat-speech/compare/v0.0.1...v2.7.9
