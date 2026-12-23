---
pretty_name: GuavaDoctor Media Diagnostics Dataset
license: cc-by-4.0
language:
- en
size_categories:
- n<1K
tags:
- video
- audio
- synthetic
- media-diagnostics
- black-frame-detection
- freeze-detection
- silence-detection
- loudness
- ffmpeg
configs:
- config_name: default
  data_files:
  - split: test
    path: annotations.json
---

# GuavaDoctor Media Diagnostics Dataset

Twenty short synthetic media files with known technical events, for testing tools that detect black pictures, frozen
pictures, silence, damaged files and wrong media parameters, or that measure loudness and peaks. You can use it with
any detector; [GuavaDoctor](https://github.com/ShinyGuava/GuavaDoctor) is not required.

Developed by ShinyGuava, https://shinyguava.com/

## Contents

| File | Planted property |
|---|---|
| `normal_av.mp4` | None; control sample |
| `black_middle.mp4`, `black_end.mp4` | Black at 3-6 s; at 7-10 s |
| `freeze_middle.mp4`, `freeze_end.mp4` | Held frame at 4-7 s; at 7-10 s |
| `static_picture.mp4` | Still picture throughout, as in a title card |
| `silence_middle.mp4`, `silence_end.mp4` | Silence at 3-6 s; at 7-10 s |
| `silence_short.mp4` | Silence at 4-5.5 s |
| `silence_full.mp4`, `no_audio.mp4` | Silent audio stream; no audio stream |
| `combined.mp4` | Black at 1-3 s, held frame at 5-8 s, silence at 6-9 s |
| `wrong_parameters.mp4` | 480x270, 25 fps, 8 s against a requirement of 640x360, 30 fps, 10 s |
| `ntsc_rate.mp4` | 30000/1001 fps against a requirement of 30 fps |
| `rotated.mp4` | Coded as 640x360, displayed as 360x640 |
| `truncated.mp4` | File cut to 60 % of its bytes |
| `tone_minus23.wav`, `tone_minus6.wav` | 997 Hz stereo sine at -23 and -6 dBFS |
| `tone_intersample_peak.wav` | True peak 3.01 dB above the sample peak |
| `audio_silence_middle.wav` | Audio only, silence at 3-6 s |

Unless stated otherwise, video is H.264, 640x360, 30 fps and 10 s, with stereo AAC at 48 kHz. WAV files are 16-bit PCM
at 48 kHz.

## Annotations

`annotations.json` is a list with one record per file:

| Field | Meaning |
|---|---|
| `file_name`, `sha256`, `size_bytes` | Path relative to this folder, and identity |
| `description` | What the sample contains |
| `media` | True display size, average frame rate, duration and presence of audio |
| `segments.black`, `.freeze`, `.silence` | Planted segments with `start_s` and `end_s` |
| `audio_reference` | Reference loudness (LUFS), sample peak (dBFS) and true peak (dBTP), or null |
| `damaged` | Whether the file was damaged on purpose |
| `requirements`, `violated_requirements` | An example delivery requirement and the keys that the file violates |

A segment starts at the timestamp of its first affected frame and ends at the timestamp of the first frame after it. A
black picture is also unchanging, so each black segment appears under `freeze` with `inside_black: true`. The value is
null where no reference applies, such as the duration of the truncated file.

```python
import json
from pathlib import Path

root = Path("path/to/this/dataset")
for record in json.loads((root / "annotations.json").read_text(encoding="utf-8")):
    print(root / record["file_name"], record["segments"])
```

## How it was made

`generate_dataset.py` builds every sample with FFmpeg from the `testsrc2` test pattern and mathematical tones. The
annotations come from the construction parameters, not from a detector's output. The published files were made with
FFmpeg 8.0 on Windows 11. To rebuild them, run `python generate_dataset.py --out new_folder` with FFmpeg (including
libx264) on `PATH`. Another FFmpeg version may produce different bytes and checksums, with the same planted events.

The loudness references follow from ITU-R BS.1770: a 997 Hz sine at the same level in both stereo channels has an
integrated loudness in LUFS equal to its peak level in dBFS.

## Limitations

- The samples are synthetic, short and few. They suit functional tests, not estimates of real-world accuracy.
- Events have hard edges and pure black or digital silence. Fades, noise, grain and near-black scenes are not covered.
- AAC encoding can move silence boundaries by a few milliseconds.
- One codec family is used, and there is no variable frame rate sample.
- FFmpeg made the files, so results of FFmpeg-based detectors are not fully independent.

The files contain no people, speech, music, third-party footage or personal data.

## License and citation

Media and annotations: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). `generate_dataset.py`: Apache-2.0.

To cite the dataset:

> ShinyGuava (2026). GuavaDoctor Media Diagnostics Dataset. Hugging Face. https://huggingface.co/datasets/ShinyGuava/GuavaDoctor-Media-Diagnostics

The published evaluation used dataset revision `68742a97fc97be20bfd9767db9a1e1f4a94a02a3`.

## Related resources

- Source code: [GitHub](https://github.com/ShinyGuava/GuavaDoctor)
- Developer: [ShinyGuava](https://shinyguava.com/)
- Software, version 0.1.0: ShinyGuava (2026). *GuavaDoctor: local media verification and diagnostics for AI agents*.
  Zenodo. [https://doi.org/10.5281/zenodo.25551995](https://doi.org/10.5281/zenodo.25551995)
- Technical report, version 1.0: ShinyGuava (2026). *GuavaDoctor: Requirement-Based Media Verification for AI Agents*.
  Zenodo. [https://doi.org/10.5281/zenodo.25552284](https://doi.org/10.5281/zenodo.25552284)

These DOIs identify the software and the technical report. The dataset itself has no DOI; cite it by its Hugging Face
address and revision.
