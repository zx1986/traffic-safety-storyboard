#!/usr/bin/env python3
"""Validate script.md files and optional companion shot_manifest.json files.

Uses only the Python standard library (no PyYAML required).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REQUIRED_FRONTMATTER_KEYS = (
    "id",
    "title",
    "target_age",
    "duration_sec",
    "aspect_ratio",
    "style_preset",
    "status",
)
VALID_STATUSES = {"draft", "in_review", "approved"}
REQUIRED_SHOT_TAGS = ("視覺", "提示詞", "配音", "音效")
FORBIDDEN_PROMPT_PATTERNS = (
    re.compile(r"\brun(?:ning)?\s+(?:the\s+)?red\s+light\b", re.IGNORECASE),
    re.compile(r"\bcar\s+crash\b", re.IGNORECASE),
    re.compile(r"\bhit\s+by\s+a?\s*car\b", re.IGNORECASE),
    re.compile(r"\bcollision\b", re.IGNORECASE),
    re.compile(r"\bbleeding\b", re.IGNORECASE),
    re.compile(r"\binjur(?:y|ed)\b", re.IGNORECASE),
    re.compile(r"\bnear[- ]miss\b", re.IGNORECASE),
    re.compile(r"\bjaywalk(?:ing)?\b", re.IGNORECASE),
)

SHOT_HEADER_RE = re.compile(
    r"^###\s+(SC\d+-SH\d+)\s+\((\d{2}):(\d{2})\s*-\s*(\d{2}):(\d{2})\)\s*$"
)
TAG_LINE_RE = re.compile(r"^\s*-\s*\*\*\[([^\]]+)\]\*\*[：:]\s*(.+?)\s*$")
VOICEOVER_RE = re.compile(r"^([^（(：:]+)(?:[（(]([^）)]+)[）)])?[：:]\s*[「\"“]?(.*?)[」\"”]?$")


def mmss_to_sec(minutes: str, seconds: str) -> int:
    return int(minutes) * 60 + int(seconds)


def parse_frontmatter(text: str) -> tuple[dict[str, str] | None, str, list[str]]:
    errors: list[str] = []
    if not text.startswith("---\n"):
        return None, text, ["缺少開頭 YAML frontmatter 分隔線 `---`"]
    end_idx = text.find("\n---", 4)
    if end_idx == -1:
        return None, text, ["缺少結尾 YAML frontmatter 分隔線 `---`"]

    raw_fm = text[4:end_idx]
    body = text[end_idx + 4 :]
    data: dict[str, str] = {}
    for line_no, raw_line in enumerate(raw_fm.splitlines(), start=2):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            errors.append(f"Frontmatter 第 {line_no} 行格式無效：{raw_line!r}")
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        data[key] = value
    return data, body, errors


def parse_shots(body: str) -> tuple[list[dict], list[str]]:
    errors: list[str] = []
    shots: list[dict] = []
    current: dict | None = None

    for line in body.splitlines():
        if line.startswith("### "):
            m = SHOT_HEADER_RE.match(line.strip())
            if not m:
                errors.append(f"鏡頭標題格式錯誤：{line.strip()!r}（應為 `### SCxx-SHxx (MM:SS - MM:SS)`）")
                current = None
                continue
            shot_id, m1, s1, m2, s2 = m.groups()
            start_sec = mmss_to_sec(m1, s1)
            end_sec = mmss_to_sec(m2, s2)
            current = {
                "shot_id": shot_id,
                "start_sec": start_sec,
                "end_sec": end_sec,
                "duration_sec": end_sec - start_sec,
                "tags": {},
            }
            shots.append(current)
            continue

        if current is not None:
            tm = TAG_LINE_RE.match(line)
            if tm:
                tag_name, tag_value = tm.groups()
                current["tags"][tag_name.strip()] = tag_value.strip()

    return shots, errors


def validate_manifest(
    script_path: Path,
    manifest_path: Path,
    frontmatter: dict[str, str],
    shots: list[dict],
) -> list[str]:
    errors: list[str] = []
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"{manifest_path.name} JSON 解析失敗：{exc}"]

    meta = manifest.get("project_meta")
    scenes = manifest.get("scenes")
    if not isinstance(meta, dict):
        errors.append(f"{manifest_path.name} 缺少 `project_meta` 物件")
        return errors
    if not isinstance(scenes, list) or not scenes:
        errors.append(f"{manifest_path.name} 缺少非空的 `scenes` 陣列")
        return errors

    expected_duration = int(frontmatter["duration_sec"]) if frontmatter.get("duration_sec", "").isdigit() else None
    meta_duration = meta.get("total_duration_sec")
    scene_duration_sum = sum(
        s.get("duration_sec", 0) for s in scenes if isinstance(s, dict) and isinstance(s.get("duration_sec"), int)
    )

    if meta_duration != scene_duration_sum:
        errors.append(
            f"{manifest_path.name}: total_duration_sec ({meta_duration}) 與鏡頭秒數總和 ({scene_duration_sum}) 不符"
        )
    if expected_duration is not None and meta_duration != expected_duration:
        errors.append(
            f"{manifest_path.name}: total_duration_sec ({meta_duration}) 與 {script_path.name} duration_sec ({expected_duration}) 不符"
        )
    if meta.get("id") != frontmatter.get("id"):
        errors.append(
            f"{manifest_path.name}: project_meta.id ({meta.get('id')!r}) 與 frontmatter id ({frontmatter.get('id')!r}) 不符"
        )
    if meta.get("aspect_ratio") != frontmatter.get("aspect_ratio"):
        errors.append(
            f"{manifest_path.name}: aspect_ratio ({meta.get('aspect_ratio')!r}) 與 frontmatter ({frontmatter.get('aspect_ratio')!r}) 不符"
        )

    md_shot_ids = [s["shot_id"] for s in shots]
    json_shot_ids = [s.get("shot_id") for s in scenes if isinstance(s, dict)]
    if md_shot_ids != json_shot_ids:
        errors.append(
            f"{manifest_path.name}: 鏡頭順序或 ID 與 script.md 不一致\n"
            f"  script.md: {md_shot_ids}\n"
            f"  manifest : {json_shot_ids}"
        )
        return errors

    for md_shot, js_shot in zip(shots, scenes):
        sid = md_shot["shot_id"]
        if js_shot.get("duration_sec") != md_shot["duration_sec"]:
            errors.append(
                f"{manifest_path.name} [{sid}]: duration_sec ({js_shot.get('duration_sec')}) != script.md ({md_shot['duration_sec']})"
            )
        if js_shot.get("start_sec") != md_shot["start_sec"] or js_shot.get("end_sec") != md_shot["end_sec"]:
            errors.append(
                f"{manifest_path.name} [{sid}]: start/end_sec ({js_shot.get('start_sec')}-{js_shot.get('end_sec')}) "
                f"!= script.md ({md_shot['start_sec']}-{md_shot['end_sec']})"
            )

        visual = js_shot.get("visual")
        audio = js_shot.get("audio")
        if not isinstance(visual, dict):
            errors.append(f"{manifest_path.name} [{sid}]: 缺少 `visual` 物件")
        else:
            for key in ("shot_type", "description", "video_prompt", "reference_assets"):
                if key not in visual:
                    errors.append(f"{manifest_path.name} [{sid}]: visual 缺少 `{key}`")
            if visual.get("video_prompt") != md_shot["tags"].get("提示詞"):
                errors.append(f"{manifest_path.name} [{sid}]: visual.video_prompt 與 script.md [提示詞] 不完全一致")
            if not isinstance(visual.get("reference_assets"), list):
                errors.append(f"{manifest_path.name} [{sid}]: visual.reference_assets 必須為陣列")

        if not isinstance(audio, dict):
            errors.append(f"{manifest_path.name} [{sid}]: 缺少 `audio` 物件")
        else:
            vo = audio.get("voiceover")
            if not isinstance(vo, dict):
                errors.append(f"{manifest_path.name} [{sid}]: audio 缺少 `voiceover` 物件")
            else:
                for key in ("speaker", "tone", "text"):
                    if not vo.get(key):
                        errors.append(f"{manifest_path.name} [{sid}]: voiceover 缺少 `{key}`")
                md_vo = md_shot["tags"].get("配音", "")
                vm = VOICEOVER_RE.match(md_vo)
                if vm and vo.get("text") != vm.group(3):
                    errors.append(
                        f"{manifest_path.name} [{sid}]: voiceover.text 與 script.md [配音] 台詞不一致"
                    )
            for key in ("sfx", "bgm"):
                if not audio.get(key):
                    errors.append(f"{manifest_path.name} [{sid}]: audio 缺少 `{key}`")

    return errors


def validate_script_file(script_path: Path) -> list[str]:
    errors: list[str] = []
    if not script_path.exists():
        return [f"找不到檔案：{script_path}"]

    text = script_path.read_text(encoding="utf-8")
    frontmatter, body, fm_errors = parse_frontmatter(text)
    errors.extend(fm_errors)
    if frontmatter is None:
        return errors

    for key in REQUIRED_FRONTMATTER_KEYS:
        if not frontmatter.get(key):
            errors.append(f"Frontmatter 缺少必填欄位：`{key}`")

    duration_raw = frontmatter.get("duration_sec", "")
    expected_duration: int | None = None
    if duration_raw:
        if not duration_raw.isdigit() or int(duration_raw) <= 0:
            errors.append(f"Frontmatter `duration_sec` 必須為正整數：{duration_raw!r}")
        else:
            expected_duration = int(duration_raw)

    status = frontmatter.get("status", "")
    if status and status not in VALID_STATUSES:
        errors.append(f"Frontmatter `status` 值無效：{status!r}（允許：{sorted(VALID_STATUSES)}）")

    shots, shot_errors = parse_shots(body)
    errors.extend(shot_errors)
    if not shots:
        errors.append("未找到任何合法鏡頭（`### SCxx-SHxx (MM:SS - MM:SS)`）")
        return errors

    seen_ids: set[str] = set()
    prev_end = 0
    for idx, shot in enumerate(shots):
        sid = shot["shot_id"]
        if sid in seen_ids:
            errors.append(f"[{sid}] 鏡頭 ID 重複")
        seen_ids.add(sid)

        if shot["duration_sec"] <= 0:
            errors.append(f"[{sid}] 結束時間必須大於開始時間（{shot['start_sec']} -> {shot['end_sec']}）")
        if idx == 0 and shot["start_sec"] != 0:
            errors.append(f"[{sid}] 第一個鏡頭必須從 00:00 開始，目前為 {shot['start_sec']}s")
        elif idx > 0 and shot["start_sec"] != prev_end:
            errors.append(
                f"[{sid}] 時間軸不連續：前一鏡結束於 {prev_end}s，此鏡開始於 {shot['start_sec']}s"
            )
        prev_end = shot["end_sec"]

        for tag in REQUIRED_SHOT_TAGS:
            if not shot["tags"].get(tag):
                errors.append(f"[{sid}] 缺少必填標籤 `- **[{tag}]**：`")

        prompt = shot["tags"].get("提示詞", "")
        if prompt:
            if not ("3D" in prompt and "Pixar" in prompt):
                errors.append(f"[{sid}] `[提示詞]` 缺少 `3D Pixar` 風格鎖定關鍵字")
            if "24fps" not in prompt:
                errors.append(f"[{sid}] `[提示詞]` 缺少 `24fps` 規格標註")
            for pattern in FORBIDDEN_PROMPT_PATTERNS:
                if pattern.search(prompt):
                    errors.append(f"[{sid}] `[提示詞]` 偵測到禁用危險關鍵字：{pattern.pattern}")

    if expected_duration is not None and prev_end != expected_duration:
        errors.append(
            f"時間軸總長度 ({prev_end}s) 與 frontmatter duration_sec ({expected_duration}s) 不符"
        )

    manifest_path = script_path.with_name("shot_manifest.json")
    if manifest_path.exists():
        errors.extend(validate_manifest(script_path, manifest_path, frontmatter, shots))

    return errors


def collect_targets(args: list[str]) -> list[Path]:
    if not args:
        return sorted(Path("02_scripts").glob("*/script.md"))
    targets: list[Path] = []
    for raw in args:
        p = Path(raw)
        if p.is_dir():
            targets.extend(sorted(p.rglob("script.md")))
        else:
            targets.append(p)
    return targets


def main(argv: list[str]) -> int:
    targets = collect_targets(argv[1:])
    if not targets:
        print("找不到任何 script.md 可驗證。", file=sys.stderr)
        return 1

    has_error = False
    for script_path in targets:
        errors = validate_script_file(script_path)
        if errors:
            has_error = True
            print(f"[FAIL] {script_path}")
            for err in errors:
                print(f"  - {err}")
        else:
            manifest_note = (
                " + shot_manifest.json"
                if script_path.with_name("shot_manifest.json").exists()
                else ""
            )
            print(f"[PASS] {script_path}{manifest_note}")

    return 1 if has_error else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
