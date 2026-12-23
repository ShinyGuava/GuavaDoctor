import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import jsonschema
import pytest

from guavadoctor import cli, report
from guavadoctor.ffmpeg import Tools

SCHEMA = json.loads((Path(__file__).parents[1] / "schema/report.schema.json").read_text("utf-8"))


@pytest.fixture
def run(capsys):
    def call(*args):
        code = cli.main([str(a) for a in args])
        return code, json.loads(capsys.readouterr().out)
    return call


def codes(result, severity=None):
    return {f["code"] for f in result["findings"] if severity in (None, f["severity"])}


def checks(result):
    return {c["id"]: (c["status"], c["reason"]) for c in result["checks"]}


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-nostdin", *map(str, args)], check=True)


def test_every_sample_gives_a_valid_consistent_report(media, run):
    for path in sorted(media.iterdir()):
        before = hashlib.sha256(path.read_bytes()).digest()
        _, result = run("check", path)
        jsonschema.validate(result, SCHEMA)
        ids = {f["id"] for f in result["findings"]}
        assert all(set(f["related_ids"]) <= ids for f in result["findings"])
        assert sum(result["summary"]["counts"].values()) == len(ids)
        assert hashlib.sha256(path.read_bytes()).digest() == before


def test_normal_file_is_clear(media, run):
    code, result = run("check", media / "normal_av.mp4", "--expect", "duration=10", "--expect", "width=640",
                       "--expect", "fps=30", "--expect", "audio=present", "--expect", "max_black_duration=0",
                       "--expect", "max_freeze_duration=0", "--expect", "max_silence_duration=0")
    assert code == 0
    assert result["findings"] == []
    assert result["summary"]["expectation_status"] == "pass"
    assert result["summary"]["review_status"] == "clear"


@pytest.mark.parametrize("name,finding,start,end", [
    ("black_middle.mp4", "VIDEO_BLACK_SEGMENT", 3, 6), ("black_end.mp4", "VIDEO_BLACK_SEGMENT", 7, 10),
    ("freeze_middle.mp4", "VIDEO_FREEZE_SEGMENT", 4, 7), ("freeze_end.mp4", "VIDEO_FREEZE_SEGMENT", 7, 10),
    ("silence_middle.mp4", "AUDIO_SILENCE_SEGMENT", 3, 6), ("silence_end.mp4", "AUDIO_SILENCE_SEGMENT", 7, 10),
])
def test_planted_segments_are_located_as_possible(media, run, name, finding, start, end):
    code, result = run("check", media / name)
    assert code == 0 and codes(result, "warning") == {finding}
    found = next(f for f in result["findings"] if f["code"] == finding)
    assert found["certainty"] == "possible"
    assert abs(found["location"]["start_s"] - start) <= 0.25
    assert abs(found["location"]["end_s"] - end) <= 0.25
    assert run("check", media / name, "--fail-on", "warning")[0] == 1


def test_limit_lowers_threshold_and_links_findings(media, run):
    path = media / "silence_short.mp4"
    assert run("check", path)[1]["findings"] == []
    code, result = run("check", path, "--expect", "max_silence_duration=1")
    assert code == 1
    segment, violation = result["findings"]
    assert (segment["severity"], violation["severity"]) == ("info", "error")
    assert violation["related_ids"] == [segment["id"]]
    assert result["expectations"][0]["finding_id"] == violation["id"]


def test_parameters_mismatch_rate_and_rotation(media, run):
    code, result = run("check", media / "wrong_parameters.mp4", "--expect", "width=640", "--expect",
                       "height=360", "--expect", "duration=10", "--expect", "fps=30")
    assert code == 1 and len(codes(result, "error")) == 4
    assert run("check", media / "ntsc_rate.mp4", "--expect", "fps=30")[0] == 1
    assert run("check", media / "ntsc_rate.mp4", "--expect", "fps=30000/1001")[0] == 0
    assert run("check", media / "rotated.mp4", "--expect", "width=360", "--expect", "height=640")[0] == 0


def test_missing_silent_and_damaged_audio_differ(media, run):
    code, absent = run("check", media / "no_audio.mp4", "--expect", "audio=present")
    assert code == 1 and checks(absent)["audio.silence"] == ("not_applicable", "NO_AUDIO_STREAM")
    code, silent = run("check", media / "silence_full.mp4", "--expect", "audio=present")
    assert code == 0 and "AUDIO_SILENCE_SEGMENT" in codes(silent)
    loudness = silent["measurements"]["audio_loudness"]
    assert loudness["integrated_lufs"] is None and loudness["true_peak_dbtp"] is None
    code, damaged = run("check", media / "truncated.mp4")
    assert code == 1 and "MEDIA_DECODE_ERROR" in codes(damaged, "error")
    assert damaged["summary"]["execution_status"] == "partial"


def test_loudness_is_a_measurement_not_a_finding(media, run):
    for name, level in (("tone_minus23.wav", -23), ("tone_minus6.wav", -6)):
        code, result = run("check", media / name)
        loudness = result["measurements"]["audio_loudness"]
        assert code == 0 and result["findings"] == []
        for key in ("integrated_lufs", "true_peak_dbtp", "sample_peak_dbfs"):
            assert abs(loudness[key] - level) <= 0.2


