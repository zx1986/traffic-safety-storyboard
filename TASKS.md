# 兒童交通安全短片專案任務與規格總覽 (traffic-safety-storyboard)

本文件追蹤 `traffic-safety-storyboard` 的開發里程碑、待辦任務與現行三層指令碼格式規範。日常開發與 AI Agent 執行規則請以 [AGENTS.md](AGENTS.md) 為準。

---

## 1. 專案里程碑與任務清單

### Phase 1：專案初始化與 EP01 範例腳本（已完成）
- [x] 建立標準目錄結構與 `.gitkeep` 佔位檔（`01_planning/`、`02_scripts/`、`03_assets/`、`04_output/`、`prompts/`、`scripts/`）
- [x] 建立基礎設定檔：[.gitignore](.gitignore)、[README.md](README.md)、[AGENTS.md](AGENTS.md)
- [x] 建立企劃與視覺聖經：
  - [01_planning/style_guide.md](01_planning/style_guide.md)
  - [01_planning/character_bible.md](01_planning/character_bible.md)
  - [01_planning/safety_rules_checklist.md](01_planning/safety_rules_checklist.md)
- [x] 完成 EP01《小小安全偵探：過馬路停看聽》（5 幕、12 鏡、總長 80 秒）：
  - [02_scripts/01_crosswalk_stop_look_listen/script.md](02_scripts/01_crosswalk_stop_look_listen/script.md)
  - [02_scripts/01_crosswalk_stop_look_listen/shot_manifest.json](02_scripts/01_crosswalk_stop_look_listen/shot_manifest.json)
- [x] 建立模組化 Prompt 範本：
  - [prompts/md_to_json_converter.md](prompts/md_to_json_converter.md)
  - [prompts/safety_qa_reviewer.md](prompts/safety_qa_reviewer.md)
- [x] 建立無外部相依驗證腳本 [scripts/validate_scripts.py](scripts/validate_scripts.py)，並通過 EP01 驗證

### Phase 2：劇本審查與後續劇集擴充
- [x] 依 [prompts/safety_qa_reviewer.md](prompts/safety_qa_reviewer.md) 完成 EP01 交通安全與適齡審查，確認 `PASS` 後將 `status` 由 `draft` 更新為 `approved`
- [ ] 撰寫 EP02（`02_scripts/02_large_vehicle_blind_spots/`）：遠離大車死角與內輪差，同步產出 `script.md`、`shot_manifest.json` 並通過驗證
- [ ] 撰寫 EP03（`02_scripts/03_parking_lot_safety/`）：停車場防禦性行走，同步產出 `script.md`、`shot_manifest.json` 並通過驗證

### Phase 3：共用參考資產建置（`03_assets/`）
- [ ] 準備主角多視角基準圖：
  - `03_assets/characters/brother_v1.png`（哥哥「小宇」）
  - `03_assets/characters/sister_v1.png`（妹妹「小晴」）
- [ ] 準備台灣街景參考圖：
  - `03_assets/environments/taiwan_arcade_sidewalk_v1.png`
  - `03_assets/environments/taiwan_crosswalk_v1.png`
  - `03_assets/environments/taiwan_pedestrian_signal_v1.png`
  - `03_assets/environments/taiwan_park_sidewalk_v1.png`
- [ ] 準備共用音訊資產（`03_assets/audio/`）：片頭片尾音效、輕快木琴配樂循環檔

### Phase 4：AI 自動化產製管線（[scripts/build_video_pipeline.py](scripts/build_video_pipeline.py)）
- [x] 建立 `scripts/build_video_pipeline.py`、[requirements.txt](requirements.txt) 與 [.env.example](.env.example)，支援 `--stage export-flow|subtitles|tts|video|assemble|all`、`--shots`、`--dry-run` 與安全續跑
- [ ] 安裝本機相依（`brew install ffmpeg`、`pip3 install -r requirements.txt`）並於 `.env` 設定 Google AI Studio `GEMINI_API_KEY`（建議於後台設定 Spend Cap）
- [ ] 以 Google Flow（消耗 Pro 每月 1,000 點）或 Veo API 產出 EP01 12 鏡影片至 `04_output/video_clips/`
- [ ] 透過 `--stage tts` 產出 EP01 配音至 `04_output/tts/`，並完成 `--stage assemble` 輸出最終成片至 `04_output/final/EP01-crosswalk.mp4`

