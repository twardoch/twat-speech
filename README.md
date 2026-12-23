# twat-speech

`twat-speech` is the speech-domain plugin for the [`twat`](https://github.com/twardoch/twat) ecosystem. It provides:

- **Subtitle repair** — parse and normalize broken SRT files
- **Transcript extraction** — pull plain text from SRT without timestamps
- **Speech verbs** — transcribe, translate, speak, diarize and restore audio
- **Dubbing plans** — build deterministic segment-to-audio-path mappings from SRT cues

## Ecosystem boundaries

```
vexy-audioflexy, vexy-speakup   ← engines
twat_audio                      ← runs them; audio-file transforms
twat_speech                     ← speech verbs, subtitles, transcripts, dubbing plans
```

`twat_audio` is a core dependency; no engine is imported into the Python process.

## Install

```bash
pip install twat-speech
pip install "twat-speech[speakup]"   # restore, macOS only
```

## Python API

```python
from twat_speech import (
    repair_subtitles,
    subtitle_transcript,
    parse_srt, format_srt, normalize_timestamp,
    dub_plan, create_dub_plan,
    DubPlan, DubSegment, SubtitleCue,
    transcribe, translate, synthesize, diarize, restore,
)

# Repair a broken SRT file (no provider needed)
fixed = repair_subtitles(open("captions.srt").read())

# Extract plain transcript
plain = subtitle_transcript(fixed)

# Build a dubbing plan (pure data, no network calls)
plan = dub_plan("movie.mp4", fixed, language="de", audio_dir="dub-audio")
for seg in plan.segments:
    print(seg.index, seg.audio_path, seg.text)

# Transcribe audio into speech.txt
status = transcribe("speech.wav").returncode
# Again, from a temporary 16 kHz copy:
transcribe("speech.wav", preprocess=True, overwrite=True)

# Synthesize speech into hello.wav
synthesize("Hello world", "hello.wav")
```

## CLI

```bash
# Show all subcommands
python -m twat_speech --help

# Repair an SRT file
python -m twat_speech repair-srt captions.srt captions.fixed.srt

# Extract plain transcript from SRT
python -m twat_speech subtitle-transcript captions.srt

# Build a dubbing plan (prints JSON)
python -m twat_speech dub movie.mp4 captions.srt --language de --audio-dir dub-audio

# Print version
python -m twat_speech version
```

Use full option names such as `--overwrite=false`. The launcher rejects one-letter
shortcuts and repeated options before running a command. Use `-h` or `--help` for
help. Everything after `--` is literal, including text that starts with a dash.

Dedicated entry points are also installed: `twat-speech`, `twat-speech-transcribe`, `twat-speech-tts`, `twat-speech-translate`, `twat-speech-diarize`, `twat-speech-restore`, `twat-speech-repair-srt`, `twat-speech-dub`, `twat-speech-subtitle-transcript`, `twat-speech-version`.

## Audio verbs

`transcribe`, `translate`, `diarize` and `tts` run one
[vexy-audioflexy](https://github.com/vexyart/vexy-audioflexy) adapter through `twat_audio`
(`vafx` from `PATH`, else `uvx`). Running an adapter may install its dependencies and
download models.

| Verb | Default `--tool` | Default output |
| --- | --- | --- |
| `transcribe AUDIO` | `asr-whispercpp` | `AUDIO` with `.txt` (`--text-out`) |
| `translate AUDIO` | `asr-whispercpp`, to English | `NAME.translation.txt` (`--text-out`) |
| `tts TEXT [OUTPUT]` | `tts-kokoro-fp16-onnx` | `speech.wav` |
| `diarize AUDIO [OUTDIR]` | `diarize-native` | `NAME-speakers/` |

Default names follow the audio path you type. If `work/interview.wav` links to
`archive/master.wav`, the defaults are `work/interview.txt`,
`work/interview.translation.txt` and `work/interview-speakers/`.

- Use `--verbose` for launcher tracebacks. Extra long options such as `--lang=pl`,
  `--package=medium` and `--voice=af_heart` go to the adapter.
  See `vafx tools list` and `vafx tools run asr TOOL --help`.
- `--preprocess` (transcribe) feeds the adapter a temporary 16 kHz copy.
- These four verbs refuse existing outputs unless you pass `--overwrite`. Both
  `--overwrite` and `--preprocess` accept `true` or `false` in any case.
  Even with overwrite enabled, an output cannot be another name for the input.
- `diarize` follows symlinks in the output directory you choose. Each result
  must resolve to a distinct file inside that directory. On every system,
  `diarize` rejects the entire batch before publishing any file if two resolved
  paths match after Unicode NFC normalization and case folding. If publication stops,
  the CLI prints the absolute path to the remaining results on stderr. Files
  already moved stay in place. Pressing Ctrl+C during publication exits with
  status 130.
- `restore INPUT -- ARGS...` forwards arguments to `vexy-speakup run` on macOS
  (install the `speakup` extra). Use Speakup's `--force` to replace an existing
  output. The wrapper's `--overwrite` option does not apply to `restore`.
- The exit status is the child's (128 + N if a signal ended it).

```bash
twat-speech transcribe interview.wav --lang=pl
twat-speech translate interview.wav --tool=asr-indexecho --target=es  # Mandarin source only
twat-speech tts "Hello world" hello.wav
twat-speech diarize interview.wav turns
twat-speech restore interview.wav -- -o clean.wav  # -o belongs to Speakup
```

`repair-srt INPUT OUTPUT` also refuses an existing `OUTPUT` without `--overwrite`.

## Subtitle repair details

| Problem                   | Before        | After          |
| ------------------------- | ------------- | -------------- |
| Windows line endings      | `\r\n`        | `\n`           |
| Short hour field          | `0:00:01,200` | `00:00:01,200` |
| Dot millisecond separator | `00:00:01.2`  | `00:00:01,200` |
| Short milliseconds        | `00:00:01,2`  | `00:00:01,200` |
| Non-consecutive indices   | `1, 3, 7`     | `1, 2, 3`      |

## Dubbing plan

`dub_plan` / `create_dub_plan` return a `DubPlan` — a frozen dataclass holding a list of `DubSegment` objects. Each segment carries `index`, `start`, `end`, `text`, and a deterministic `audio_path` of the form `{audio_dir}/{index:04d}-{language}.wav`. No audio is produced; the plan is a pure specification for a synthesis loop.

```python
plan = dub_plan("movie.mp4", srt_text, language="de")
# plan.segments[0].audio_path == Path("dub-audio/0001-de.wav")
```

## Development

```bash
# Run tests
uvx hatch test

# Lint + format
hatch run lint

# Type check
hatch run type-check

# Build docs (requires docs extras)
pip install "twat-speech[docs]"
mkdocs serve
```
