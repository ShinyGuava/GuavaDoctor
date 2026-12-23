"""Generate the GuavaDoctor Media Diagnostics Dataset with FFmpeg.

Every sample is synthesised from mathematical test patterns and tones. No third-party footage,
music or speech is used. Ground truth comes from the construction of each sample, not from a
detector. Usage: python generate_dataset.py [--out FOLDER] [--ffmpeg ffmpeg]
The default output folder is the one that contains this script.

Developed by ShinyGuava, https://shinyguava.com/ (SPDX-License-Identifier: Apache-2.0)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

W, H, FPS, SECONDS = 640, 360, 30, 10
FRAME = 1 / FPS
TONE = "0.2*sin(2*PI*440*t)*(0.75+0.25*sin(2*PI*0.5*t))"
X264 = ["-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p"]
AAC = ["-c:a", "aac", "-b:a", "96k"]
CLEAN = ["-map_metadata", "-1", "-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact"]


def picture(extra: str = "", size: str = f"{W}x{H}", rate: str = str(FPS), seconds: float = SECONDS):
    return ["-f", "lavfi", "-i", f"testsrc2=size={size}:rate={rate}:duration={seconds}{extra}"]


def tone(expr: str = TONE, seconds: float = SECONDS):
    return ["-f", "lavfi", "-i", f"aevalsrc=exprs='{expr}|{expr}':s=48000:d={seconds}"]


def black(start: float, end: float) -> str:
    # Half a frame of margin keeps the frame at `end` untouched.
    return (f",drawbox=color=black:thickness=fill:"
            f"enable='between(t,{start - FRAME / 2:.6f},{end - FRAME / 2:.6f})'")


def freeze(start: float, end: float) -> str:
    """Hold the frame shown at `start` until `end`."""
    hold = end - start - FRAME
    out = (f",split[a][b];[a]trim=end_frame={round(start * FPS) + 1},setpts=PTS-STARTPTS,"
           f"tpad=stop_mode=clone:stop_duration={hold:.6f}[a1]")
    if end >= SECONDS:
        return out + ";[b]nullsink;[a1]null"
    return (out + f";[b]trim=start_frame={round(end * FPS)},setpts=PTS-STARTPTS[b1];"
            f"[a1][b1]concat=n=2:v=1:a=0")


def muted(start: float, end: float) -> str:
    return f"if(gte(t,{start})*lt(t,{end}),0,{TONE})"


def level(dbfs: float, hz: float = 997) -> str:
    return f"{10 ** (dbfs / 20):.8f}*sin(2*PI*{hz}*t)"


VIDEO = {"width": W, "height": H, "fps": "30/1", "duration_s": 10.0, "audio": "present"}
AUDIO = {"duration_s": 10.0, "audio": "present"}


def seg(start, end, **extra):
    return {"start_s": start, "end_s": end, **extra}


def samples() -> list[dict]:
    av = [*X264, *AAC]
    pcm = ["-c:a", "pcm_s16le"]

    def item(name, description, args, media=VIDEO, black=(), freeze=(), silence=(), audio=None, **more):
        return {"name": name, "description": description, "args": args, "media": media,
                "segments": {"black": list(black), "freeze": list(freeze), "silence": list(silence)},
                "audio_reference": audio, "damaged": False, "requirements": None,
                "violated_requirements": [], **more}

    def in_black(start, end):
        return dict(black=[seg(start, end)], freeze=[seg(start, end, inside_black=True)])

    return [
        item("normal_av.mp4", "Moving test pattern with a modulated tone; no planted event.",
             [*picture(), *tone(), *av]),
        item("black_middle.mp4", "Black picture for 3 s in the middle.",
             [*picture(black(3, 6)), *tone(), *av], **in_black(3.0, 6.0)),
        item("black_end.mp4", "Black picture for the last 3 s.",
             [*picture(black(7, 10)), *tone(), *av], **in_black(7.0, 10.0)),
        item("freeze_middle.mp4", "One frame is held for 3 s in the middle.",
             [*picture(freeze(4, 7)), *tone(), *av], freeze=[seg(4.0, 7.0, inside_black=False)]),
        item("freeze_end.mp4", "One frame is held for the last 3 s.",
             [*picture(freeze(7, 10)), *tone(), *av], freeze=[seg(7.0, 10.0, inside_black=False)]),
        item("static_picture.mp4", "A still picture for the whole clip, as in a title card.",
             [*picture(freeze(0, 10)), *tone(), *av], freeze=[seg(0.0, 10.0, inside_black=False)]),
        item("silence_middle.mp4", "Digital silence for 3 s in the middle.",
             [*picture(), *tone(muted(3, 6)), *av], silence=[seg(3.0, 6.0)]),
        item("silence_end.mp4", "Digital silence for the last 3 s.",
             [*picture(), *tone(muted(7, 10)), *av], silence=[seg(7.0, 10.0)]),
        item("silence_short.mp4", "Silence of 1.5 s, shorter than a typical 2 s default threshold.",
             [*picture(), *tone(muted(4, 5.5)), *av], silence=[seg(4.0, 5.5)]),
        item("silence_full.mp4", "An audio stream exists but is silent throughout.",
             [*picture(), *tone("0"), *av], silence=[seg(0.0, 10.0)]),
        item("no_audio.mp4", "Video without any audio stream.",
             [*picture(), *X264], media={**VIDEO, "audio": "absent"}),
        item("combined.mp4", "Black 1-3 s, held frame 5-8 s and silence 6-9 s in one file.",
             [*picture(freeze(5, 8) + black(1, 3)), *tone(muted(6, 9)), *av],
             black=[seg(1.0, 3.0)],
             freeze=[seg(1.0, 3.0, inside_black=True), seg(5.0, 8.0, inside_black=False)],
             silence=[seg(6.0, 9.0)]),
        item("wrong_parameters.mp4", "Delivered as 480x270, 25 fps, 8 s against a different requirement.",
             [*picture(size="480x270", rate="25", seconds=8), *tone(seconds=8), *av],
             media={"width": 480, "height": 270, "fps": "25/1", "duration_s": 8.0, "audio": "present"},
             requirements={"width": 640, "height": 360, "fps": 30, "duration": 10, "audio": "present"},
             violated_requirements=["duration", "width", "height", "fps"]),
        item("ntsc_rate.mp4", "Frame rate 30000/1001 against a requirement of exactly 30.",
             [*picture(rate="30000/1001", seconds=10.01), *tone(seconds=10.01), *av],
             media={**VIDEO, "fps": "30000/1001", "duration_s": 10.01},
             requirements={"fps": 30}, violated_requirements=["fps"]),
        item("rotated.mp4", "Coded 640x360 with a 90 degree display matrix; displayed as 360x640.",
             [*picture(), *tone(), *av], media={**VIDEO, "width": 360, "height": 640}, rotate=True,
             requirements={"width": 360, "height": 640}),
        item("truncated.mp4", "Index at the start, then cut to 60 % of its bytes.",
             [*picture(), *tone(), *av, "-movflags", "+faststart"], damaged=True, truncate=0.6,
             media={**VIDEO, "duration_s": None}),
        item("tone_minus23.wav", "997 Hz stereo sine with a peak of -23 dBFS.",
             [*tone(level(-23)), *pcm], media=AUDIO,
             audio={"integrated_lufs": -23.0, "sample_peak_dbfs": -23.0, "true_peak_dbtp": -23.0}),
        item("tone_minus6.wav", "997 Hz stereo sine with a peak of -6 dBFS.",
             [*tone(level(-6)), *pcm], media=AUDIO,
             audio={"integrated_lufs": -6.0, "sample_peak_dbfs": -6.0, "true_peak_dbtp": -6.0}),
        item("tone_intersample_peak.wav",
             "12 kHz sine sampled at 45 degrees; the true peak is 3.01 dB above the sample peak.",
             [*tone("min(1,min(t,10-t)*5)*0.5*sin(2*PI*12000*t+PI/4)"), *pcm], media=AUDIO,
             audio={"integrated_lufs": None, "sample_peak_dbfs": -9.03, "true_peak_dbtp": -6.02}),
        item("audio_silence_middle.wav", "Audio-only file with 3 s of digital silence.",
             [*tone(muted(3, 6)), *pcm], media=AUDIO, silence=[seg(3.0, 6.0)]),
    ]


def run(ffmpeg: str, args: list[str]) -> None:
    done = subprocess.run([ffmpeg, "-hide_banner", "-v", "error", "-y", "-nostdin", *args])
    if done.returncode:
        sys.exit(f"FFmpeg failed: {args[-1]}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(Path(__file__).resolve().parent))
    parser.add_argument("--ffmpeg", default="ffmpeg")
    options = parser.parse_args()
    root = Path(options.out)
    (root / "media").mkdir(parents=True, exist_ok=True)
    records = []
    for spec in samples():
        args = spec.pop("args")
        rotate, cut = spec.pop("rotate", False), spec.pop("truncate", None)
        name = spec.pop("name")
        target = root / "media" / name
        if rotate:
            with tempfile.TemporaryDirectory() as folder:
                plain = Path(folder) / name
                run(options.ffmpeg, [*args, *CLEAN, str(plain)])
                run(options.ffmpeg, ["-display_rotation:v:0", "90", "-i", str(plain), "-c", "copy",
                                     *CLEAN, str(target)])
        else:
            run(options.ffmpeg, [*args, *CLEAN, str(target)])
        if cut:
            data = target.read_bytes()
            target.write_bytes(data[:int(len(data) * cut)])
        data = target.read_bytes()
        records.append({"file_name": f"media/{name}", "sha256": hashlib.sha256(data).hexdigest(),
                        "size_bytes": len(data), **spec})
        print(f"{name}: {len(data)} bytes")
    with open(root / "annotations.json", "w", encoding="utf-8", newline="\n") as handle:
        json.dump(records, handle, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main()