---

## 2. 專案規格與目錄結構

* **目標受眾**：台灣兒童（5–9 歲），主角為 8 歲哥哥「小宇」與 6 歲妹妹「小晴」
* **視覺與技術規格**：`16:9` 寬螢幕、`24fps`、溫暖明亮的 3D Pixar / 繪本風（`style_preset: "3d-pixar-taiwan-street"`），單鏡頭建議 5–8 秒
* **核心原則**：嚴格遵守台灣交通法規（靠右行駛、左駕、小綠人倒數號誌、白色斑馬線、騎樓），**絕對禁止危險示範畫面**

```text
traffic-safety-storyboard/
├── README.md
├── TASKS.md
├── AGENTS.md
├── .gitignore
├── .env.example
├── requirements.txt
├── 01_planning/
│   ├── style_guide.md
│   ├── character_bible.md
│   └── safety_rules_checklist.md
├── 02_scripts/
│   ├── 01_crosswalk_stop_look_listen/
│   │   ├── script.md
│   │   └── shot_manifest.json
│   ├── 02_large_vehicle_blind_spots/
│   └── 03_parking_lot_safety/
├── 03_assets/
│   ├── characters/
│   ├── environments/
│   └── audio/
├── 04_output/                         # 已加入 .gitignore
│   ├── tts/
│   ├── video_clips/
│   ├── subtitles/
│   └── final/
├── prompts/
│   ├── md_to_json_converter.md
│   └── safety_qa_reviewer.md
└── scripts/
    ├── validate_scripts.py
    └── build_video_pipeline.py
```

---

## 3. 三層指令碼格式規範（對齊現行 Schema）

以下範例與 [EP01 腳本](02_scripts/01_crosswalk_stop_look_listen/script.md)、[EP01 shot_manifest.json](02_scripts/01_crosswalk_stop_look_listen/shot_manifest.json)、[md_to_json_converter.md](prompts/md_to_json_converter.md) 及 [validate_scripts.py](scripts/validate_scripts.py) 完全同步。

### 第一層：AV 雙欄腳本總表（置於 `script.md` 前段）

| 鏡頭編號 | 秒數 | 畫面描述（景別 / 動作 / 關鍵元素） | 配音 / 台詞 | 音效 / BGM |
| :--- | :---: | :--- | :--- | :--- |
| `SC01-SH01` | 7s | 中景跟拍。台灣晴朗早晨，兄妹背著有螢光黃綠反光條的書包走在騎樓旁人行道內側，遠離車道。 | 哥哥（開朗）：「今天是小小安全偵探任務！我們要去公園，先檢查第一關是什麼？」 | 輕快木琴配樂、輕微腳步聲 |

### 第二層：結構化 Markdown 腳本（`02_scripts/<情境>/script.md`）

```markdown
---
id: "EP01-crosswalk"
title: "小小安全偵探：過馬路停看聽"
target_age: "5-9"
duration_sec: 80
aspect_ratio: "16:9"
style_preset: "3d-pixar-taiwan-street"
status: "draft"
---

## SC01 開場：小小安全偵探出發

### SC01-SH01 (00:00 - 00:07)
- **[視覺]**：中景跟拍。晴朗台灣早晨，8 歲哥哥「小宇」與 6 歲妹妹「小晴」背著有明顯螢光黃綠反光條的書包，開心走在騎樓旁的實體地磚人行道內側，遠離車道。
- **[提示詞]**：Warm bright 3D Pixar-style animation, sunny morning on a raised Taiwanese brick-tile sidewalk beside a covered arcade (qilou) with tiled pillars and lush street trees, an 8-year-old Taiwanese boy with neat short black hair, sky-blue polo shirt, navy shorts, blue-and-white sneakers, wearing a navy-and-yellow school backpack with bright neon yellow-green reflective strips walking happily alongside a 6-year-old Taiwanese girl with shoulder-length black hair in two small low pigtails with yellow hair clips, coral-orange t-shirt, light denim overall shorts, coral-and-white sneakers, wearing a mint-green school backpack with bright neon yellow-green reflective strips, staying safely on the inner side of the sidewalk far from the road, medium tracking shot, 24fps.
- **[配音]**：哥哥（開朗）：「今天是小小安全偵探任務！我們要去公園，先檢查第一關是什麼？」
- **[音效]**：輕快木琴配樂、輕微腳步聲。
```

