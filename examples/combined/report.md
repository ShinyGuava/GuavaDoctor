# GuavaDoctor report: combined.mp4

- Execution: **complete** (mode: full)
- Expectations: **fail**
- Review: **review_required**
- Findings: 1 error, 2 warning, 2 info

## Media

- Container: mov,mp4,m4a,3gp,3g2,mj2, 611136 bytes
- Duration: container 10.0 s, measured 10.0 s

| Stream | Type | Codec | Details |
|---:|---|---|---|
| 0 | video | h264 | 640x360 display, 30/1 fps average, rotation 0 |
| 1 | audio | aac | 2 channel(s), 48000 Hz |

## Expectations

| Requirement | Expected | Actual | Status |
|---|---|---|---|
| audio | present | present | pass |
| max\_black\_duration | 1.0 | 2.0 | fail |

## Findings

### F001 VIDEO_BLACK_SEGMENT (info)

- Where: 1.000-3.000 s
- A black segment was measured.
- Measured: duration_s=2.0, closed_at_end_of_stream=False
- Related: F002, F005
- Evidence: [frames/F005.jpg](frames/F005.jpg)

### F002 VIDEO_FREEZE_SEGMENT (info)

- Where: 1.000-3.000 s
- A segment without visible picture change was measured. It lies inside a black segment and is not counted separately.
- Measured: duration_s=2.0, closed_at_end_of_stream=False
- Related: F001
- Evidence: [frames/F005.jpg](frames/F005.jpg)

### F003 VIDEO_FREEZE_SEGMENT (warning, possible)

- Where: 5.000-8.000 s
- A segment without visible picture change was measured.
- Measured: duration_s=3.0, closed_at_end_of_stream=False
- Impact: The picture does not move during this time range. Still images and title cards look the same to this check.
- Recommendation: Ask whether a still picture is intended here. If not, check for a source clip shorter than its slot, dropped frames or a stalled generation step, then render to a new file and check again.
- Evidence: [frames/F003.jpg](frames/F003.jpg)

### F004 AUDIO_SILENCE_SEGMENT (warning, possible)

- Where: 6.003-9.000 s
- A segment with all channels silent was measured.
- Measured: duration_s=2.997, closed_at_end_of_stream=False
- Impact: Nothing is audible during this time range. It may be intentional.
- Recommendation: Ask whether the silence is intended. If not, check that the audio clip covers this time range and is not muted, then export to a new file and check again.

### F005 EXPECTED_MAX_BLACK_EXCEEDED (error, confirmed)

- Where: 1.000-3.000 s
- The longest black segment exceeds the declared limit.
- Measured: expected=1.0, actual=2.0
- Impact: The file does not meet the stated requirement.
- Recommendation: Check the source clip or render step at this time range, then render to a new file.
- Related: F001
- Evidence: [frames/F005.jpg](frames/F005.jpg)

## Audio measurements

- Integrated loudness: -17.4 LUFS
- Loudness range: 11.2 LU
- True peak: -13.9 dBTP
- Sample peak: -13.9 dBFS
- Objective measurements only. Whether these values are suitable depends on the delivery target; they are not findings and do not indicate a defect by themselves.

## Scope

| Check | Status | Reason |
|---|---|---|
| media.probe | completed |  |
| video.decode | completed |  |
| audio.decode | completed |  |
| video.black | completed |  |
| video.freeze | completed |  |
| audio.silence | completed |  |
| audio.loudness | completed |  |

No findings does not mean that the media is free of defects.

GuavaDoctor 0.1.0, FFmpeg 8.0-full\_build-www.gyan.dev. Developed by ShinyGuava, https://shinyguava.com/
