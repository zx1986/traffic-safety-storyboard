#!/usr/bin/env python3
"""Hybrid video production pipeline for traffic-safety-storyboard.

Supports both:
- Free / Google AI Pro web workflow: export copy-paste cards for Google Flow (Veo)
  and generate SRT subtitles + assemble downloaded clips with local FFmpeg.
- Paid / Google AI Studio API workflow: batch TTS and Veo generation using
  the official `google-genai` SDK (with --dry-run cost estimates and safe resume).

Only Python standard library is required at import time.
`google-genai` is imported lazily only when running live `tts` or `video` stages.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_TTS_MODEL = "gemini-3.8-flash-tts"
DEFAULT_VEO_MODEL = "veo-3.1-fast-generate-preview"
DEFAULT_VEO_RESOLUTION = "720p"

SPEAKER_VOICES: dict[str, dict[str, str]] = {
    "brother": {
        "label": "哥哥（小宇，8歲）",
        "voice_name": "Puck",
        "persona": "8歲台灣男孩、活潑開朗、有安全偵探領隊感",
    },
    "sister": {
        "label": "妹妹（小晴，6歲）",
        "voice_name": "Leda",
        "persona": "6歲台灣女孩、聲音清脆可愛、充滿好奇心",
    },
    "narrator": {
        "label": "旁白（安全博士）",
        "voice_name": "Kore",
        "persona": "溫暖清晰的大人旁白、語速適中、適合5到9歲兒童理解",
    },
    "driver": {
        "label": "友善駕駛",
        "voice_name": "Charon",
        "persona": "溫和友善的台灣成年駕駛",
    },
}

TONE_LABELS: dict[str, str] = {
    "cheerful": "開朗愉快地",
    "curious": "好奇發問地",
    "calm": "冷靜穩定地",
    "warm": "溫暖親切地",
    "clear": "清晰慢速地",
    "encouraging": "正向鼓勵地",
    "excited": "興奮開心地",
}

CHARACTER_REF_PROMPTS: dict[str, str] = {
    "03_assets/characters/brother_v1.png": (
        "Warm bright 3D Pixar-style animation, character turnaround reference sheet "
        "(front, side, back views) on a clean soft cream background, an 8-year-old "
        "Taiwanese boy with neat short black hair, sky-blue polo shirt, navy shorts, "
        "blue-and-white sneakers, wearing a navy-and-yellow school backpack with bright "
        "neon yellow-green reflective strips, friendly cheerful smile, soft studio lighting, 16:9."
    ),
    "03_assets/characters/sister_v1.png": (
        "Warm bright 3D Pixar-style animation, character turnaround reference sheet "
        "(front, side, back views) on a clean soft cream background, a 6-year-old "
        "Taiwanese girl with shoulder-length black hair in two small low pigtails with "
        "yellow hair clips, coral-orange t-shirt, light denim overall shorts, "
        "coral-and-white sneakers, wearing a mint-green school backpack with bright "
        "neon yellow-green reflective strips, bright friendly smile, soft studio lighting, 16:9."
    ),
}

CHILD_SAFE_NEGATIVE_PROMPT = (
    "blurry, distorted text, warped faces, dark gloomy lighting, scary, injury, "
    "blood, crash, collision, near-miss, running red light, jaywalking, "
    "right-hand drive, Japanese left-side traffic, commercial brand logos, real license plates"
)

SAMPLE_RATE_RE = re.compile(r"rate=(\d+)", re.IGNORECASE)


def load_dotenv(env_path: Path) -> None:
    """Load simple KEY=VALUE pairs from .env without overriding existing env vars."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


def load_manifest(manifest_path: Path) -> dict[str, Any]:
    if not manifest_path.exists():
        raise FileNotFoundError(f"找不到 manifest 檔案：{manifest_path}")
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(data.get("project_meta"), dict) or not isinstance(data.get("scenes"), list):
        raise ValueError(f"無效的 shot_manifest.json 結構：{manifest_path}")
    return data


def filter_scenes(scenes: list[dict[str, Any]], shots_arg: str | None) -> list[dict[str, Any]]:
    if not shots_arg:
        return scenes
    wanted = {s.strip().upper() for s in shots_arg.split(",") if s.strip()}
    selected = [s for s in scenes if str(s.get("shot_id", "")).upper() in wanted]
    missing = wanted - {str(s.get("shot_id", "")).upper() for s in selected}
    if missing:
        raise ValueError(f"manifest 中找不到指定鏡頭：{sorted(missing)}")
    return selected


def fmt_mmss(seconds: int | float) -> str:
    total = int(round(seconds))
    mins, secs = divmod(total, 60)
    return f"{mins:02d}:{secs:02d}"