### 第三層：JSON 分鏡檔（`02_scripts/<情境>/shot_manifest.json`）

```json
{
  "project_meta": {
    "id": "EP01-crosswalk",
    "title": "小小安全偵探：過馬路停看聽",
    "target_age": "5-9",
    "aspect_ratio": "16:9",
    "fps": 24,
    "style_preset": "3d-pixar-taiwan-street",
    "total_duration_sec": 80
  },
  "scenes": [
    {
      "shot_id": "SC01-SH01",
      "scene_id": "SC01",
      "start_sec": 0,
      "end_sec": 7,
      "duration_sec": 7,
      "visual": {
        "shot_type": "medium_tracking",
        "description": "中景跟拍。晴朗台灣早晨，8 歲哥哥「小宇」與 6 歲妹妹「小晴」背著有明顯螢光黃綠反光條的書包，開心走在騎樓旁的實體地磚人行道內側，遠離車道。",
        "video_prompt": "Warm bright 3D Pixar-style animation, sunny morning on a raised Taiwanese brick-tile sidewalk beside a covered arcade (qilou) with tiled pillars and lush street trees, an 8-year-old Taiwanese boy with neat short black hair, sky-blue polo shirt, navy shorts, blue-and-white sneakers, wearing a navy-and-yellow school backpack with bright neon yellow-green reflective strips walking happily alongside a 6-year-old Taiwanese girl with shoulder-length black hair in two small low pigtails with yellow hair clips, coral-orange t-shirt, light denim overall shorts, coral-and-white sneakers, wearing a mint-green school backpack with bright neon yellow-green reflective strips, staying safely on the inner side of the sidewalk far from the road, medium tracking shot, 24fps.",
        "reference_assets": [
          "03_assets/characters/brother_v1.png",
          "03_assets/characters/sister_v1.png",
          "03_assets/environments/taiwan_arcade_sidewalk_v1.png"
        ]
      },
      "audio": {
        "voiceover": {
          "speaker": "brother",
          "tone": "cheerful",
          "text": "今天是小小安全偵探任務！我們要去公園，先檢查第一關是什麼？"
        },
        "sfx": "soft_footsteps",
        "bgm": "upbeat_xylophone_loop"
      }
    }
  ]
}
```

---

## 4. Antigravity CLI 常用工作流指令範本

### A. EP01 安全審查與核准

```text
請先閱讀 AGENTS.md、01_planning/safety_rules_checklist.md、01_planning/character_bible.md 與 01_planning/style_guide.md，
再依照 prompts/safety_qa_reviewer.md 的報告格式審查：
- 02_scripts/01_crosswalk_stop_look_listen/script.md
- 02_scripts/01_crosswalk_stop_look_listen/shot_manifest.json

請同時執行 `python3 scripts/validate_scripts.py 02_scripts/01_crosswalk_stop_look_listen/script.md`。
若所有檢查皆為 PASS，請協助將 script.md 的 status 由 "draft" 更新為 "approved"；若有問題，請先列出具體修正建議，不要直接跳過審查。
```

### B. 新增 EP02 / EP03 腳本並同步產出 JSON

```text
請先閱讀 AGENTS.md 與 01_planning/ 下的三份規範文件（style_guide.md、character_bible.md、safety_rules_checklist.md）。
請在 `02_scripts/02_large_vehicle_blind_spots/`（或 `02_scripts/03_parking_lot_safety/`）撰寫新一集約 60–90 秒的三層腳本：
1. 建立 `script.md`（包含標準 YAML frontmatter、第一層 AV 雙欄總表、第二層連續時間軸分鏡與四項標籤；單鏡頭 5–8 秒、英文 prompt 必須以 `Warm bright 3D Pixar-style animation` 開頭並以 `24fps` 結尾，零危險示範）。
2. 依 `prompts/md_to_json_converter.md` 同步建立 `shot_manifest.json`。
3. 執行 `python3 scripts/validate_scripts.py` 確認所有腳本通過驗證，並依 `prompts/safety_qa_reviewer.md` 附上安全審查摘要。
```
