# twat-speech

`twat-speech` is the speech-domain plugin for the [`twat`](https://github.com/twardoch/twat) ecosystem: speech verbs run through `twat_audio`, plus subtitle repair and deterministic dubbing plans.

## What it does

| Area                      | Functions                                                    |
| ------------------------- | ------------------------------------------------------------ |
| **Subtitle repair**       | `parse_srt`, `format_srt`, `repair_srt`, `repair_subtitles`  |
| **Transcript extraction** | `subtitle_transcript`                                        |
| **Speech verbs**          | `transcribe`, `translate`, `synthesize`, `diarize`, `restore` |
| **Dubbing orchestration** | `dub_plan`, `create_dub_plan`                                |

## Ecosystem boundaries

```
vexy-audioflexy, vexy-speakup   ← engines
twat_audio                      ← runs them; audio-file transforms
twat_speech                     ← speech verbs, subtitles, transcripts, dubbing plans
```

`twat_audio` is a core dependency. Subtitle and dubbing-plan functions run no external tool.

## Quick example

```python
from twat_speech import dub_plan, repair_subtitles, synthesize, transcribe

# Fix a broken SRT file
fixed = repair_subtitles(open("captions.srt").read())

# Build a dubbing plan (no audio generated yet — purely structural)
plan = dub_plan("movie.mp4", fixed, language="de")
for seg in plan.segments:
    print(seg.index, seg.audio_path, seg.text)

transcribe("speech.wav")                  # writes speech.txt
synthesize("Hallo Welt", "hello.wav")
```
