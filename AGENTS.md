<!-- this_file: AGENTS.md -->

# Working on twat-speech

Speech, subtitle, TTS, and dubbing helpers for the twat plugin ecosystem. This package is a plugin of [twat](https://github.com/twardoch/twat), registered
under the `twat.plugins` entry point as `speech`. It needs Python 3.12 or newer.

## Layout of `src/twat_speech/`

- `__main__.py`: The command line.
- `audioflexy.py`: Speech verbs run by vexy-audioflexy and vexy-speakup through twat_audio.
- `dubbing.py`: Dubbing orchestration helpers for twat-speech.
- `subtitles.py`: Subtitle parsing and repair helpers for twat-speech.
- `twat_speech.py`: Speech-domain API: transcription, subtitles, synthesis, and dubbing plans.

## Rules

- Transcription, synthesis and diarisation run through `twat-audio`. Tests use fake executables.
- Results go to stdout, messages to stderr. Keep `--help` and imports offline.
- Use the shared launcher and `twat.common.files`. Never replace a file without `--overwrite`.
- Code and tests must work on Linux, macOS and Windows: name the encoding of text files, and compare paths as `Path` objects.
- Keep credentials, private paths and real provider calls out of code, tests and documentation.

## Check a change

```bash
uvx ruff check --no-fix src tests
uvx ruff format --check src tests
uvx hatch test
```

These are the checks that CI runs on Linux. The host repository's `windows.yml` workflow runs the tests of all
packages on Windows. To test against a host checkout, put its `src` first on `PYTHONPATH`. If Hatch reports
missing `twat` features, its environment is old: run `uvx hatch env prune`.

## Release

The version comes from the Git tag; `__version__.py` is generated. **Pushing a `vX.Y.Z` tag publishes to PyPI**, and
a published version cannot be replaced. Before tagging, move the `[Unreleased]` entries of `CHANGELOG.md` under
the new version. `uvx gitnextver` commits everything in the folder, tags the next patch version and pushes both.
