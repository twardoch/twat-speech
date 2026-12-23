# CLI Reference

`twat-speech` ships a [Fire](https://github.com/google/python-fire)-based CLI. Invoke it via:

```bash
python -m twat_speech <command> [args]
# or, after pip install:
twat-speech <command> [args]
```

## Commands

### `version`

Print the installed package version.

```bash
twat-speech version
# 3.0.0
```

Dedicated entry point: `twat-speech-version`

______________________________________________________________________

### Audio verbs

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

- Other flags go to the adapter, e.g. `--lang=pl`, `--package=medium`, `--voice=af_heart`.
  See `vafx tools list` and `vafx tools run asr TOOL --help`.
- `--preprocess` (transcribe) feeds the adapter a temporary 16 kHz copy.
- These four verbs refuse existing outputs unless you pass `--overwrite`. Both
  `--overwrite` and `--preprocess` accept `true` or `false` in any case.
  Even with overwrite enabled, an output cannot be another name for the input.
- `diarize` follows symlinks in the output directory you choose. Each result
  must resolve to a distinct file inside that directory. If publication stops,
  the CLI prints the absolute path to the remaining results on stderr. Files
  already moved stay in place. Pressing Ctrl+C during publication exits with
  status 130.
- `restore INPUT [ARGS...]` forwards arguments to `vexy-speakup run` on macOS
  (install the `speakup` extra). Use Speakup's `--force` to replace an existing
  output. The wrapper's `--overwrite` option does not apply to `restore`.
- The exit status is the child's (128 + N if a signal ended it).

```bash
twat-speech transcribe interview.wav --lang=pl
twat-speech translate interview.wav --tool=asr-indexecho --target=es  # Mandarin source only
twat-speech tts "Hello world" hello.wav
twat-speech diarize interview.wav turns
twat-speech restore interview.wav -o clean.wav
```

Each verb also has an entry point: `twat-speech-transcribe`, `-translate`, `-tts`, `-diarize`, `-restore`.

______________________________________________________________________

### `repair-srt`

Read an SRT file, normalize timestamps and block indices, write repaired output.

```
twat-speech repair-srt INPUT_PATH [OUTPUT_PATH] [--overwrite]
```

| Argument      | Type  | Default  | Description                                      |
| ------------- | ----- | -------- | ------------------------------------------------ |
| `input_path`  | `str` | required | Input `.srt` file                                |
| `output_path` | `str` | `None`   | Write repaired SRT here; omit to print to stdout |

Dedicated entry point: `twat-speech-repair-srt`

______________________________________________________________________

### `dub`

Create a dubbing plan from a media file and an SRT subtitle file, printed as JSON.

```
twat-speech dub MEDIA SRT [--language LANG] [--audio-dir DIR]
```

| Argument      | Type  | Default       | Description                              |
| ------------- | ----- | ------------- | ---------------------------------------- |
| `media`       | `str` | required      | Source media path                        |
| `srt`         | `str` | required      | SRT subtitle file path                   |
| `--language`  | `str` | `"en"`        | Target dubbing language code             |
| `--audio-dir` | `str` | `"dub-audio"` | Output directory for segment audio files |

Dedicated entry point: `twat-speech-dub`

______________________________________________________________________

### `subtitle-transcript`

Extract plain transcript text from an SRT file (one line per cue, no timestamps).

```
twat-speech subtitle-transcript INPUT_PATH
```

| Argument     | Type  | Default  | Description       |
| ------------ | ----- | -------- | ----------------- |
| `input_path` | `str` | required | Input `.srt` file |

Dedicated entry point: `twat-speech-subtitle-transcript`
