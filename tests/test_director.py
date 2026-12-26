"""Validation, cancellation, and real FFmpeg integration tests for the director."""

import asyncio
import json
import os
import shutil
import subprocess
import time

import pytest
from fastapi import HTTPException

from mccode import director, cinema_runtime as engine


pytestmark = pytest.mark.skipif(os.name != "nt", reason="the director pipeline is Windows-specific")


@pytest.fixture(autouse=True)
def isolated_data(monkeypatch, tmp_path):
    """Keep every test away from the real application data directory."""
    monkeypatch.setattr(engine, "DATA", tmp_path)


@pytest.fixture(scope="session")
def ffmpeg_tools():
    ffmpeg = director.binary("ffmpeg")
    ffprobe = director.binary("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("ffmpeg and ffprobe must already be installed")
    return ffmpeg, ffprobe


@pytest.fixture(scope="session")
def synthetic_avi(tmp_path_factory, ffmpeg_tools):
    """Generate one reusable testsrc2 AVI frame for all render tests."""
    ffmpeg, _ = ffmpeg_tools
    folder = tmp_path_factory.mktemp("cached-testsrc2-avi")
    target = folder / "fixture.avi"
    subprocess.run(
        [
            ffmpeg,
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=1080x1920:rate=24:duration=1",
            "-frames:v",
            "1",
            "-an",
            "-c:v",
            "mpeg4",
            "-q:v",
            "2",
            "-pix_fmt",
            "yuv420p",
            str(target),
        ],
        check=True,
        capture_output=True,
    )
    return target


@pytest.fixture(scope="session")
def synthetic_audio(tmp_path_factory, ffmpeg_tools):
    """Generate a short local tone once; the renderer pads it to film length."""
    ffmpeg, _ = ffmpeg_tools
    folder = tmp_path_factory.mktemp("cached-audio")
    target = folder / "tone.audio"
    subprocess.run(
        [
            ffmpeg,
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=2",
            "-ac",
            "2",
            "-f",
            "wav",
            str(target),
        ],
        check=True,
        capture_output=True,
    )
    return target


def base_shot(identifier="shot1", seconds=1, **overrides):
    shot = {
        "id": identifier,
        "seconds": seconds,
        "seed": 12345,
        "camera": "locked",
        "lens": "35mm",
        "prompt": "A quiet city street after rain",
        "caption": "",
        "source": "",
    }
    shot.update(overrides)
    return shot


def base_plan(shots=None, **overrides):
    plan = {
        "title": "Director test film",
        "bible": "Consistent naturalistic photography",
        "quality": "draft",
        "aspect": "9:16",
        "grade": "natural",
        "fps": 24,
        "audio": "",
        "shots": [base_shot()] if shots is None else shots,
    }
    plan.update(overrides)
    return plan


class FakeRequest:
    def __init__(self, payload):
        self.payload = payload

    async def json(self):
        return self.payload


def install_cached_source(avi):
    old_job = "a" * 32
    old_shot = "cached"
    folder = director.directory() / old_job
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(avi, folder / (old_shot + ".avi"))
    previous = {
        "id": old_job,
        "state": "done",
        "shots": [
            {
                "id": old_shot,
                "seed": 7,
                "width": 1080,
                "height": 1920,
                "frames": 1,
            }
        ],
    }
    (folder / "job.json").write_text(json.dumps(previous), "utf8")
    return old_job + "/" + old_shot


def probe_media(target):
    ffprobe = director.binary("ffprobe")
    result = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(target),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def rate(value):
    numerator, denominator = (int(part) for part in value.split("/"))
    return numerator / denominator if denominator else 0.0


def test_validate_accepts_exactly_sixty_seconds_and_optional_assets():
    old_job = "a" * 32
    old_shot = "cached"
    source_folder = director.directory() / old_job
    source_folder.mkdir(parents=True)
    (source_folder / (old_shot + ".avi")).write_bytes(b"validation only")
    (source_folder / "job.json").write_text(
        json.dumps({"id": old_job, "shots": [{"id": old_shot}]}), "utf8"
    )
    audio = "b" * 32
    (director.directory() / (audio + ".audio")).write_bytes(b"RIFF\x24\x00\x00\x00WAVE")

    shots = [
        base_shot(
            "shot%02d" % index,
            seconds=6,
            seed=100 + index,
            source=old_job + "/" + old_shot,
            caption="Optional caption",
        )
        for index in range(10)
    ]
    result = director.validate(base_plan(shots=shots, audio=audio))

    assert len(result["shots"]) == 10
    assert sum(shot["seconds"] for shot in result["shots"]) == 60
    assert result["audio"] == audio
    assert result["aspect"] == "9:16"
    assert result["fps"] == 24
    assert result["shots"][0]["source"] == old_job + "/" + old_shot
    assert result["shots"][0]["caption"] == "Optional caption"


@pytest.mark.parametrize("bad", [None, [], "plan"])
def test_validate_requires_a_plan_object(bad):
    with pytest.raises(ValueError, match="Missing film plan"):
        director.validate(bad)


@pytest.mark.parametrize(
    ("key", "bad"),
    [
        ("quality", "ultra"),
        ("aspect", "4:3"),
        ("grade", "sepia"),
        ("fps", 25),
    ],
)
def test_validate_rejects_invalid_global_choices(key, bad):
    plan = base_plan()
    plan[key] = bad
    with pytest.raises(ValueError, match="Invalid " + key):
        director.validate(plan)


def test_validate_enforces_shot_count_limits():
    with pytest.raises(ValueError, match="shots"):
        director.validate(base_plan(shots=[]))

    twenty = [base_shot("shot%02d" % index) for index in range(20)]
    assert len(director.validate(base_plan(shots=twenty))["shots"]) == 20

    twenty_one = [base_shot("shot%02d" % index) for index in range(21)]
    with pytest.raises(ValueError, match="shots"):
        director.validate(base_plan(shots=twenty_one))


@pytest.mark.parametrize("shot", [None, [], "shot"])
def test_validate_rejects_non_object_shots(shot):
    with pytest.raises(ValueError, match="Invalid shot"):
        director.validate(base_plan(shots=[shot]))


@pytest.mark.parametrize("identifier", ["", "bad id", "x" * 33, "../shot"])
def test_validate_rejects_malformed_shot_ids(identifier):
    with pytest.raises(ValueError):
        director.validate(base_plan(shots=[base_shot(identifier)]))


def test_validate_rejects_duplicate_shot_ids():
    with pytest.raises(ValueError, match="duplicate"):
        director.validate(base_plan(shots=[base_shot("same"), base_shot("same")]))


@pytest.mark.parametrize("seconds", [0, 7, 1.5, True, "2"])
def test_validate_enforces_per_shot_duration_bounds(seconds):
    with pytest.raises(ValueError, match="shot"):
        director.validate(base_plan(shots=[base_shot(seconds=seconds)]))


def test_validate_enforces_total_duration_limit():
    shots = [base_shot("shot%02d" % index, seconds=6) for index in range(10)]
    shots.append(base_shot("extra", seconds=1))
    with pytest.raises(ValueError, match="60 seconds"):
        director.validate(base_plan(shots=shots))


@pytest.mark.parametrize("seed", [0, -1, 2147483648, 1.5, True, "123"])
def test_validate_enforces_positive_31_bit_seed(seed):
    with pytest.raises(ValueError, match="31-bit seed"):
        director.validate(base_plan(shots=[base_shot(seed=seed)]))


@pytest.mark.parametrize(("field", "bad"), [("camera", "zoom"), ("lens", "18mm")])
def test_validate_rejects_unsupported_camera_and_lens(field, bad):
    with pytest.raises(ValueError, match="Unsupported camera or lens"):
        director.validate(base_plan(shots=[base_shot(**{field: bad})]))


@pytest.mark.parametrize("prompt", ["", "   "])
def test_validate_requires_a_shot_description(prompt):
    with pytest.raises(ValueError, match="description"):
        director.validate(base_plan(shots=[base_shot(prompt=prompt)]))


@pytest.mark.parametrize(
    ("field", "limit", "nested"),
    [
        ("title", 128, False),
        ("bible", 1200, False),
        ("prompt", 1800, True),
        ("caption", 180, True),
    ],
)
def test_validate_enforces_text_length_limits(field, limit, nested):
    plan = base_plan()
    if nested:
        plan["shots"][0][field] = "x" * (limit + 1)
    else:
        plan[field] = "x" * (limit + 1)
    with pytest.raises(ValueError, match="up to %d characters" % limit):
        director.validate(plan)


def test_validate_rejects_nul_characters_in_text():
    with pytest.raises(ValueError, match="Expected text"):
        director.validate(base_plan(shots=[base_shot(prompt="bad\0prompt")]))


@pytest.mark.parametrize(
    "source",
    [
        "not-a-source",
        "0" * 31 + "/shot",
        "z" * 32 + "/shot",
        "a" * 32 + "/missing",
    ],
)
def test_validate_rejects_malformed_or_missing_source(source):
    with pytest.raises(ValueError, match="source unavailable|Selected source unavailable"):
        director.validate(base_plan(shots=[base_shot(source=source)]))


@pytest.mark.parametrize("audio", ["not-an-id", "a" * 32])
def test_validate_rejects_malformed_or_missing_audio(audio):
    with pytest.raises(ValueError, match="audio track again"):
        director.validate(base_plan(audio=audio))


class OversizedChunk:
    def __len__(self):
        return 100_000_001


class ChunkedUpload:
    def __init__(self):
        self.sent = False

    async def read(self, size):
        if self.sent:
            return b""
        self.sent = True
        return OversizedChunk()


def test_audio_upload_enforces_100_mb_limit_without_allocating_it():
    async def main():
        with pytest.raises(HTTPException) as caught:
            await director.audio(ChunkedUpload())
        assert caught.value.status_code == 413

    asyncio.run(main())
    assert not list(director.directory().glob("*.audio"))


def test_render_queue_accepts_at_most_eight_jobs():
    keys = ["%032x" % index for index in range(8)]

    async def main():
        for key in keys:
            director._running[key] = (None, None)
        try:
            with pytest.raises(HTTPException) as caught:
                await director.command(FakeRequest({"action": "render", "plan": None}))
            assert caught.value.status_code == 409
        finally:
            for key in keys:
                director._running.pop(key, None)

    asyncio.run(main())


def test_cancel_action_stops_a_running_render(monkeypatch):
    monkeypatch.setattr(engine, "ready", lambda: True)
    started = []

    async def blocking_process(*args):
        started.append(True)
        await asyncio.sleep(3600)

    monkeypatch.setattr(director, "process", blocking_process)

    async def main():
        created = await director.command(FakeRequest({"action": "render", "plan": base_plan()}))
        key = created["id"]
        try:
            for _ in range(500):
                if started:
                    break
                await asyncio.sleep(0.01)
            assert started, "render did not reach the generation process"

            cancelled = await director.command(
                FakeRequest({"action": "cancel", "id": key})
            )
            assert cancelled["state"] == "cancelled"
            assert key not in director._running

            record = json.loads(
                (director.directory() / key / "job.json").read_text("utf8")
            )
            assert record["state"] == "cancelled"
            assert record["stage"] == "Stopped"
        finally:
            pair = director._running.get(key)
            if pair:
                pair[1].cancel()
                await asyncio.gather(pair[1], return_exceptions=True)
                director._running.pop(key, None)

    asyncio.run(main())


def test_render_assembles_60_second_portrait_master_with_audio_and_caption(
    monkeypatch, synthetic_avi, synthetic_audio
):
    def forbidden_install(*args, **kwargs):
        raise AssertionError("test render must never install model files")

    monkeypatch.setattr(engine, "install", forbidden_install)
    monkeypatch.setattr(engine, "ready", lambda: False)

    source = install_cached_source(synthetic_avi)
    audio = "b" * 32
    shutil.copyfile(synthetic_audio, director.directory() / (audio + ".audio"))
    caption = (
        "A quiet city street glistens after the rain while distant trains "
        "cross the river and the crowd disappears."
    )
    shots = [
        base_shot(
            "shot%02d" % index,
            seconds=6,
            seed=1000 + index,
            source=source,
            caption=caption if index == 0 else "",
        )
        for index in range(10)
    ]
    plan = director.validate(
        base_plan(
            shots=shots,
            audio=audio,
            title="Sixty second cached-source portrait film",
        )
    )

    key = "c" * 32
    folder = director.directory() / key
    folder.mkdir()
    job = {
        "id": key,
        "state": "queued",
        "stage": "Waiting",
        "progress": 0,
        "error": "",
        "plan": plan,
        "video": "",
        "shots": [],
        "created": time.time(),
    }

    asyncio.run(director.run(job))

    record = json.loads((folder / "job.json").read_text("utf8"))
    assert record["state"] == "done", record.get("error")
    assert record["progress"] == 100
    assert record["video"].endswith("/master.mp4")
    assert len(record["shots"]) == 10

    master = folder / "master.mp4"
    assert master.is_file()
    assert master.stat().st_size > 0

    probe = probe_media(master)
    video = next(stream for stream in probe["streams"] if stream["codec_type"] == "video")
    assert video["width"] == 1080
    assert video["height"] == 1920
    assert video["pix_fmt"] == "yuv420p"
    assert rate(video["avg_frame_rate"]) == pytest.approx(24.0)
    assert int(video["nb_frames"]) == 1440
    assert float(probe["format"]["duration"]) == pytest.approx(60.0, abs=0.25)

    audio_streams = [stream for stream in probe["streams"] if stream["codec_type"] == "audio"]
    assert len(audio_streams) == 1
    assert audio_streams[0]["codec_name"] == "aac"
    assert float(audio_streams[0]["duration"]) == pytest.approx(60.0, abs=0.25)

    caption_text = (folder / "text-shot00.txt").read_text("utf8")
    assert "quiet city street" in caption_text
    assert "\n" in caption_text