def test_quick_mode(media, run):
    code, result = run("check", media / "black_middle.mp4", "--mode", "quick", "--expect", "duration=10")
    jsonschema.validate(result, SCHEMA)
    assert code == 0 and result["summary"]["review_status"] == "unknown"
    assert checks(result)["video.black"] == ("skipped", "MODE_QUICK")
    assert run("check", media / "black_middle.mp4", "--mode", "quick", "--expect", "max_black_duration=1")[0] == 2


def test_unreadable_file(tmp_path, run):
    path = tmp_path / "broken.mp4"
    path.write_bytes(bytes(range(256)) * 40)
    code, result = run("check", path, "--expect", "audio=absent")
    jsonschema.validate(result, SCHEMA)
    assert code == 1 and codes(result) == {"MEDIA_UNREADABLE"}
    assert result["summary"]["execution_status"] == "failed"
    assert result["expectations"][0]["status"] == "unknown"


@pytest.mark.parametrize("args,error", [
    (["https://example.com/a.mp4"], "UNSUPPORTED_INPUT"), (["missing.mp4"], "INPUT_NOT_FOUND"),
    (["missing.mp4", "--expect", "colour=1"], "INVALID_EXPECTATION"),
    (["missing.mp4", "--expect", "fps=nan"], "INVALID_EXPECTATION"),
    (["missing.mp4", "--expect", "fps_tolerance=1"], "INVALID_EXPECTATION"),
    (["missing.mp4", "--mode", "other"], "INVALID_ARGUMENTS"),
])
def test_usage_errors(run, args, error):
    code, result = run("check", *args)
    assert code == 2 and result["error"]["code"] == error


def test_playlist_and_still_image_are_refused(tmp_path, media, run):
    playlist = tmp_path / "list.mp4"
    playlist.write_text("#EXTM3U\nhttps://example.com/a.ts\n")
    assert run("check", playlist)[1]["error"]["code"] == "UNSUPPORTED_INPUT"
    ffmpeg("-i", media / "normal_av.mp4", "-frames:v", 1, tmp_path / "still.png")
    assert run("check", tmp_path / "still.png")[1]["error"]["code"] == "UNSUPPORTED_INPUT"


def test_missing_programs_filters_and_timeout(tmp_path, media, run, monkeypatch):
    code, result = run("check", media / "normal_av.mp4", "--ffmpeg-dir", tmp_path)
    assert code == 3 and result["error"]["code"] == "FFPROBE_NOT_FOUND"
    assert run("doctor", "--json", "--ffmpeg-dir", tmp_path)[0] == 3
    real = Tools.locate()
    real.filters.discard("freezedetect")
    monkeypatch.setattr(Tools, "locate", classmethod(lambda cls, folder=None: real))
    code, result = run("check", media / "black_middle.mp4")
    assert code == 5 and checks(result)["video.freeze"] == ("failed", "FILTER_MISSING")
    assert "VIDEO_BLACK_SEGMENT" in codes(result)
    assert run("doctor", "--json")[0] == 5
    code, result = run("check", media / "normal_av.mp4", "--timeout", "0.12")
    jsonschema.validate(result, SCHEMA)
    assert code == 5 and result["summary"]["review_status"] == "unknown"


def test_saved_report_evidence_and_no_overwrite(tmp_path, media, run):
    out = tmp_path / "out"
    code, brief = run("check", media / "combined.mp4", "--out", out)
    assert code == 0 and brief["evidence_frames"] == 2
    saved = json.loads((out / "report.json").read_text("utf-8"))
    jsonschema.validate(saved, SCHEMA)
    assert all((out / a["path"]).read_bytes().startswith(b"\xff\xd8") for a in saved["artifacts"])
    assert (out / "report.md").read_text("utf-8") == report.to_markdown(saved)
    assert run("check", media / "combined.mp4", "--out", out)[1]["error"]["code"] == "OUTPUT_CONFLICT"


def test_special_file_names_and_frames(tmp_path, media, run, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for name in ("-dash 100%03d 中文 🎬.mp4", "it's [a] `b`.mp4"):
        shutil.copy(media / "normal_av.mp4", name)
        code, result = run("check", "--", name)
        assert code == 0 and result["input"]["name"] == name
    code, result = run("frames", "--count", 2, "--out", "shots %d", "--", name)
    assert code == 0 and [f["time_s"] for f in result["frames"]] == [2.5, 7.5]
    assert len(list(Path("shots %d").iterdir())) == 2
    assert run("frames", name, "--at", "0,10", "--out", "ends")[0] == 0
    assert run("frames", name, "--at", "99", "--out", "late")[0] == 2


def test_stream_selection(tmp_path, media, run):
    cover, path = tmp_path / "cover.jpg", tmp_path / "multi.mp4"
    ffmpeg("-i", media / "normal_av.mp4", "-frames:v", 1, cover)
    ffmpeg("-i", cover, "-i", media / "normal_av.mp4", "-i", media / "silence_full.mp4", "-map", 0, "-map",
           1, "-map", "2:a", "-c", "copy", "-disposition:v:0", "attached_pic", path)
    code, result = run("check", path)
    selected = [s for s in result["media"]["streams"] if s["index"] in result["scope"]["selected_streams"]]
    assert code == 0 and [s["codec"] for s in selected] == ["h264", "aac"]
    assert {n["reason"] for n in result["scope"]["not_covered"]} == {"COVER_ART", "NOT_SELECTED"}
