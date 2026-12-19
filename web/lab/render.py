#!/usr/bin/env python3
"""Offline LTX-2 audio-to-video presenter renderer packaged by the McCode² GPU kit."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import wave

FPS = 24
MIN_SECONDS = 1.0
MAX_SECONDS = 60.0
GENERATION_WIDTH = 1088
GENERATION_HEIGHT = 1920
OUTPUT_WIDTH = 1080
OUTPUT_HEIGHT = 1920
CHUNK_FRAMES = 97
CHUNK_CARRY = 25
PLAN_SCHEMA = "mccode2.gpu-presenter-plan"


def fail(message: str) -> None:
    raise SystemExit(f"render.py: error: {message}")


def fmt_number(value: float) -> str:
    return f"{value:.6f}".rstrip("0").rstrip(".")


def existing_file(value: str | os.PathLike[str], label: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_file():
        fail(f"{label} is not an existing file: {path}")
    return path.resolve()


def existing_dir(value: str | os.PathLike[str], label: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_dir():
        fail(f"{label} is not an existing directory: {path}")
    return path.resolve()


def resolve_executable(value: str, label: str, required: bool = True) -> str | None:
    if not value:
        if required:
            fail(f"{label} is required")
        return None
    has_separator = os.sep in value or bool(os.altsep and os.altsep in value)
    if has_separator:
        path = Path(value).expanduser()
        if path.is_file():
            return str(path.resolve())
    else:
        found = shutil.which(value)
        if found:
            return found
    if required:
        fail(f"{label} executable not found: {value}")
    return None


def resolve_input(base: Path, value: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = base / path
    return path.resolve()


def load_plan(path: Path) -> dict:
    try:
        plan = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"could not read plan.json: {exc}")
    if not isinstance(plan, dict) or plan.get("schema") != PLAN_SCHEMA:
        fail("plan file is missing or is not a McCode² GPU presenter plan")
    return plan


def validate_image(path: Path) -> None:
    if path.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
        fail(f"portrait must be a JPG or PNG file: {path}")
    try:
        head = path.read_bytes()[:16]
    except OSError as exc:
        fail(f"could not read portrait image: {exc}")
    jpeg = head.startswith(b"\xff\xd8\xff")
    png = head.startswith(b"\x89PNG\r\n\x1a\n")
    if path.suffix.lower() == ".png" and not png:
        fail("portrait uses a .png extension but does not contain PNG data")
    if path.suffix.lower() in {".jpg", ".jpeg"} and not jpeg:
        fail("portrait uses a JPG extension but does not contain JPEG data")


def ffprobe_duration(ffprobe: str, path: Path) -> float:
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(path),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, shell=False)
    if proc.returncode != 0:
        fail(f"ffprobe could not inspect {path}: {proc.stderr.strip()}")
    try:
        duration = float(json.loads(proc.stdout)["format"]["duration"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        fail(f"ffprobe returned no usable duration for {path}: {exc}")
    if not math.isfinite(duration) or duration <= 0:
        fail(f"media duration is invalid for {path}")
    return duration


def wav_duration(path: Path, ffprobe: str | None) -> float:
    try:
        with wave.open(str(path), "rb") as wav:
            rate = wav.getframerate()
            frames = wav.getnframes()
            if rate > 0 and frames > 0:
                return frames / float(rate)
    except (wave.Error, EOFError, OSError):
        pass
    if ffprobe is None:
        fail("could not parse WAV with Python; install ffprobe or use a standard PCM WAV")
    return ffprobe_duration(ffprobe, path)


def frames_for_duration(seconds: float) -> int:
    required = max(1.0, seconds * FPS)
    k = max(0, math.ceil((required - 1.0 - 1e-9) / 8.0))
    return 8 * k + 1


def chunk_estimate(frames: int) -> int:
    if frames <= CHUNK_FRAMES:
        return 1
    return 1 + math.ceil((frames - CHUNK_FRAMES) / (CHUNK_FRAMES - CHUNK_CARRY))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Render a local McCode² presenter package with the official LTX-2 a2vid_two_stage CLI.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--plan", default="plan.json", help="Path to the exported plan.json")
    parser.add_argument("--ltx-repo", required=True, help="Local LTX-2 repository root")
    parser.add_argument("--python", dest="python_exe", default=sys.executable, help="Python executable in the official LTX environment")
    parser.add_argument("--image", help="Override portrait JPG/PNG path")
    parser.add_argument("--audio", help="Override source WAV path")
    parser.add_argument("--prompt", help="Override performance direction prompt")
    parser.add_argument("--seed", type=int, help="Override generation seed")
    parser.add_argument("--output", help="Output MP4 path; default is beside plan.json")
    parser.add_argument("--ffmpeg", default="ffmpeg", help="ffmpeg executable")
    parser.add_argument("--ffprobe", default="ffprobe", help="ffprobe executable, if available")

    parser.add_argument("--checkpoint-path", help="LTX-2 monolith checkpoint .safetensors")
    parser.add_argument("--gemma-root", help="Gemma text encoder Hugging Face directory for monolith mode")
    parser.add_argument("--transformer-path", help="Split-layout transformer safetensors")
    parser.add_argument("--text-encoder-path", help="Split-layout text encoder safetensors")
    parser.add_argument("--video-vae-path", help="Video VAE safetensors or monolith override")
    parser.add_argument("--audio-vae-path", help="Split-layout audio VAE + vocoder safetensors")
    parser.add_argument("--duration-head-path", help="Optional split-layout duration head safetensors")
    parser.add_argument("--distilled-lora", required=True, help="Required stage-2 distilled LoRA safetensors")
    parser.add_argument("--distilled-lora-strength", type=float, help="Optional distilled LoRA strength")
    parser.add_argument("--spatial-upsampler-path", required=True, help="Required spatial upsampler safetensors")

    parser.add_argument("--num-inference-steps", type=int, help="Official CLI denoising step count")
    parser.add_argument("--offload", choices=["none", "cpu", "disk"], help="Official weight offload mode")
    parser.add_argument("--quantization", help="Official quantization policy name supported by your checkpoint")
    parser.add_argument("--max-batch-size", type=int, help="Official maximum guidance batch size")
    parser.add_argument("--video-cfg-guidance-scale", type=float, help="Official video CFG scale")
    parser.add_argument("--a2v-guidance-scale", type=float, help="Official audio-to-video guidance scale")
    parser.add_argument("--negative-prompt", help="Override the official negative prompt")
    parser.add_argument("--crf", type=int, default=18, help="H.264 CRF for final mux")
    parser.add_argument(
        "--preset",
        default="medium",
        choices=["ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow"],
        help="x264 preset for final mux",
    )
    parser.add_argument("--keep-intermediate", action="store_true", help="Copy the un-cropped LTX MP4 beside the final output")
    parser.add_argument("--dry-run", action="store_true", help="Validate and print subprocess argument arrays without rendering")
    return parser


def optional_file(value: str | None, label: str) -> Path | None:
    return existing_file(value, label) if value else None


def validate_models(args: argparse.Namespace) -> dict[str, Path | None]:
    paths: dict[str, Path | None] = {
        "repo": existing_dir(args.ltx_repo, "LTX repository"),
        "checkpoint": optional_file(args.checkpoint_path, "checkpoint"),
        "transformer": optional_file(args.transformer_path, "transformer"),
        "text_encoder": optional_file(args.text_encoder_path, "text encoder"),
        "video_vae": optional_file(args.video_vae_path, "video VAE"),
        "audio_vae": optional_file(args.audio_vae_path, "audio VAE"),
        "duration_head": optional_file(args.duration_head_path, "duration head"),
        "distilled_lora": existing_file(args.distilled_lora, "distilled LoRA"),
        "spatial_upsampler": existing_file(args.spatial_upsampler_path, "spatial upsampler"),
    }
    gemma_root = existing_dir(args.gemma_root, "Gemma root") if args.gemma_root else None
    paths["gemma_root"] = gemma_root

    if paths["checkpoint"] and paths["transformer"]:
        fail("use either monolith --checkpoint-path or split --transformer-path, not both")
    if paths["checkpoint"]:
        if not gemma_root and not paths["text_encoder"]:
            fail("monolith mode requires --gemma-root or --text-encoder-path")
    else:
        missing = [
            label
            for key, label in [
                ("transformer", "--transformer-path"),
                ("text_encoder", "--text-encoder-path"),
                ("video_vae", "--video-vae-path"),
                ("audio_vae", "--audio-vae-path"),
            ]
            if not paths[key]
        ]
        if missing:
            fail("split model mode requires " + ", ".join(missing))
        if gemma_root:
            fail("--gemma-root is for monolith mode; use --text-encoder-path in split mode")
    return paths


def validate_numeric_args(args: argparse.Namespace) -> None:
    if args.seed is not None and not 0 <= args.seed <= 4294967295:
        fail("--seed must be an integer from 0 through 4294967295")
    if args.num_inference_steps is not None and args.num_inference_steps < 1:
        fail("--num-inference-steps must be positive")
    if args.max_batch_size is not None and args.max_batch_size < 1:
        fail("--max-batch-size must be positive")
    if not 0 <= args.crf <= 51:
        fail("--crf must be between 0 and 51")
    for value, label in [
        (args.distilled_lora_strength, "--distilled-lora-strength"),
        (args.video_cfg_guidance_scale, "--video-cfg-guidance-scale"),
        (args.a2v_guidance_scale, "--a2v-guidance-scale"),
    ]:
        if value is not None and not math.isfinite(value):
            fail(f"{label} must be finite")


def append_option(cmd: list[str], flag: str, value: object | None) -> None:
    if value is not None:
        cmd.extend([flag, str(value)])


def build_ltx_command(
    args: argparse.Namespace,
    paths: dict[str, Path | None],
    prompt: str,
    seed: int,
    image: Path,
    conditioned_audio: Path,
    generated: Path,
    frames: int,
) -> list[str]:
    cmd = [str(args.python_exe), "-m", "ltx_pipelines.a2vid_two_stage"]
    append_option(cmd, "--checkpoint-path", paths["checkpoint"])
    append_option(cmd, "--gemma-root", paths["gemma_root"])
    append_option(cmd, "--transformer-path", paths["transformer"])
    append_option(cmd, "--text-encoder-path", paths["text_encoder"])
    append_option(cmd, "--video-vae-path", paths["video_vae"])
    append_option(cmd, "--audio-vae-path", paths["audio_vae"])
    append_option(cmd, "--duration-head-path", paths["duration_head"])
    cmd.extend(
        [
            "--prompt",
            prompt,
            "--output-path",
            str(generated),
            "--seed",
            str(seed),
            "--height",
            str(GENERATION_HEIGHT),
            "--width",
            str(GENERATION_WIDTH),
            "--num-frames",
            str(frames),
            "--frame-rate",
            str(FPS),
            "--image",
            str(image),
            "0",
            "1.0",
            "replace",
            "--audio-path",
            str(conditioned_audio),
            "--chunked",
            "--chunk-pixel-frames",
            str(CHUNK_FRAMES),
            "--chunk-carry-frames",
            str(CHUNK_CARRY),
            "--chunk-blend-frames",
            str(CHUNK_CARRY),
            "--distilled-lora",
            str(paths["distilled_lora"]),
        ]
    )
    if args.distilled_lora_strength is not None:
        cmd.append(fmt_number(args.distilled_lora_strength))
    cmd.extend(["--spatial-upsampler-path", str(paths["spatial_upsampler"])])
    append_option(cmd, "--num-inference-steps", args.num_inference_steps)
    append_option(cmd, "--offload", args.offload)
    append_option(cmd, "--quantization", args.quantization)
    append_option(cmd, "--max-batch-size", args.max_batch_size)
    append_option(cmd, "--video-cfg-guidance-scale", args.video_cfg_guidance_scale)
    append_option(cmd, "--a2v-guidance-scale", args.a2v_guidance_scale)
    append_option(cmd, "--negative-prompt", args.negative_prompt)
    return cmd


def build_pad_command(ffmpeg: str, source_audio: Path, conditioned_audio: Path, seconds: float) -> list[str]:
    duration = fmt_number(seconds)
    return [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(source_audio),
        "-vn",
        "-af",
        f"apad=whole_dur={duration},atrim=duration={duration}",
        "-c:a",
        "pcm_s16le",
        str(conditioned_audio),
    ]


def build_mux_command(
    args: argparse.Namespace,
    ffmpeg: str,
    generated: Path,
    source_audio: Path,
    output: Path,
    seconds: float,
) -> list[str]:
    duration = fmt_number(seconds)
    video_filter = (
        f"scale=w={OUTPUT_WIDTH}:h={OUTPUT_HEIGHT}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop=w={OUTPUT_WIDTH}:h={OUTPUT_HEIGHT}:x=(iw-{OUTPUT_WIDTH})/2:y=(ih-{OUTPUT_HEIGHT})/2,"
        "tpad=stop_mode=clone:stop_duration=1.25,"
        f"trim=duration={duration},setpts=PTS-STARTPTS"
    )
    audio_filter = f"apad,atrim=duration={duration},asetpts=PTS-STARTPTS"
    return [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "warning",
        "-y",
        "-i",
        str(generated),
        "-i",
        str(source_audio),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-filter:v",
        video_filter,
        "-filter:a",
        audio_filter,
        "-c:v",
        "libx264",
        "-preset",
        args.preset,
        "-crf",
        str(args.crf),
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(FPS),
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        "-t",
        duration,
        str(output),
    ]


def run_command(cmd: list[str], label: str, cwd: Path | None = None) -> None:
    print(f"\n[{label}] subprocess argument array:")
    print(json.dumps(cmd, ensure_ascii=False))
    proc = subprocess.run(cmd, cwd=str(cwd) if cwd else None, shell=False)
    if proc.returncode != 0:
        fail(f"{label} failed with exit code {proc.returncode}")


def inspect_output(ffprobe: str | None, output: Path, expected_seconds: float) -> None:
    if ffprobe is None:
        print("ffprobe not found; final container validation skipped.")
        return
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height:format=duration",
        "-of",
        "json",
        str(output),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, shell=False)
    if proc.returncode != 0:
        fail(f"final output exists but ffprobe could not inspect it: {proc.stderr.strip()}")
    try:
        data = json.loads(proc.stdout)
        stream = data["streams"][0]
        width = int(stream["width"])
        height = int(stream["height"])
        duration = float(data["format"]["duration"])
    except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
        fail(f"final output validation returned unexpected metadata: {exc}")
    if (width, height) != (OUTPUT_WIDTH, OUTPUT_HEIGHT):
        fail(f"final output is {width}x{height}, expected {OUTPUT_WIDTH}x{OUTPUT_HEIGHT}")
    if abs(duration - expected_seconds) > 0.12:
        fail(f"final duration is {duration:.3f}s, expected {expected_seconds:.3f}s")


def read_configuration(args: argparse.Namespace) -> dict:
    plan_path = existing_file(args.plan, "plan")
    base = plan_path.parent
    plan = load_plan(plan_path)
    inputs = plan.get("inputs") if isinstance(plan.get("inputs"), dict) else {}
    direction = plan.get("direction") if isinstance(plan.get("direction"), dict) else {}

    image_value = args.image or inputs.get("portrait")
    audio_value = args.audio or inputs.get("audio")
    if not image_value or not audio_value:
        fail("plan does not identify both inputs.portrait and inputs.audio")
    image = existing_file(resolve_input(base, str(image_value)), "portrait image")
    audio = existing_file(resolve_input(base, str(audio_value)), "source WAV")
    if audio.suffix.lower() != ".wav":
        fail(f"source audio must be a WAV file: {audio}")
    validate_image(image)

    prompt = args.prompt if args.prompt is not None else str(direction.get("prompt", "")).strip()
    if len(prompt.strip()) < 20:
        fail("performance direction prompt must contain at least 20 characters")
    seed_value = args.seed if args.seed is not None else direction.get("seed")
    try:
        seed = int(seed_value)
    except (TypeError, ValueError):
        fail("plan does not contain a valid integer seed")
    if not 0 <= seed <= 4294967295:
        fail("seed must be an integer from 0 through 4294967295")

    output = resolve_input(base, args.output) if args.output else base / "presenter_1080x1920.mp4"
    if output.suffix.lower() != ".mp4":
        fail("--output must use the .mp4 extension")
    return {
        "plan": plan,
        "base": base,
        "image": image,
        "audio": audio,
        "prompt": prompt.strip(),
        "seed": seed,
        "output": output.resolve(),
    }


def main() -> None:
    args = build_parser().parse_args()
    validate_numeric_args(args)
    config = read_configuration(args)
    paths = validate_models(args)
    args.python_exe = resolve_executable(args.python_exe, "LTX Python")
    ffmpeg = resolve_executable(args.ffmpeg, "ffmpeg")
    ffprobe = resolve_executable(args.ffprobe, "ffprobe", required=False)

    source_seconds = wav_duration(config["audio"], ffprobe)
    if not MIN_SECONDS <= source_seconds <= MAX_SECONDS + 1e-9:
        fail(f"source WAV must be 1–60 seconds; measured {source_seconds:.3f}s")
    frames = frames_for_duration(source_seconds)
    conditioning_seconds = frames / FPS
    planned_frames = config["plan"].get("timing", {}).get("target_num_frames")
    if planned_frames != frames:
        print(f"Note: using measured audio duration; frame count is {frames}, plan listed {planned_frames}.")

    output = config["output"]
    work = output.parent / "render-work-preview" if args.dry_run else None
    if not args.dry_run:
        output.parent.mkdir(parents=True, exist_ok=True)
        temp_context = tempfile.TemporaryDirectory(prefix="mccode2-presenter-")
        work = Path(temp_context.name)
    else:
        temp_context = None

    try:
        conditioned_audio = work / "conditioning.wav"
        generated = work / "ltx-generated.mp4"
        pad_cmd = build_pad_command(ffmpeg, config["audio"], conditioned_audio, conditioning_seconds)
        ltx_cmd = build_ltx_command(
            args,
            paths,
            config["prompt"],
            config["seed"],
            config["image"],
            conditioned_audio,
            generated,
            frames,
        )
        mux_cmd = build_mux_command(args, ffmpeg, generated, config["audio"], output, source_seconds)

        if args.dry_run:
            report = {
                "validation": "ok",
                "dry_run": True,
                "audio_seconds": round(source_seconds, 6),
                "frame_rate": FPS,
                "num_frames": frames,
                "grid_rule": "num_frames = 8k + 1",
                "estimated_chunks": chunk_estimate(frames),
                "generation_resolution": [GENERATION_WIDTH, GENERATION_HEIGHT],
                "output_resolution": [OUTPUT_WIDTH, OUTPUT_HEIGHT],
                "pad_command": pad_cmd,
                "ltx_command": ltx_cmd,
                "ltx_working_directory": str(paths["repo"]),
                "mux_command": mux_cmd,
            }
            print(json.dumps(report, indent=2, ensure_ascii=False, default=str))
            return

        run_command(pad_cmd, "prepare conditioning WAV")
        run_command(ltx_cmd, "LTX-2 audio-to-video", cwd=paths["repo"])
        if not generated.is_file() or generated.stat().st_size == 0:
            fail(f"LTX-2 did not produce the expected intermediate: {generated}")
        run_command(mux_cmd, "1080x1920 H.264/AAC mux")
        if not output.is_file() or output.stat().st_size == 0:
            fail(f"final output was not created: {output}")
        inspect_output(ffprobe, output, source_seconds)
        if args.keep_intermediate:
            kept = output.with_name(f"{output.stem}.ltx-intermediate.mp4")
            shutil.copy2(generated, kept)
            print(f"Intermediate copied to: {kept}")
        print(f"\nDone: {output}")
    finally:
        if temp_context is not None:
            temp_context.cleanup()


if __name__ == "__main__":
    main()
