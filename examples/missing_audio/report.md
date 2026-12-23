# GuavaDoctor report: no\_audio.mp4

- Execution: **complete** (mode: full)
- Expectations: **fail**
- Review: **review_required**
- Findings: 1 error, 0 warning, 0 info

## Media

- Container: mov,mp4,m4a,3gp,3g2,mj2, 996240 bytes
- Duration: container 10.0 s, measured 10.0 s

| Stream | Type | Codec | Details |
|---:|---|---|---|
| 0 | video | h264 | 640x360 display, 30/1 fps average, rotation 0 |

## Expectations

| Requirement | Expected | Actual | Status |
|---|---|---|---|
| audio | present | absent | fail |

## Findings

### F001 EXPECTED_AUDIO_MISMATCH (error, confirmed)

- Where: whole file
- The presence of an audio stream differs from the expectation.
- Measured: expected=present, actual=absent
- Impact: The file does not meet the stated requirement.
- Recommendation: Check whether the audio track is included in the export or stream mapping, then export to a new file.

## Scope

| Check | Status | Reason |
|---|---|---|
| media.probe | completed |  |
| video.decode | completed |  |
| audio.decode | not_applicable | NO_AUDIO_STREAM |
| video.black | completed |  |
| video.freeze | completed |  |
| audio.silence | not_applicable | NO_AUDIO_STREAM |
| audio.loudness | not_applicable | NO_AUDIO_STREAM |

No findings does not mean that the media is free of defects.

GuavaDoctor 0.1.0, FFmpeg 8.0-full\_build-www.gyan.dev. Developed by ShinyGuava, https://shinyguava.com/
