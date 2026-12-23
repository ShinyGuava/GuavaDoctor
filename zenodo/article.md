# GuavaDoctor: Requirement-Based Media Verification for AI Agents

**Technical Report, Version 1.0**

ShinyGuava, https://shinyguava.com/

23 December 2026

Published on Zenodo: https://doi.org/10.5281/zenodo.25552284

Software described: GuavaDoctor 0.1.0, https://doi.org/10.5281/zenodo.25551995

This report has not been peer reviewed. License: CC BY 4.0.

## Abstract

AI agents can render and transcode video, but a command that finishes without an error does not show that the result
is what the user asked for. GuavaDoctor [5] is a small open-source command line tool that decodes a local media file with
FFmpeg, measures black, frozen and silent segments, loudness and peaks, and compares the file with stated requirements.
Its report separates confirmed violations, possible problems and unverified items. On 20 synthetic samples, all 15
planted segments that were at least as long as the default thresholds were found, with boundary errors of at most 5 ms
and no unexpected segments. These samples are simple and were made with FFmpeg, so the result shows that the tool works
as intended; it does not estimate accuracy on real-world media.

## 1. Problem

FFmpeg already provides detectors for black pictures, frozen pictures and silence, and an EBU R 128 loudness meter [1, 3].
An agent that uses them directly must choose the filters and thresholds, parse their output, close segments that last
until the end of the file, and decide what a measurement means. The last step is easy to get wrong: a black segment may
be a rendering fault or an intended pause, and a check that did not run may be mistaken for one that passed.

GuavaDoctor fixes the detection procedure and makes the interpretation explicit. This report describes version 0.1.0 and
a functional evaluation on synthetic samples. The detectors themselves are FFmpeg's; GuavaDoctor adds the procedure
around them, the comparison with requirements, and the report.

## 2. Method

GuavaDoctor is written in Python and uses only the standard library, with FFmpeg and FFprobe as external programs. It runs
locally and needs no AI model, GPU or paid service. It opens the input for reading only.

**Probing.** FFprobe supplies the container, streams, display size after rotation, average frame rate and declared
duration. One video and one audio stream are selected, preferring default streams and never cover art. Other streams
are listed as not covered.

**Decoding and detection.** Each selected stream is decoded to its end in its own FFmpeg process, so a failure in one
does not remove the results of the other. Segment events are read from frame metadata.

| Measurement | FFmpeg filter | Default setting |
|---|---|---|
| Black | `blackdetect` | 0.5 s, pixel threshold 0.10, picture ratio 0.98 |
| Freeze | `freezedetect` | 2 s, -60 dB |
| Silence | `silencedetect` | 2 s, -60 dB, all channels |
| Loudness and peaks | `ebur128` | Integrated loudness, loudness range, true peak, sample peak |

A segment still open when the stream ends is closed at the last decoded time. A frozen segment inside a black segment is
linked to it and not counted again.

**Requirements.** Users can state the duration, display size, average frame rate, presence of audio, and the longest
black, frozen or silent segment allowed. If a limit is shorter than the default detection threshold, the threshold is
lowered to match.

**Interpretation.** Without a stated limit, a segment is a *possible* problem. Exceeding a limit is a *confirmed*
violation. Loudness and peaks are always reported as measurements, never as problems. Execution, requirements and review
each have their own status, and a requirement that could not be verified is `unknown` rather than passed.

| Status | Question answered | Values |
|---|---|---|
| Execution | Did the planned checks finish? | complete, partial, failed |
| Expectation | Were the stated requirements met? | pass, fail, unknown, not requested |
| Review | Does anything need attention? | clear, review required, unknown |

**Output.** The result is a JSON report with a published schema, and a Markdown summary generated from it. Findings carry
time ranges, measured values and a written recommendation. When an output folder is given, up to 12 evidence frames are
saved. Exit codes let scripts tell a failed requirement from an incomplete check. A skill file (`SKILL.md`) tells an agent
how to run the tool and how to read these results.

### Example

The sample `combined.mp4` contains black at 1-3 s, a held frame at 5-8 s and silence at 6-9 s. It was checked with the
requirements that audio is present and that no black segment lasts longer than 1 s. The main findings were:

| Finding | Severity | Time range |
|---|---|---|
| `EXPECTED_MAX_BLACK_EXCEEDED` | error, confirmed | 1.000-3.000 s |
| `VIDEO_FREEZE_SEGMENT` | warning, possible | 5.000-8.000 s |
| `AUDIO_SILENCE_SEGMENT` | warning, possible | 6.003-9.000 s |

Only the black segment is a confirmed violation, because only that limit was stated.

