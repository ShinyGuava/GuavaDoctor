"""Default thresholds, finding codes and recommendation texts."""

RULESET = "1"

DEFAULTS = {
    "black": {"min_duration_s": 0.5, "pixel_threshold": 0.10, "picture_ratio": 0.98},
    "freeze": {"min_duration_s": 2.0, "noise_db": -60},
    "silence": {"min_duration_s": 2.0, "noise_db": -60},
    "duration_consistency_tolerance_s": 0.5,
}
# Smallest silence that is meaningful to measure; shorter gaps are ordinary zero crossings.
MIN_SILENCE_S = 0.01
# A freeze lying inside a black segment (within this margin) is not reported twice.
OVERLAP_MARGIN_S = 0.1
# Limits are compared with this allowance for timestamp rounding.
LIMIT_EPSILON_S = 0.001

SEGMENTS = {
    "black": {
        "code": "VIDEO_BLACK_SEGMENT", "check": "video.black", "method": "ffmpeg.blackdetect",
        "message": "A black segment was measured.",
        "impact": "Viewers see a black screen during this time range. It may be intentional.",
        "recommendation": "Look at the evidence frame and ask whether the black segment is intended. "
                          "If not, check the source clip, transition or render step at this time "
                          "range, then render to a new file and check again.",
    },
    "freeze": {
        "code": "VIDEO_FREEZE_SEGMENT", "check": "video.freeze", "method": "ffmpeg.freezedetect",
        "message": "A segment without visible picture change was measured.",
        "impact": "The picture does not move during this time range. Still images and title cards "
                  "look the same to this check.",
        "recommendation": "Ask whether a still picture is intended here. If not, check for a source "
                          "clip shorter than its slot, dropped frames or a stalled generation step, "
                          "then render to a new file and check again.",
    },
    "silence": {
        "code": "AUDIO_SILENCE_SEGMENT", "check": "audio.silence", "method": "ffmpeg.silencedetect",
        "message": "A segment with all channels silent was measured.",
        "impact": "Nothing is audible during this time range. It may be intentional.",
        "recommendation": "Ask whether the silence is intended. If not, check that the audio clip "
                          "covers this time range and is not muted, then export to a new file and "
                          "check again.",
    },
}

UNREADABLE_RECOMMENDATION = (
    "Confirm that the file finished writing or downloading, then export or download it again.")
DECODE_RECOMMENDATION = (
    "Render or download the file again and compare. If a new copy shows the same errors, check the "
    "source material and encoder settings.")
DURATION_RECOMMENDATION = (
    "Check whether the export was interrupted, or remux to a new file so that the container duration "
    "is rewritten.")

EXPECTED = {
    "duration": ("EXPECTED_DURATION_MISMATCH", "The duration differs from the expected value.",
                 "Check the timeline length and the render range, then render to a new file."),
    "width": ("EXPECTED_WIDTH_MISMATCH", "The display width differs from the expected value.",
              "Check the output resolution and rotation settings, then render to a new file."),
    "height": ("EXPECTED_HEIGHT_MISMATCH", "The display height differs from the expected value.",
               "Check the output resolution and rotation settings, then render to a new file."),
    "fps": ("EXPECTED_FPS_MISMATCH", "The average frame rate differs from the expected value.",
            "Check the output frame rate setting, then render to a new file."),
    "audio": ("EXPECTED_AUDIO_MISMATCH", "The presence of an audio stream differs from the expectation.",
              "Check whether the audio track is included in the export or stream mapping, then export "
              "to a new file."),
    "max_black_duration": ("EXPECTED_MAX_BLACK_EXCEEDED",
                           "The longest black segment exceeds the declared limit.",
                           "Check the source clip or render step at this time range, then render to a "
                           "new file."),
    "max_freeze_duration": ("EXPECTED_MAX_FREEZE_EXCEEDED",
                            "The longest frozen segment exceeds the declared limit.",
                            "Check the length of the source clip and the render step at this time "
                            "range, then render to a new file."),
    "max_silence_duration": ("EXPECTED_MAX_SILENCE_EXCEEDED",
                             "The longest silent segment exceeds the declared limit.",
                             "Check audio clip coverage and mute settings at this time range, then "
                             "export to a new file."),
}

LOUDNESS_NOTE = (
    "Objective measurements only. Whether these values are suitable depends on the delivery target; "
    "they are not findings and do not indicate a defect by themselves.")
