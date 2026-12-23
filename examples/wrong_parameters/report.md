# GuavaDoctor report: wrong\_parameters.mp4

- Execution: **complete** (mode: full)
- Expectations: **fail**
- Review: **review_required**
- Findings: 4 error, 0 warning, 0 info

## Media

- Container: mov,mp4,m4a,3gp,3g2,mj2, 564822 bytes
- Duration: container 8.0 s, measured 8.0 s

| Stream | Type | Codec | Details |
|---:|---|---|---|
| 0 | video | h264 | 480x270 display, 25/1 fps average, rotation 0 |
| 1 | audio | aac | 2 channel(s), 48000 Hz |

## Expectations

| Requirement | Expected | Actual | Status |
|---|---|---|---|
| duration | 10.0 | 8.0 | fail |
| width | 640 | 480 | fail |
| height | 360 | 270 | fail |
| fps | 30.0 | 25.0 | fail |

## Findings

### F001 EXPECTED_DURATION_MISMATCH (error, confirmed)

- Where: whole file
- The duration differs from the expected value.
- Measured: expected=10.0, actual=8.0
- Impact: The file does not meet the stated requirement.
- Recommendation: Check the timeline length and the render range, then render to a new file.

### F002 EXPECTED_WIDTH_MISMATCH (error, confirmed)

- Where: whole file
- The display width differs from the expected value.
- Measured: expected=640, actual=480
- Impact: The file does not meet the stated requirement.
- Recommendation: Check the output resolution and rotation settings, then render to a new file.

### F003 EXPECTED_HEIGHT_MISMATCH (error, confirmed)

- Where: whole file
- The display height differs from the expected value.
- Measured: expected=360, actual=270
- Impact: The file does not meet the stated requirement.
- Recommendation: Check the output resolution and rotation settings, then render to a new file.

### F004 EXPECTED_FPS_MISMATCH (error, confirmed)

- Where: whole file
- The average frame rate differs from the expected value.
- Measured: expected=30.0, actual=25.0
- Impact: The file does not meet the stated requirement.
- Recommendation: Check the output frame rate setting, then render to a new file.

## Audio measurements

- Integrated loudness: -16.9 LUFS
- Loudness range: 1.1 LU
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
