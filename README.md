# GuavaDoctor

[![Software DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25551995.svg)](https://doi.org/10.5281/zenodo.25551995)
[![Hugging Face Dataset](https://img.shields.io/badge/Hugging%20Face-Dataset-yellow)](https://huggingface.co/datasets/ShinyGuava/GuavaDoctor-Media-Diagnostics)

**Let your AI agent verify the video it just made.**

GuavaDoctor checks a local video or audio file and reports what it measured: black, frozen and silent
segments, decoding errors, loudness and peaks, and whether the file matches your requirements. It gives
people a Markdown summary, and gives scripts and AI agents a structured JSON report and stable exit codes.

- Runs locally. No network access, telemetry, AI model or GPU.
- Needs only Python and FFmpeg.
- Opens your media for reading only, and never overwrites existing files.
- Separates confirmed problems, possible problems and things that were not checked.

Developed by [ShinyGuava](https://shinyguava.com/). Licensed under Apache-2.0.

## Example: Diagnosing a Test Video

This demonstration uses a synthetic test video with deliberately inserted black, frozen, and silent segments to
showcase GuavaDoctor's diagnostic capabilities.

A clip has a black section, a held picture and a silent section. The requirement is that no black segment
lasts longer than 1 second:

```console
guavadoctor check combined.mp4 --expect max_black_duration=1 --expect audio=present --out report
```

| Finding | Severity | Where |
|---|---|---|
| `EXPECTED_MAX_BLACK_EXCEEDED` | error, confirmed | 1.000-3.000 s |
| `VIDEO_FREEZE_SEGMENT` | warning, possible | 5.000-8.000 s |
| `AUDIO_SILENCE_SEGMENT` | warning, possible | 6.003-9.000 s |

The errors and warnings shown above are diagnostic findings in the test media, not errors in GuavaDoctor itself. An
exit code of 1 indicates that a specified media requirement was not met.

The complete reports in
[`examples`](examples) come from real runs:

- [Black, frozen and silent segments](examples/combined/report.md)
- [Wrong size, frame rate and duration](examples/wrong_parameters/report.md)
- [Missing audio track](examples/missing_audio/report.md)
- [Loudness and peak measurement](examples/loudness/report.md)

## Install

You need Python 3.11 or later, and FFmpeg with FFprobe. GuavaDoctor is installed from source; it is not
published on PyPI.

On Windows 11, in PowerShell:

```powershell
winget install Gyan.FFmpeg
```

Open a new terminal so that FFmpeg is on `PATH`. Then get the source with Git, or download it from the
[GitHub repository](https://github.com/ShinyGuava/GuavaDoctor), and install it:

```powershell
git clone https://github.com/ShinyGuava/GuavaDoctor.git
cd GuavaDoctor
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install .
.venv\Scripts\guavadoctor doctor
```

`doctor` should end its first line with `ready`. To type just `guavadoctor`, activate the environment with
`.venv\Scripts\Activate.ps1`. If FFmpeg is not on `PATH`, add `--ffmpeg-dir <folder>` to any command.

**Platforms:** tested on Windows 11 with Python 3.11 and FFmpeg 8.0. Linux and macOS have not been tested.

## Use

```console
guavadoctor doctor [--json]
guavadoctor check FILE [--mode full|quick] [--expect KEY=VALUE]... [--out FOLDER]
                       [--format json|md] [--fail-on error|warning] [--timeout SECONDS]
guavadoctor frames FILE --out FOLDER (--count N | --at SECONDS,...)
```

```console
# Readable summary in the terminal
guavadoctor check video.mp4 --format md

# Verify delivery requirements and save the reports with evidence frames
guavadoctor check video.mp4 --expect duration=30 --expect width=1920 --expect height=1080 --expect fps=30 --out result

# Metadata only, without decoding
guavadoctor check video.mp4 --mode quick

# Extract frames
guavadoctor frames video.mp4 --count 6 --out frames
guavadoctor frames video.mp4 --at 1.5,12 --out frames
```

Without `--out`, the report goes to standard output and no file is created. With `--out`, GuavaDoctor writes
`report.json`, `report.md` and up to 12 evidence frames, and refuses to replace existing ones. If a file name
starts with `-`, put `--` before it.

### Expectations

| Key | Meaning |
|---|---|
| `duration`, `duration_tolerance` | Seconds; the default tolerance is 0.1 |
| `width`, `height` | Display size in pixels, after rotation |
| `fps`, `fps_tolerance` | Average frame rate, such as `30` or `30000/1001`; the default tolerance is 0.01 |
| `audio` | `present` or `absent` |
| `max_black_duration` | Longest single black segment allowed, in seconds |
| `max_freeze_duration` | Longest single frozen segment allowed, in seconds |
| `max_silence_duration` | Longest single silent segment allowed, in seconds |

The `max_*` keys need `full` mode. A limit below the default detection threshold lowers the threshold.
A frozen segment inside a black segment does not count towards `max_freeze_duration`.

### Exit codes

| Code | Meaning |
|---:|---|
| 0 | The requested checks finished and nothing met the failure level. This is **not** a quality verdict. |
| 1 | A requirement was not met, or a finding reached the `--fail-on` level |
| 2 | Invalid arguments, input or output location |
| 3 | FFmpeg or FFprobe is missing |
| 4 | Internal error or interruption |
| 5 | The report is valid, but a check did not finish or a requirement could not be verified |

## What is checked

| Check | Default |
|---|---|
| Decoding | The main video and main audio stream, to the end |
| Black | At least 0.5 s; pixel threshold 0.10; 98 % of the picture |
| Freeze | At least 2 s; noise tolerance -60 dB |
| Silence | At least 2 s; below -60 dB in all channels |
| Loudness | Integrated loudness (LUFS), loudness range, true peak and sample peak |

A black, frozen or silent segment is reported as *possible* because it may be intentional. It becomes a
confirmed violation only when it exceeds a limit that you set. Loudness and peak values are plain
measurements and never produce a finding.

### Limits

- One local file at a time. URLs, playlists and still images are refused.
- Only one video and one audio stream are analysed; the report lists the others as not covered.
- Silence in a single channel is not reported.
- No decoding errors does not prove that a file is complete.
- GuavaDoctor suggests what to look at. It does not repair files.

## Use with an AI agent

[`skills/guavadoctor/SKILL.md`](skills/guavadoctor/SKILL.md) tells an agent when to run GuavaDoctor and how to
read the result. You can install the skill with the Skills CLI, which needs Node.js:

```bash
npx skills add ShinyGuava/GuavaDoctor
```

This command installs only the Agent Skill. It does not install the GuavaDoctor CLI, Python or FFmpeg; see
[Install](#install) for those.

Alternatively, for Claude Code, copy the `skills/guavadoctor` folder into `.claude/skills/` in your project
or your home folder. In both cases, `guavadoctor` must be on the agent's `PATH`.

The report format is defined in [`schema/report.schema.json`](schema/report.schema.json).

## Dataset and evaluation

The [GuavaDoctor Media Diagnostics Dataset](https://huggingface.co/datasets/ShinyGuava/GuavaDoctor-Media-Diagnostics)
on Hugging Face contains 20 original synthetic media samples: 16 videos and 4 audio files. It includes annotations of the
planted media problems and a script that regenerates the samples. The media and annotations are licensed under CC BY 4.0,
and the generator script under Apache-2.0. GuavaDoctor does not need the dataset to run.

The [`dataset`](dataset) folder in this repository holds the same annotations and generator, without the media files.
[`evaluation/results.json`](evaluation/results.json) holds the measured results. To reproduce them after installing:

```powershell
.venv\Scripts\python dataset\generate_dataset.py
.venv\Scripts\python scripts\evaluate_dataset.py
```

## Technical report and citation

The technical report describes the design, evaluation and limitations of GuavaDoctor 0.1.0. It has not been peer reviewed.

- **Software, version 0.1.0:** ShinyGuava (2026). *GuavaDoctor: local media verification and diagnostics for AI agents*.
  Zenodo. [https://doi.org/10.5281/zenodo.25551995](https://doi.org/10.5281/zenodo.25551995)
- **Technical report, version 1.0:** ShinyGuava (2026). *GuavaDoctor: Requirement-Based Media Verification for AI Agents*.
  Zenodo. [https://doi.org/10.5281/zenodo.25552284](https://doi.org/10.5281/zenodo.25552284)

Citation metadata for the software, report and dataset is in [`CITATION.cff`](CITATION.cff).

## Development

```powershell
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest
```

## License

Apache-2.0; see [LICENSE](LICENSE). The dataset media and annotations are CC BY 4.0. FFmpeg is separate software
under its own license; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). The licenses do not grant rights to
the ShinyGuava name.