## 3. Evaluation

**Data.** The GuavaDoctor Media Diagnostics Dataset [4] has 16 video and 4 audio files, about 8 to 10 s long before one was
deliberately truncated. They were generated from a moving test pattern and mathematical tones. The ground truth comes
from the construction parameters. The dataset includes a control sample, planted segments in the middle and at the end,
a rotated file, a truncated file, files that violate example requirements, and reference tones.

**Procedure.** `scripts/evaluate_dataset.py` ran each file once in full mode with default thresholds. It compared the
report with the annotations and the SHA-256 checksum of each file before and after the run. The environment was Windows 11
(build 26100), Python 3.11.9 and FFmpeg 8.0 (gyan.dev full build). The raw results are in `evaluation/results.json`.

**Segments.**

| Type | Planted | Found | Below default threshold | Unexpected | Largest boundary error |
|---|---:|---:|---:|---:|---:|
| Black | 3 | 3 | 0 | 0 | 0.000 s |
| Freeze | 7 | 7 | 0 | 0 | 0.000 s |
| Silence | 6 | 5 | 1 | 0 | 0.005 s |

Three of the seven frozen segments are the black segments, which are also unchanging. The silence that was not reported
lasts 1.5 s, less than the 2 s default. It is reported when the user sets a limit of 1 s; the test suite covers this.
The silence boundary errors occur in AAC files.

**Reference tones.** FFmpeg reports these values to one decimal place.

| Sample | Quantity | Reference | Measured |
|---|---|---:|---:|
| 997 Hz, -23 dBFS | Integrated loudness | -23.0 LUFS | -23.0 LUFS |
| | True peak | -23.0 dBTP | -23.0 dBTP |
| 997 Hz, -6 dBFS | Integrated loudness | -6.0 LUFS | -6.0 LUFS |
| | True peak | -6.0 dBTP | -6.0 dBTP |
| 12 kHz intersample peak | Sample peak | -9.03 dBFS | -9.0 dBFS |
| | True peak | -6.02 dBTP | -6.0 dBTP |

The loudness references follow from the ITU-R BS.1770 definition [2] for equal sine waves in two channels.

**Other results.** Media information matched the annotations for all 20 files, using a duration tolerance of 0.1 s; the
duration of the truncated file was not compared. The requirement results were correct for all files. A decoding error
was reported for the truncated file and for no other. All 20 files were unchanged after the run.

## 4. Limitations

- The dataset is small and synthetic, with hard edges, pure black and digital silence. It contains no fades, film grain,
  camera noise or near-black scenes. Error rates for real media are unknown.
- FFmpeg was used for both generation and detection, so the two are not fully independent.
- The default thresholds are practical starting values, not the result of an optimisation.
- The test covered one computer, one operating system and one FFmpeg build. Linux and macOS were not tested.
- Whether agents make fewer mistakes with GuavaDoctor than with FFmpeg alone was not measured.
- The absence of decoding errors does not prove that a file is complete.

## 5. Availability

| Item | Location | License |
|---|---|---|
| Software, version 0.1.0 (archived) | https://doi.org/10.5281/zenodo.25551995 | Apache-2.0 |
| Source code | https://github.com/ShinyGuava/GuavaDoctor | Apache-2.0 |
| Dataset media and annotations | https://huggingface.co/datasets/ShinyGuava/GuavaDoctor-Media-Diagnostics | CC BY 4.0 |
| Dataset generator script | Included with the source code and the dataset | Apache-2.0 |

The DOI above identifies version 0.1.0 specifically, which is release `v0.1.0` in the source repository. After installing
GuavaDoctor, run `python dataset/generate_dataset.py` and `python scripts/evaluate_dataset.py` in the source folder to
repeat the evaluation. Another FFmpeg version may produce different files and slightly different values.

## References

1. FFmpeg developers. FFmpeg Filters Documentation. https://ffmpeg.org/ffmpeg-filters.html
2. ITU-R. Recommendation BS.1770: Algorithms to measure audio programme loudness and true-peak audio level.
   https://www.itu.int/rec/R-REC-BS.1770
3. EBU. R 128: Loudness normalisation and permitted maximum level of audio signals. https://tech.ebu.ch/publications/r128
4. ShinyGuava (2026). GuavaDoctor Media Diagnostics Dataset. Hugging Face, revision `68742a9`.
   https://huggingface.co/datasets/ShinyGuava/GuavaDoctor-Media-Diagnostics
5. ShinyGuava (2026). GuavaDoctor: local media verification and diagnostics for AI agents (version 0.1.0). Zenodo.
   https://doi.org/10.5281/zenodo.25551995