def fmt_srt_time(seconds: int | float) -> str:
    total_ms = int(round(seconds * 1000))
    hours, rem = divmod(total_ms, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def parse_sample_rate(mime_type: str | None, default: int = 24000) -> int:
    if not mime_type:
        return default
    match = SAMPLE_RATE_RE.search(mime_type)
    return int(match.group(1)) if match else default


def write_audio_bytes_as_wav(dest: Path, audio_bytes: bytes, mime_type: str | None = None) -> None:
    """Write either RIFF/WAV bytes directly or wrap raw 16-bit mono PCM in WAV."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if audio_bytes[:4] == b"RIFF":
        dest.write_bytes(audio_bytes)
        return
    rate = parse_sample_rate(mime_type, default=24000)
    with wave.open(str(dest), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(audio_bytes)


def build_tts_prompt(speaker: str, tone: str, text: str) -> str:
    profile = SPEAKER_VOICES.get(speaker, SPEAKER_VOICES["narrator"])
    tone_zh = TONE_LABELS.get(tone, "溫暖清晰地")
    return (
        f"請以台灣國語（繁體中文）{tone_zh}朗讀以下兒童交通安全短片台詞。"
        f"角色設定：{profile['persona']}。語氣自然友善、吐字清楚，不要加入額外解釋或前導語：\n"
        f"{text}"
    )


def estimate_veo_cost_range(model: str, total_seconds: int) -> tuple[float, float]:
    lower = model.lower()
    if "fast" in lower or "lite" in lower:
        return total_seconds * 0.05, total_seconds * 0.15
    return total_seconds * 0.40, total_seconds * 0.60


def require_genai_client() -> tuple[Any, Any]:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_google_ai_studio_api_key_here":
        raise RuntimeError(
            "缺少有效的 GEMINI_API_KEY。\n"
            "請複製 .env.example 為 .env 並填入 Google AI Studio API Key，"
            "或先加上 --dry-run 預覽。"
        )
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise RuntimeError(
            "尚未安裝 `google-genai` 套件。\n"
            "請執行：pip3 install -r requirements.txt"
        ) from exc
    return genai.Client(api_key=api_key), types


def resolve_media_file(
    base_dir: Path,
    episode_id: str,
    shot_id: str,
    ext: str,
) -> Path | None:
    nested = base_dir / episode_id / f"{shot_id}.{ext}"
    if nested.exists():
        return nested
    flat = base_dir / f"{shot_id}.{ext}"
    if flat.exists():
        return flat
    return None


def stage_export_flow(
    meta: dict[str, Any],
    scenes: list[dict[str, Any]],
    output_dir: Path,
) -> Path:
    episode_id = meta["id"]
    out_path = output_dir / "video_clips" / f"{episode_id}_flow_prompts.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    all_refs: list[str] = []
    for scene in scenes:
        for ref in scene.get("visual", {}).get("reference_assets", []):
            if ref not in all_refs:
                all_refs.append(ref)

    lines: list[str] = [
        f"# {meta['title']}（{episode_id}）— Google Flow 逐鏡貼上清單",
        "",
        f"- **目標規格**：`{meta.get('aspect_ratio', '16:9')}` / `{meta.get('fps', 24)}fps` / 總長 `{meta.get('total_duration_sec', 0)}s`",
        f"- **風格預設**：`{meta.get('style_preset', '3d-pixar-taiwan-street')}`",
        f"- **匯出鏡頭數**：{len(scenes)} 鏡",
        f"- **建議影片存放路徑**：`04_output/video_clips/{episode_id}/<SHOT_ID>.mp4`（亦支援直接放在 `04_output/video_clips/<SHOT_ID>.mp4`）",
        "",
        "## 1. 共用參考資產檢查（上傳至 Google Flow 前準備）",
        "",
        "| 資產路徑 | 本機狀態 | 建議用途 |",
        "| :--- | :---: | :--- |",
    ]
    for ref in all_refs:
        exists = (PROJECT_ROOT / ref).exists()
        status = "✅ 已就緒" if exists else "⬜ 待生成"
        role_hint = "主角基準圖（鎖定外型與反光條）" if "/characters/" in ref else "台灣街景環境參考圖"
        lines.append(f"| `{ref}` | {status} | {role_hint} |")

    lines.extend([
        "",
        "### 主角基準圖快速生成 Prompt（可於 Google AI Studio / Flow 先行生成）",
        "",
    ])
    for ref_path, ref_prompt in CHARACTER_REF_PROMPTS.items():
        lines.extend([
            f"#### `{ref_path}`",
            "```text",
            ref_prompt,
            "```",
            "",
        ])

    lines.extend([
        "## 2. 逐鏡影片生成卡片（Google Flow / Veo）",
        "",
        "> 提醒：建議統一選取 `16:9`，若單鏡預設為 8 秒，本機執行 `--stage assemble` 時會依 `duration_sec` 自動裁切對齊。",
        "",
    ])

    for scene in scenes:
        sid = scene["shot_id"]
        start_s = scene.get("start_sec", 0)
        end_s = scene.get("end_sec", 0)
        dur = scene.get("duration_sec", end_s - start_s)
        visual = scene.get("visual", {})
        vo = scene.get("audio", {}).get("voiceover", {})
        refs = visual.get("reference_assets", [])
        speaker_info = SPEAKER_VOICES.get(vo.get("speaker", "narrator"), SPEAKER_VOICES["narrator"])

        lines.extend([
            f"### {sid}（{fmt_mmss(start_s)} - {fmt_mmss(end_s)}，{dur}s）",
            f"- **景別**：`{visual.get('shot_type', '')}`",
            f"- **上傳參考圖**：{', '.join(f'`{r}`' for r in refs) if refs else '無'}",
            f"- **下載檔名**：`04_output/video_clips/{episode_id}/{sid}.mp4`",
            f"- **中文配音（{speaker_info['label']} / `{vo.get('tone', '')}`）**：{vo.get('text', '')}",
            "- **英文 `video_prompt`（直接複製）**：",
            "```text",
            visual.get("video_prompt", "").strip(),
            "```",
            "",
        ])

    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[EXPORT-FLOW] 已產出：{out_path}")
    return out_path


def stage_subtitles(
    meta: dict[str, Any],
    scenes: list[dict[str, Any]],
    output_dir: Path,
) -> Path:
    episode_id = meta["id"]
    out_path = output_dir / "subtitles" / f"{episode_id}.srt"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    blocks: list[str] = []
    for idx, scene in enumerate(scenes, start=1):
        start_s = scene.get("start_sec", 0)
        end_s = scene.get("end_sec", start_s + scene.get("duration_sec", 0))
        text = scene.get("audio", {}).get("voiceover", {}).get("text", "").strip()
        blocks.append(f"{idx}\n{fmt_srt_time(start_s)} --> {fmt_srt_time(end_s)}\n{text}")

    out_path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    print(f"[SUBTITLES] 已產出：{out_path}（{len(blocks)} 條字幕）")
    return out_path


def probe_duration_sec(media_path: Path) -> float:
    """Return media duration in seconds using ffprobe."""
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0 or not res.stdout.strip():
        raise RuntimeError(f"無法讀取媒體長度：{media_path}")
    return float(res.stdout.strip())


def build_atempo_chain(speed: float) -> str:
    """Chain FFmpeg atempo filters safely within [0.5, 2.0]."""
    parts: list[str] = []
    remaining = speed
    while remaining > 2.0:
        parts.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5:
        parts.append("atempo=0.5")
        remaining /= 0.5
    parts.append(f"atempo={remaining:.4f}")
    return ",".join(parts)


MACOS_SPEAKER_PROFILES: dict[str, dict[str, float | str | int]] = {
    "brother": {"voice": "Meijia", "rate": 195, "pitch": 1.07},
    "sister": {"voice": "Meijia", "rate": 195, "pitch": 1.16},
    "narrator": {"voice": "Meijia", "rate": 185, "pitch": 1.00},
    "driver": {"voice": "Meijia", "rate": 180, "pitch": 0.90},
}


def stage_tts(
    meta: dict[str, Any],
    scenes: list[dict[str, Any]],
    output_dir: Path,
    tts_model: str,
    tts_engine: str,
    overwrite: bool,
    dry_run: bool,
) -> None:
    episode_id = meta["id"]
    tts_dir = output_dir / "tts" / episode_id

    if dry_run:
        label = "macos:Meijia" if tts_engine == "macos" else tts_model
        print(f"[TTS DRY-RUN] engine={tts_engine}, model={label}, output_dir={tts_dir}")
        for scene in scenes:
            sid = scene["shot_id"]
            vo = scene.get("audio", {}).get("voiceover", {})
            speaker = vo.get("speaker", "narrator")
            tone = vo.get("tone", "warm")
            text = vo.get("text", "")
            voice_name = (
                str(MACOS_SPEAKER_PROFILES.get(speaker, MACOS_SPEAKER_PROFILES["narrator"])["voice"])
                if tts_engine == "macos"
                else SPEAKER_VOICES.get(speaker, SPEAKER_VOICES["narrator"])["voice_name"]
            )
            dest = tts_dir / f"{sid}.wav"
            state = "SKIP (exists)" if dest.exists() and not overwrite else "GENERATE"
            print(f"  - {sid} [{state}] speaker={speaker} voice={voice_name} tone={tone} -> {dest}")
            print(f"    text: {text}")
        return

    if tts_engine == "macos":
        if not shutil.which("say") or not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            raise RuntimeError("macOS 本機配音需要 `say`、`ffmpeg` 與 `ffprobe`。請先執行：brew install ffmpeg")
        tts_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="xtraffic_say_") as tmp_str:
            tmp_dir = Path(tmp_str)
            for scene in scenes:
                sid = scene["shot_id"]
                dest = tts_dir / f"{sid}.wav"
                if dest.exists() and not overwrite:
                    print(f"[TTS:macOS] 略過已存在：{dest}")
                    continue

                vo = scene.get("audio", {}).get("voiceover", {})
                speaker = vo.get("speaker", "narrator")
                text = vo.get("text", "").strip()
                dur_limit = float(scene.get("duration_sec", 6)) - 0.30
                profile = MACOS_SPEAKER_PROFILES.get(speaker, MACOS_SPEAKER_PROFILES["narrator"])
                voice = str(profile["voice"])
                rate = int(profile["rate"])
                pitch = float(profile["pitch"])

                aiff_path = tmp_dir / f"{sid}.aiff"
                base_wav = tmp_dir / f"{sid}_base.wav"
                run_cmd(["say", "-v", voice, "-r", str(rate), "-o", str(aiff_path), text])

                # Apply gentle pitch differentiation while preserving natural speech tempo
                # Note: resample to 48000 Hz FIRST because macOS `say` emits 22050 Hz AIFF
                if abs(pitch - 1.0) > 0.001:
                    af = f"aresample=48000,asetrate=48000*{pitch:.4f},aresample=48000,{build_atempo_chain(1.0 / pitch)}"
                else:
                    af = "aresample=48000"

                run_cmd([
                    "ffmpeg", "-y", "-v", "error",
                    "-i", str(aiff_path),
                    "-af", af,
                    "-ar", "48000", "-ac", "2",
                    str(base_wav),
                ])

                spoken_dur = probe_duration_sec(base_wav)
                if spoken_dur > dur_limit and dur_limit > 1.0:
                    fit_speed = min(spoken_dur / dur_limit, 1.30)
                    print(
                        f"[TTS:macOS] {sid} ({speaker}) 語音 {spoken_dur:.2f}s > 鏡頭上限 {dur_limit:.2f}s，"
                        f"自動微調語速 ×{fit_speed:.2f}"
                    )
                    run_cmd([
                        "ffmpeg", "-y", "-v", "error",
                        "-i", str(base_wav),
                        "-af", f"{build_atempo_chain(fit_speed)},aresample=48000",
                        "-ar", "48000", "-ac", "2",
                        str(dest),
                    ])
                else:
                    shutil.copy2(base_wav, dest)

                final_dur = probe_duration_sec(dest)
                print(f"[TTS:macOS] 已儲存：{dest}（{speaker}, {final_dur:.2f}s）")
        return

    client, types = require_genai_client()
    tts_dir.mkdir(parents=True, exist_ok=True)

    for scene in scenes:
        sid = scene["shot_id"]
        dest = tts_dir / f"{sid}.wav"
        if dest.exists() and not overwrite:
            print(f"[TTS] 略過已存在：{dest}")
            continue

        vo = scene.get("audio", {}).get("voiceover", {})
        speaker = vo.get("speaker", "narrator")
        tone = vo.get("tone", "warm")
        text = vo.get("text", "")
        voice_name = SPEAKER_VOICES.get(speaker, SPEAKER_VOICES["narrator"])["voice_name"]
        prompt = build_tts_prompt(speaker, tone, text)

        print(f"[TTS] 生成 {sid} ({speaker} / {voice_name}) ...")
        config = types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=voice_name
                    )
                )
            ),
        )
        response = client.models.generate_content(
            model=tts_model,
            contents=prompt,
            config=config,
        )
        inline_data = response.candidates[0].content.parts[0].inline_data
        write_audio_bytes_as_wav(dest, inline_data.data, getattr(inline_data, "mime_type", None))
        print(f"[TTS] 已儲存：{dest}")


def stage_animatic(
    meta: dict[str, Any],
    scenes: list[dict[str, Any]],
    output_dir: Path,
    overwrite: bool,
    dry_run: bool,
) -> None:
    """Turn 3D keyframe PNGs into smooth 1920x1080 24fps Ken Burns MP4 clips."""
    episode_id = meta["id"]
    fps = int(meta.get("fps", 24))
    clip_dir = output_dir / "video_clips" / episode_id
    frame_dir = clip_dir / "frames"

    if dry_run:
        print(f"[ANIMATIC DRY-RUN] frames_dir={frame_dir} -> clip_dir={clip_dir}")
        for scene in scenes:
            sid = scene["shot_id"]
            src = frame_dir / f"{sid}.png"
            dest = clip_dir / f"{sid}.mp4"
            state = "SKIP (mp4 exists)" if dest.exists() and not overwrite else ("READY" if src.exists() else "MISSING FRAME")
            print(f"  - {sid} [{state}] {scene.get('duration_sec', 0)}s {src.name} -> {dest.name}")
        return

    if not shutil.which("ffmpeg"):
        raise RuntimeError("本機尚未安裝 `ffmpeg`。請先執行：brew install ffmpeg")

    clip_dir.mkdir(parents=True, exist_ok=True)
    for idx, scene in enumerate(scenes):
        sid = scene["shot_id"]
        dest = clip_dir / f"{sid}.mp4"
        if dest.exists() and not overwrite:
            print(f"[ANIMATIC] 略過已存在：{dest}")
            continue

        frame = frame_dir / f"{sid}.png"
        if not frame.exists():
            jpg_alt = frame_dir / f"{sid}.jpg"
            if jpg_alt.exists():
                frame = jpg_alt
            else:
                raise FileNotFoundError(f"找不到關鍵幀圖片：{frame}")

        dur = float(scene.get("duration_sec", 6))
        total_frames = int(round(dur * fps))
        shot_type = str(scene.get("visual", {}).get("shot_type", ""))

        # Smooth, gentle Ken Burns motion varied by shot type
        if "tracking" in shot_type:
            # Gentle left-to-right tracking pan with slight zoom
            z_expr = "1.08"
            x_expr = f"(iw-iw/zoom)*on/{max(total_frames - 1, 1)}"
            y_expr = "(ih-ih/zoom)/2"
        elif "wide" in shot_type or "celebratory" in shot_type:
            # Slow pull-out reveal
            z_expr = f"1.12-0.08*on/{max(total_frames - 1, 1)}"
            x_expr = "(iw-iw/zoom)/2"
            y_expr = "(ih-ih/zoom)/2"
        elif idx % 2 == 0:
            # Gentle zoom-in
            z_expr = f"1.0+0.09*on/{max(total_frames - 1, 1)}"
            x_expr = "(iw-iw/zoom)/2"
            y_expr = "(ih-ih/zoom)/2"
        else:
            # Gentle zoom-out
            z_expr = f"1.09-0.07*on/{max(total_frames - 1, 1)}"
            x_expr = "(iw-iw/zoom)/2"
            y_expr = "(ih-ih/zoom)/2"

        vf = (
            "scale=3840:2160:force_original_aspect_ratio=increase,"
            "crop=3840:2160,"
            f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={total_frames}:s=1920x1080:fps={fps},"
            "format=yuv420p"
        )
        print(f"[ANIMATIC] 製作 {sid} ({dur:.0f}s, {shot_type}) ...")
        run_cmd([
            "ffmpeg", "-y", "-v", "error",
            "-loop", "1",
            "-i", str(frame),
            "-vf", vf,
            "-t", f"{dur:.3f}",
            "-r", str(fps),
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "18",
            "-pix_fmt", "yuv420p",
            str(dest),
        ])
        print(f"[ANIMATIC] 已儲存：{dest}")


def stage_video(
    meta: dict[str, Any],
    scenes: list[dict[str, Any]],
    output_dir: Path,
    veo_model: str,
    resolution: str,
    overwrite: bool,
    dry_run: bool,
) -> None:
    episode_id = meta["id"]
    clip_dir = output_dir / "video_clips" / episode_id
    aspect_ratio = meta.get("aspect_ratio", "16:9")

    pending = [
        s for s in scenes
        if overwrite or resolve_media_file(output_dir / "video_clips", episode_id, s["shot_id"], "mp4") is None
    ]
    total_sec = sum(int(s.get("duration_sec", 0)) for s in pending)
    low_usd, high_usd = estimate_veo_cost_range(veo_model, total_sec)

    if dry_run:
        print(
            f"[VIDEO DRY-RUN] model={veo_model}, resolution={resolution}, "
            f"aspect_ratio={aspect_ratio}, pending_shots={len(pending)}/{len(scenes)}, "
            f"total_sec={total_sec}s"
        )
        print(f"[VIDEO DRY-RUN] 粗估 API 費用區間：約 ${low_usd:.2f} - ${high_usd:.2f} USD（未計重抽）")
        print(
            "[VIDEO DRY-RUN] 省錢提醒：若要吃 Google AI Pro 的每月 1,000 點，"
            "請先執行 `--stage export-flow` 並改用 Google Flow 網頁生成。"
        )
        for scene in scenes:
            sid = scene["shot_id"]
            existing = resolve_media_file(output_dir / "video_clips", episode_id, sid, "mp4")
            state = "SKIP (exists)" if existing and not overwrite else "GENERATE"
            dest = existing if existing and not overwrite else clip_dir / f"{sid}.mp4"
            print(f"  - {sid} [{state}] {scene.get('duration_sec', 0)}s -> {dest}")
        return

    client, types = require_genai_client()
    clip_dir.mkdir(parents=True, exist_ok=True)

    for scene in scenes:
        sid = scene["shot_id"]
        dest = clip_dir / f"{sid}.mp4"
        if not overwrite and resolve_media_file(output_dir / "video_clips", episode_id, sid, "mp4") is not None:
            print(f"[VIDEO] 略過已存在：{sid}")
            continue

        prompt = scene.get("visual", {}).get("video_prompt", "").strip()
        print(f"[VIDEO] 送出 {sid} ({veo_model}, {resolution}, {aspect_ratio}) ...")
        operation = client.models.generate_videos(
            model=veo_model,
            prompt=prompt,
            config=types.GenerateVideosConfig(
                aspect_ratio=aspect_ratio,
                resolution=resolution,
                negative_prompt=CHILD_SAFE_NEGATIVE_PROMPT,
            ),
        )
        while not operation.done:
            print(f"  ... 等待 {sid} 生成中（15s 後再次確認）")
            time.sleep(15)
            operation = client.operations.get(operation)

        if getattr(operation, "error", None):
            raise RuntimeError(f"{sid} 影片生成失敗：{operation.error}")

        generated_video = operation.response.generated_videos[0]
        client.files.download(file=generated_video.video)
        generated_video.video.save(str(dest))
        print(f"[VIDEO] 已儲存：{dest}")


def run_cmd(cmd: list[str]) -> None:
    result = subprocess.run(cmd, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"指令執行失敗（exit {result.returncode}）：{' '.join(cmd)}")


def escape_srt_filter_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def render_overlay_pngs_swift(
    meta: dict[str, Any],
    scenes: list[dict[str, Any]],
    out_dir: Path,
) -> dict[str, Path]:
    """Render crisp transparent 1920x1080 Traditional Chinese subtitle & title PNGs via macOS AppKit."""
    out_dir.mkdir(parents=True, exist_ok=True)
    spec_items: list[dict[str, str]] = []
    for idx, scene in enumerate(scenes):
        sid = scene["shot_id"]
        vo = scene.get("audio", {}).get("voiceover", {})
        text = str(vo.get("text", "")).strip()
        speaker = str(vo.get("speaker", "narrator"))
        speaker_tag = {
            "brother": "哥哥",
            "sister": "妹妹",
            "narrator": "",
            "driver": "駕駛",
        }.get(speaker, "")
        display_text = f"{speaker_tag}：{text}" if speaker_tag else text
        title_text = str(meta.get("title", "")).strip() if idx == 0 else ""
        spec_items.append({
            "shot_id": sid,
            "text": display_text,
            "title": title_text,
            "out_path": str(out_dir / f"{sid}.png"),
        })

    spec_path = out_dir / "overlays_spec.json"
    spec_path.write_text(json.dumps(spec_items, ensure_ascii=False, indent=2), encoding="utf-8")

    swift_code = r"""
import AppKit
import Foundation

struct Item: Decodable {
    let shot_id: String
    let text: String
    let title: String
    let out_path: String
}

let specPath = CommandLine.arguments[1]
let data = try Data(contentsOf: URL(fileURLWithPath: specPath))
let items = try JSONDecoder().decode([Item].self, from: data)

func pickFont(size: CGFloat, bold: Bool) -> NSFont {
    let names = bold
        ? ["PingFangTC-Semibold", "STHeitiTC-Medium", "HiraginoSans-W6"]
        : ["PingFangTC-Medium", "STHeitiTC-Medium", "HiraginoSans-W3"]
    for n in names {
        if let f = NSFont(name: n, size: size) { return f }
    }
    return bold ? NSFont.boldSystemFont(ofSize: size) : NSFont.systemFont(ofSize: size)
}

let W = 1920
let H = 1080

for item in items {
    guard let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil,
        pixelsWide: W,
        pixelsHigh: H,
        bitsPerSample: 8,
        samplesPerPixel: 4,
        hasAlpha: true,
        isPlanar: false,
        colorSpaceName: .deviceRGB,
        bytesPerRow: 0,
        bitsPerPixel: 0
    ) else { continue }

    NSGraphicsContext.saveGraphicsState()
    let ctx = NSGraphicsContext(bitmapImageRep: rep)!
    NSGraphicsContext.current = ctx

    NSColor.clear.set()
    NSRect(x: 0, y: 0, width: W, height: H).fill()

    // Opening title banner (shot 0 only)
    if !item.title.isEmpty {
        let titleFont = pickFont(size: 56, bold: true)
        let titlePara = NSMutableParagraphStyle()
        titlePara.alignment = .center
        let titleAttrs: [NSAttributedString.Key: Any] = [
            .font: titleFont,
            .foregroundColor: NSColor(calibratedRed: 1.0, green: 0.99, blue: 0.95, alpha: 1.0),
            .paragraphStyle: titlePara,
        ]
        let tStr = NSAttributedString(string: item.title, attributes: titleAttrs)
        let tRect = tStr.boundingRect(
            with: NSSize(width: 1520, height: 180),
            options: [.usesLineFragmentOrigin, .usesFontLeading]
        )
        let padX: CGFloat = 56
        let padY: CGFloat = 28
        let boxW = tRect.width + padX * 2
        let boxH = tRect.height + padY * 2
        let boxX = (CGFloat(W) - boxW) / 2.0
        let boxY = CGFloat(H) - 180 - boxH / 2.0
        let bgRect = NSRect(x: boxX, y: boxY, width: boxW, height: boxH)

        let shadow = NSShadow()
        shadow.shadowOffset = NSSize(width: 0, height: -4)
        shadow.shadowBlurRadius = 16
        shadow.shadowColor = NSColor(calibratedWhite: 0, alpha: 0.32)
        shadow.set()

        let pill = NSBezierPath(roundedRect: bgRect, xRadius: 34, yRadius: 34)
        NSColor(calibratedRed: 0.08, green: 0.42, blue: 0.68, alpha: 0.88).setFill()
        pill.fill()

        NSGraphicsContext.current?.cgContext.setShadow(offset: .zero, blur: 0)
        NSColor(calibratedRed: 1.0, green: 0.90, blue: 0.32, alpha: 0.95).setStroke()
        pill.lineWidth = 5
        pill.stroke()

        tStr.draw(in: NSRect(x: boxX + padX, y: boxY + padY - 2, width: tRect.width + 4, height: tRect.height + 4))
    }

    // Bottom subtitle pill
    if !item.text.isEmpty {
        let subFont = pickFont(size: 40, bold: true)
        let para = NSMutableParagraphStyle()
        para.alignment = .center
        para.lineSpacing = 8
        let attrs: [NSAttributedString.Key: Any] = [
            .font: subFont,
            .foregroundColor: NSColor.white,
            .paragraphStyle: para,
        ]
        let aStr = NSAttributedString(string: item.text, attributes: attrs)
        let maxW: CGFloat = 1580
        let bounds = aStr.boundingRect(
            with: NSSize(width: maxW, height: 260),
            options: [.usesLineFragmentOrigin, .usesFontLeading]
        )
        let padX: CGFloat = 42
        let padY: CGFloat = 18
        let boxW = min(maxW, ceil(bounds.width)) + padX * 2
        let boxH = ceil(bounds.height) + padY * 2
        let boxX = (CGFloat(W) - boxW) / 2.0
        let boxY: CGFloat = 48
        let pillRect = NSRect(x: boxX, y: boxY, width: boxW, height: boxH)

        let pill = NSBezierPath(roundedRect: pillRect, xRadius: 24, yRadius: 24)
        NSColor(calibratedRed: 0.08, green: 0.10, blue: 0.14, alpha: 0.78).setFill()
        pill.fill()

        aStr.draw(in: NSRect(x: boxX + padX, y: boxY + padY - 2, width: min(maxW, ceil(bounds.width)) + 4, height: ceil(bounds.height) + 4))
    }

    NSGraphicsContext.restoreGraphicsState()
    if let png = rep.representation(using: .png, properties: [:]) {
        try png.write(to: URL(fileURLWithPath: item.out_path))
    }
}
"""
    swift_path = out_dir / "render_overlays.swift"
    swift_path.write_text(swift_code, encoding="utf-8")
    module_cache = Path("/tmp/xtraffic_swift_module_cache")
    module_cache.mkdir(parents=True, exist_ok=True)
    run_cmd(["swift", "-module-cache-path", str(module_cache), str(swift_path), str(spec_path)])
    return {item["shot_id"]: Path(item["out_path"]) for item in spec_items}


def stage_assemble(
    meta: dict[str, Any],
    scenes: list[dict[str, Any]],
    output_dir: Path,
    bgm_path: Path | None,
    bgm_volume: float,
    burn_subtitles: bool,
    dry_run: bool,
) -> None:
    episode_id = meta["id"]
    fps = int(meta.get("fps", 24))
    srt_path = stage_subtitles(meta, scenes, output_dir)
    final_path = output_dir / "final" / f"{episode_id}.mp4"

    clip_map: dict[str, Path | None] = {}
    tts_map: dict[str, Path | None] = {}
    for scene in scenes:
        sid = scene["shot_id"]
        clip_map[sid] = resolve_media_file(output_dir / "video_clips", episode_id, sid, "mp4")
        tts_map[sid] = resolve_media_file(output_dir / "tts", episode_id, sid, "wav")

    missing_clips = [sid for sid, p in clip_map.items() if p is None]
    missing_tts = [sid for sid, p in tts_map.items() if p is None]

    if dry_run:
        print(f"[ASSEMBLE DRY-RUN] target={final_path} (1920x1080, {fps}fps, yuv420p)")
        print(f"  - 可用影片片段：{len(scenes) - len(missing_clips)}/{len(scenes)}")
        if missing_clips:
            print(f"  - 缺少影片片段：{missing_clips}")
        print(f"  - 可用配音檔案：{len(scenes) - len(missing_tts)}/{len(scenes)}")
        if missing_tts:
            print(f"  - 缺少配音檔案（正式合成時將自動補靜音）：{missing_tts}")
        print(f"  - 字幕檔：{srt_path}（mode={'burn-in' if burn_subtitles else 'soft mov_text'}）")
        if bgm_path:
            print(f"  - BGM：{bgm_path}（volume={bgm_volume}）")
        print(
            "  - FFmpeg 流程：逐鏡正規化(1920x1080/24fps/48kHz stereo + 裁切 duration_sec) "
            "-> concat -> 混音 BGM（若有）-> 封裝/燒錄 SRT 字幕"
        )
        return

    if not shutil.which("ffmpeg"):
        raise RuntimeError(
            "本機尚未安裝 `ffmpeg`。\n"
            "macOS 請先執行：brew install ffmpeg"
        )
    if missing_clips:
        raise RuntimeError(
            f"缺少以下影片片段，無法合成：{missing_clips}\n"
            f"請先將片段放入 `04_output/video_clips/{episode_id}/<SHOT_ID>.mp4` "
            f"或 `04_output/video_clips/<SHOT_ID>.mp4`。"
        )
    if bgm_path and not bgm_path.exists():
        raise FileNotFoundError(f"找不到指定的 BGM 檔案：{bgm_path}")

    final_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="xtraffic_assemble_") as tmp_str:
        tmp_dir = Path(tmp_str)
        norm_paths: list[Path] = []
        overlay_map: dict[str, Path] = {}
        use_swift_overlays = burn_subtitles and shutil.which("swift") is not None
        if use_swift_overlays:
            print("[ASSEMBLE] 使用 macOS AppKit/CoreGraphics 渲染清晰繁中字幕與片頭字卡 ...")
            overlay_map = render_overlay_pngs_swift(meta, scenes, tmp_dir / "overlays")

        for idx, scene in enumerate(scenes):
            sid = scene["shot_id"]
            dur = float(scene.get("duration_sec", 0))
            clip = clip_map[sid]
            assert clip is not None
            tts = tts_map[sid]
            norm_out = tmp_dir / f"{sid}.mp4"
            norm_paths.append(norm_out)

            scale_vf = (
                "scale=1920:1080:force_original_aspect_ratio=decrease,"
                "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1"
            )
            fade_parts: list[str] = []
            if idx == 0:
                fade_parts.append("fade=t=in:st=0:d=0.35")
            if idx == len(scenes) - 1 and dur > 0.8:
                fade_parts.append(f"fade=t=out:st={dur - 0.6:.3f}:d=0.6")
            if fade_parts:
                scale_vf = f"{scale_vf},{','.join(fade_parts)}"

            cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(clip)]
            if tts is not None:
                cmd.extend(["-i", str(tts)])
                af = f"apad=whole_dur={dur:.3f},atrim=0:{dur:.3f},asetpts=PTS-STARTPTS"
            else:
                cmd.extend([
                    "-f", "lavfi",
                    "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
                ])
                af = f"atrim=0:{dur:.3f},asetpts=PTS-STARTPTS"

            overlay_png = overlay_map.get(sid)
            if overlay_png is not None and overlay_png.exists():
                cmd.extend(["-loop", "1", "-i", str(overlay_png)])
                cmd.extend([
                    "-filter_complex",
                    f"[0:v]{scale_vf}[bg];[bg][2:v]overlay=0:0:shortest=1[vout]",
                    "-map", "[vout]",
                    "-map", "1:a:0",
                    "-af", af,
                ])
            else:
                cmd.extend([
                    "-vf", scale_vf,
                    "-map", "0:v:0",
                    "-map", "1:a:0",
                    "-af", af,
                ])

            cmd.extend([
                "-r", str(fps),
                "-t", f"{dur:.3f}",
                "-c:v", "libx264",
                "-preset", "medium",
                "-crf", "18",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-ar", "48000",
                "-ac", "2",
                "-b:a", "192k",
                str(norm_out),
            ])
            print(f"[ASSEMBLE] 正規化 {sid} ({dur:.0f}s) ...")
            run_cmd(cmd)

        concat_list = tmp_dir / "concat.txt"
        concat_list.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in norm_paths) + "\n",
            encoding="utf-8",
        )
        merged_mp4 = tmp_dir / "merged.mp4"
        run_cmd([
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_list),
            "-c", "copy",
            str(merged_mp4),
        ])

        working_mp4 = merged_mp4
        if bgm_path is not None:
            with_bgm = tmp_dir / "with_bgm.mp4"
            print(f"[ASSEMBLE] 混音 BGM（volume={bgm_volume}）...")
            run_cmd([
                "ffmpeg", "-y", "-v", "error",
                "-i", str(merged_mp4),
                "-stream_loop", "-1",
                "-i", str(bgm_path),
                "-filter_complex",
                f"[1:a]volume={bgm_volume}[bgm];[0:a][bgm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]",
                "-map", "0:v:0",
                "-map", "[aout]",
                "-c:v", "copy",
                "-c:a", "aac",
                "-ar", "48000",
                "-ac", "2",
                "-b:a", "192k",
                str(with_bgm),
            ])
            working_mp4 = with_bgm

        if burn_subtitles and use_swift_overlays:
            print("[ASSEMBLE] 輸出含繁中字幕與片頭字卡之最終成片 ...")
            shutil.copy2(working_mp4, final_path)
        elif burn_subtitles:
            print("[ASSEMBLE] 燒錄字幕並輸出最終成片 ...")
            escaped = escape_srt_filter_path(srt_path)
            sub_style = (
                "FontName=STHeiti,FontSize=20,PrimaryColour=&H00FFFFFF,"
                "OutlineColour=&H00202020,BorderStyle=1,Outline=2,Shadow=1,MarginV=24"
            )
            run_cmd([
                "ffmpeg", "-y", "-v", "error",
                "-i", str(working_mp4),
                "-vf", f"subtitles='{escaped}':force_style='{sub_style}'",
                "-c:v", "libx264",
                "-preset", "medium",
                "-crf", "18",
                "-pix_fmt", "yuv420p",
                "-c:a", "copy",
                str(final_path),
            ])
        else:
            print("[ASSEMBLE] 封裝軟字幕並輸出最終成片 ...")
            run_cmd([
                "ffmpeg", "-y", "-v", "error",
                "-i", str(working_mp4),
                "-i", str(srt_path),
                "-map", "0:v:0",
                "-map", "0:a:0",
                "-map", "1:0",
                "-c:v", "copy",
                "-c:a", "copy",
                "-c:s", "mov_text",
                "-metadata:s:s:0", "language=zho",
                str(final_path),
            ])

    print(f"[ASSEMBLE] 完成！最終成片：{final_path}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="兒童交通安全短片混合產製管線（Google Flow + AI Studio API + 本機 FFmpeg）",
    )
    parser.add_argument(
        "--manifest",
        required=True,
        type=Path,
        help="shot_manifest.json 路徑",
    )
    parser.add_argument(
        "--stage",
        default="export-flow",
        choices=("export-flow", "subtitles", "tts", "animatic", "video", "assemble", "all"),
        help="要執行的階段（預設：export-flow，完全免費本機匯出）",
    )
    parser.add_argument(
        "--tts-engine",
        default="gemini",
        choices=("gemini", "macos"),
        help="配音引擎：gemini（Google AI Studio API）或 macos（本機免費台灣中文語音 Meijia）",
    )
    parser.add_argument(
        "--shots",
        default=None,
        help="選填：僅處理指定鏡頭 ID（逗號分隔，如 SC01-SH01,SC01-SH02）",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="預覽操作與費用估算，不呼叫付費 API 也不執行 FFmpeg",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="覆蓋已存在的輸出檔（預設跳過以支援續跑）",
    )
    parser.add_argument(
        "--output-dir",
        default=Path("04_output"),
        type=Path,
        help="輸出根目錄（預設：04_output）",
    )
    parser.add_argument(
        "--tts-model",
        default=None,
        help=f"覆寫 Gemini TTS 模型名稱（預設環境變數 GEMINI_TTS_MODEL 或 {DEFAULT_TTS_MODEL}）",
    )
    parser.add_argument(
        "--veo-model",
        default=None,
        help=f"覆寫 Veo 模型名稱（預設環境變數 GEMINI_VEO_MODEL 或 {DEFAULT_VEO_MODEL}）",
    )
    parser.add_argument(
        "--resolution",
        default=None,
        choices=("720p", "1080p"),
        help=f"Veo 輸出解析度（預設環境變數 VEO_RESOLUTION 或 {DEFAULT_VEO_RESOLUTION}）",
    )
    parser.add_argument(
        "--bgm",
        default=None,
        type=Path,
        help="選填：assemble 階段要混音的背景音樂檔案路徑",
    )
    parser.add_argument(
        "--bgm-volume",
        default=0.15,
        type=float,
        help="BGM 音量倍率（預設：0.15）",
    )
    parser.add_argument(
        "--burn-subtitles",
        action="store_true",
        help="assemble 階段直接將 SRT 燒錄進畫面（預設封裝為 mov_text 軟字幕）",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    load_dotenv(PROJECT_ROOT / ".env")
    args = build_parser().parse_args(argv)

    tts_model = args.tts_model or os.environ.get("GEMINI_TTS_MODEL") or DEFAULT_TTS_MODEL
    veo_model = args.veo_model or os.environ.get("GEMINI_VEO_MODEL") or DEFAULT_VEO_MODEL
    resolution = args.resolution or os.environ.get("VEO_RESOLUTION") or DEFAULT_VEO_RESOLUTION

    try:
        manifest = load_manifest(args.manifest)
        meta = manifest["project_meta"]
        scenes = filter_scenes(manifest["scenes"], args.shots)

        if args.stage == "export-flow":
            stage_export_flow(meta, scenes, args.output_dir)
        elif args.stage == "subtitles":
            stage_subtitles(meta, scenes, args.output_dir)
        elif args.stage == "tts":
            stage_tts(meta, scenes, args.output_dir, tts_model, args.tts_engine, args.overwrite, args.dry_run)
        elif args.stage == "animatic":
            stage_animatic(meta, scenes, args.output_dir, args.overwrite, args.dry_run)
        elif args.stage == "video":
            stage_video(meta, scenes, args.output_dir, veo_model, resolution, args.overwrite, args.dry_run)
        elif args.stage == "assemble":
            stage_assemble(
                meta,
                scenes,
                args.output_dir,
                args.bgm,
                args.bgm_volume,
                args.burn_subtitles,
                args.dry_run,
            )
        elif args.stage == "all":
            print("[ALL] 依序執行：subtitles -> tts -> video -> assemble")
            stage_subtitles(meta, scenes, args.output_dir)
            stage_tts(meta, scenes, args.output_dir, tts_model, args.tts_engine, args.overwrite, args.dry_run)
            stage_video(meta, scenes, args.output_dir, veo_model, resolution, args.overwrite, args.dry_run)
            stage_assemble(
                meta,
                scenes,
                args.output_dir,
                args.bgm,
                args.bgm_volume,
                args.burn_subtitles,
                args.dry_run,
            )
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
