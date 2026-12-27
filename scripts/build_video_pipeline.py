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


def stage_tts(
    meta: dict[str, Any],
    scenes: list[dict[str, Any]],
    output_dir: Path,
    tts_model: str,
    overwrite: bool,
    dry_run: bool,
) -> None:
    episode_id = meta["id"]
    tts_dir = output_dir / "tts" / episode_id

    if dry_run:
        print(f"[TTS DRY-RUN] model={tts_model}, output_dir={tts_dir}")
        for scene in scenes:
            sid = scene["shot_id"]
            vo = scene.get("audio", {}).get("voiceover", {})
            speaker = vo.get("speaker", "narrator")
            tone = vo.get("tone", "warm")
            text = vo.get("text", "")
            voice_name = SPEAKER_VOICES.get(speaker, SPEAKER_VOICES["narrator"])["voice_name"]
            dest = tts_dir / f"{sid}.wav"
            state = "SKIP (exists)" if dest.exists() and not overwrite else "GENERATE"
            print(f"  - {sid} [{state}] speaker={speaker} voice={voice_name} tone={tone} -> {dest}")
            print(f"    text: {text}")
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

        for scene in scenes:
            sid = scene["shot_id"]
            dur = float(scene.get("duration_sec", 0))
            clip = clip_map[sid]
            assert clip is not None
            tts = tts_map[sid]
            norm_out = tmp_dir / f"{sid}.mp4"
            norm_paths.append(norm_out)

            vf = (
                "scale=1920:1080:force_original_aspect_ratio=decrease,"
                "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1"
            )
            cmd = ["ffmpeg", "-y", "-i", str(clip)]
            if tts is not None:
                cmd.extend(["-i", str(tts)])
                af = f"apad=whole_dur={dur:.3f},atrim=0:{dur:.3f},asetpts=PTS-STARTPTS"
                cmd.extend([
                    "-map", "0:v:0",
                    "-map", "1:a:0",
                    "-af", af,
                ])
            else:
                cmd.extend([
                    "-f", "lavfi",
                    "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
                    "-map", "0:v:0",
                    "-map", "1:a:0",
                ])

            cmd.extend([
                "-vf", vf,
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
            "ffmpeg", "-y",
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
                "ffmpeg", "-y",
                "-i", str(merged_mp4),
                "-stream_loop", "-1",
                "-i", str(bgm_path),
                "-filter_complex",
                f"[1:a]volume={bgm_volume}[bgm];[0:a][bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]",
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

        if burn_subtitles:
            print("[ASSEMBLE] 燒錄字幕並輸出最終成片 ...")
            escaped = escape_srt_filter_path(srt_path)
            run_cmd([
                "ffmpeg", "-y",
                "-i", str(working_mp4),
                "-vf", f"subtitles='{escaped}'",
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
                "ffmpeg", "-y",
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
        choices=("export-flow", "subtitles", "tts", "video", "assemble", "all"),
        help="要執行的階段（預設：export-flow，完全免費本機匯出）",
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
            stage_tts(meta, scenes, args.output_dir, tts_model, args.overwrite, args.dry_run)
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
            stage_tts(meta, scenes, args.output_dir, tts_model, args.overwrite, args.dry_run)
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
