# GuavaDoctor report: tone\_minus23.wav

- Execution: **complete** (mode: full)
- Expectations: **not_requested**
- Review: **clear**
- Findings: 0 error, 0 warning, 0 info

## Media

- Container: wav, 1920044 bytes
- Duration: container 10.0 s, measured 10.0 s

| Stream | Type | Codec | Details |
|---:|---|---|---|
| 0 | audio | pcm\_s16le | 2 channel(s), 48000 Hz |

## Findings

No findings within the checked scope.

## Audio measurements

- Integrated loudness: -23.0 LUFS
- Loudness range: 0.0 LU
- True peak: -23.0 dBTP
- Sample peak: -23.0 dBFS
- Objective measurements only. Whether these values are suitable depends on the delivery target; they are not findings and do not indicate a defect by themselves.

## Scope

| Check | Status | Reason |
|---|---|---|
| media.probe | completed |  |
| video.decode | not_applicable | NO_VIDEO_STREAM |
| audio.decode | completed |  |
| video.black | not_applicable | NO_VIDEO_STREAM |
| video.freeze | not_applicable | NO_VIDEO_STREAM |
| audio.silence | completed |  |
| audio.loudness | completed |  |

No findings does not mean that the media is free of defects.

GuavaDoctor 0.1.0, FFmpeg 8.0-full\_build-www.gyan.dev. Developed by ShinyGuava, https://shinyguava.com/
