# API Reference

All public names are re-exported from `twat_speech.__init__` and listed in `__all__`.

## Top-level imports

```python
from twat_speech import (
    # data classes
    SubtitleCue,
    DubSegment,
    DubPlan,
    # subtitle functions
    normalize_timestamp,
    parse_srt,
    format_srt,
    repair_srt,
    repair_subtitles,
    subtitle_transcript,
    # dubbing
    create_dub_plan,
    dub_plan,
    # audio verbs
    transcribe,
    translate,
    synthesize,
    diarize,
    restore,
    # version
    __version__,
)
```

______________________________________________________________________

## Data classes

### `SubtitleCue`

```python
@dataclass(frozen=True)
class SubtitleCue:
    index: int          # block index (as parsed from SRT)
    start: str          # normalized timestamp "HH:MM:SS,mmm"
    end: str            # normalized timestamp "HH:MM:SS,mmm"
    text: str           # subtitle text (may contain \n)
```

### `DubSegment`

```python
@dataclass(frozen=True)
class DubSegment:
    index: int
    start: str
    end: str
    text: str
    audio_path: Path    # deterministic: {audio_dir}/{index:04d}-{language}.wav
```

### `DubPlan`

```python
@dataclass(frozen=True)
class DubPlan:
    source_media: Path
    language: str
    segments: list[DubSegment]
```

______________________________________________________________________

## Subtitle functions

### `normalize_timestamp(value: str) -> str`

Convert a loose SRT timestamp to canonical `HH:MM:SS,mmm`.
Raises `ValueError` if the input does not match the SRT timestamp pattern.

### `parse_srt(text: str) -> list[SubtitleCue]`

Parse SRT text (any line ending) into cues. Blocks that lack a `-->` separator are skipped.

### `format_srt(cues: list[SubtitleCue]) -> str`

Serialize cues to SRT text with consecutive 1-based block indices.

### `repair_srt(text: str) -> str`

Equivalent to `format_srt(parse_srt(text))`.

### `repair_subtitles(text: str) -> str`

Public-API alias for `repair_srt`. Prefer this name in application code.

### `subtitle_transcript(text: str) -> str`

Extract plain text from SRT, one cue per line, no timestamps.

______________________________________________________________________

## Dubbing functions

### `create_dub_plan(source_media, subtitles, *, language, audio_dir) -> DubPlan`

```python
def create_dub_plan(
    source_media: str | Path,
    subtitles: str,
    *,
    language: str = "en",
    audio_dir: str | Path = "dub-audio",
) -> DubPlan: ...
```

Parse `subtitles` as SRT and build a `DubPlan` mapping each cue to a deterministic
audio path `{audio_dir}/{index:04d}-{language}.wav`. Pure data — no I/O.

### `dub_plan(source_media, subtitles, *, language, audio_dir) -> DubPlan`

Thin wrapper over `create_dub_plan` exposed at the top-level API.

______________________________________________________________________

## Audio verbs

```python
transcribe(audio_path, *, tool="asr-whispercpp", text_out=None, preprocess=False, overwrite=False, **options)
translate(audio_path, *, tool="asr-whispercpp", text_out=None, overwrite=False, **options)
synthesize(text, output_path=None, *, tool="tts-kokoro-fp16-onnx", overwrite=False, **options)
diarize(audio_path, output_dir=None, *, tool="diarize-native", overwrite=False, **options)
restore(input_path, *args)
```

Each verb returns a `subprocess.CompletedProcess`. Check `.returncode` for a child failure.

For the four audioflexy verbs, extra options become `--name=value` flags.
A flag that could override a wrapper argument raises `ValueError`, including
Fire shortcuts such as `o` for `output` and `f` for `force`. An existing output
raises `FileExistsError` unless `overwrite=True`. An output that aliases the
input, including a hard link, is refused even with overwrite enabled.

`transcribe`, `translate` and `diarize` derive default output names from
`audio_path` before following input symlinks.

`diarize` resolves `output_dir` once, following symlinks. Before starting the
native adapter, it checks that `report.json`, `native.json` and `engine.log`
resolve to distinct paths inside it. It checks all destinations again before moving
any files and rejects symlinks in staged results. If publication fails, the
exception includes the absolute staging path. On interruption, `diarize` also
prints that path to stderr and re-raises `KeyboardInterrupt`. Files already
moved stay in place.

`restore` forwards `args` to `vexy-speakup run`, which controls its own output
and accepts `--force` to replace an existing file.
