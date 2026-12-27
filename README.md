# 兒童交通安全短片腳本專案 (traffic-safety-storyboard)

本專案致力於編寫給台灣兒童（約 5–9 歲）觀看的交通安全教育短片腳本，透過溫暖明亮的 3D 卡通動畫情境與「小小安全偵探」敘事口吻，教導小朋友**道路安全行進**、**防禦性行走**與**防禦性駕駛**觀念。

專案採用 **Markdown 腳本 + 結構化 JSON 分鏡（Single Source of Truth）** 雙軌架構，搭配 AI Agent（Antigravity CLI）與自動化驗證工具，並預留串接 Google Video AI（如 Veo）、語音合成與 FFmpeg 的自動化產製管線。

---

## 🎯 專案規格

* **目標受眾與主角**：台灣學齡前至國小低中年級兒童（5–9 歲）；固定主角為 8 歲哥哥「小宇」與 6 歲妹妹「小晴」
* **視覺風格**：溫暖明亮的 3D 卡通動畫（Pixar / 繪本風），場景以台灣常見街道、騎樓、實體／標線型人行道、白色斑馬線與小綠人倒數號誌為主
* **技術規格**：`16:9` 寬螢幕、`24fps`、`style_preset: "3d-pixar-taiwan-street"`，單鏡頭建議 **5–8 秒**以配合 Google Video AI（Veo）穩定生成
* **合規紅線**：所有腳本均需通過 [safety_rules_checklist.md](01_planning/safety_rules_checklist.md) 審查，嚴格遵守台灣交通法規（靠右行駛、左駕），並堅持**零危險示範**原則

---

## 📊 劇集進度總覽

| 編號 | 主題資料夾 | 片名 / 教學重點 | 時長 / 鏡頭 | 狀態 | 檔案 |
| :--- | :--- | :--- | :---: | :---: | :--- |
| EP01 | `02_scripts/01_crosswalk_stop_look_listen/` | 《小小安全偵探：過馬路停看聽》 | 80s / 12 鏡 | `approved`（格式與安全審查皆通過） | [script.md](02_scripts/01_crosswalk_stop_look_listen/script.md) · [shot_manifest.json](02_scripts/01_crosswalk_stop_look_listen/shot_manifest.json) |
| EP02 | `02_scripts/02_large_vehicle_blind_spots/` | 遠離大車死角與內輪差 | — | 規劃中 | 待撰寫 |
| EP03 | `02_scripts/03_parking_lot_safety/` | 停車場防禦性行走 | — | 規劃中 | 待撰寫 |

---

## 📁 目錄結構

```text
traffic-safety-storyboard/
├── README.md                          # 專案說明與快速開始指南
├── TASKS.md                           # 專案里程碑、任務清單與三層格式規格
├── AGENTS.md                          # Antigravity CLI 核心系統提示詞與工作流規範
├── .gitignore                         # 忽略 04_output/ 產製輸出與暫存檔
├── .env.example                       # Google AI Studio API Key 與模型設定範本
├── requirements.txt                   # API 階段選用依賴（google-genai）
├── 01_planning/                       # 【企劃與視覺聖經】
│   ├── style_guide.md                 # 統一美術風格、光影、台灣街景元素規範
│   ├── character_bible.md             # 角色設定（兄妹外型、服裝、書包反光條等）
│   └── safety_rules_checklist.md      # 交通法規與兒童防禦性行走合規檢查表
├── 02_scripts/                        # 【核心指令碼目錄】依情境分類
│   ├── 01_crosswalk_stop_look_listen/ # EP01：過馬路停看聽與舉手確認
│   │   ├── script.md                  # 人類與 LLM 共讀的 Markdown 腳本
│   │   └── shot_manifest.json         # 同步轉換後的結構化分鏡檔 (Single Source of Truth)
│   ├── 02_large_vehicle_blind_spots/  # EP02：遠離大車死角與內輪差（待撰寫）
│   └── 03_parking_lot_safety/         # EP03：停車場防禦性行走（待撰寫）
├── 03_assets/                         # 【共用參考資產】建議搭配 Git LFS
│   ├── characters/                    # 角色多視角基準圖（防止 AI 畫面漂移）
│   ├── environments/                  # 台灣街景、斑馬線、小綠人參考圖
│   └── audio/                         # 固定片頭片尾音效、口訣配樂
├── 04_output/                         # 【AI 產製輸出】（已加入 .gitignore）
│   ├── tts/                           # 生成的配音檔
│   ├── video_clips/                   # Google Video AI 生成的單一鏡頭片段
│   ├── subtitles/                     # 自動產出的 SRT 字幕檔
│   └── final/                         # FFmpeg 合成後的最終成片
├── prompts/                           # 【模組化 Prompt 範本】
│   ├── md_to_json_converter.md        # 將 script.md 轉為 shot_manifest.json 的規則
│   └── safety_qa_reviewer.md          # AI 交通安全與適齡審查提示詞
└── scripts/                           # 【自動化工具腳本】
    ├── validate_scripts.py            # 檢查 YAML frontmatter、時間軸與 JSON 一致性
    └── build_video_pipeline.py        # 混合產製管線（Google Flow 匯出 / AI Studio API / FFmpeg）
```

---

## 🚀 快速開始

### 1. 複製專案與環境設定

```bash
git clone https://github.com/zx1986/traffic-safety-storyboard.git
cd traffic-safety-storyboard
```

目前驗證腳本僅使用 Python 3 標準函式庫，無需額外安裝套件。若後續加入大型參考圖片或音訊資產，建議啟用 Git LFS：

```bash
git lfs install
git lfs track "03_assets/**/*.png" "03_assets/**/*.wav"
```

### 2. 撰寫或修改單集腳本

1. 開始前先依序閱讀 [AGENTS.md](AGENTS.md)、[style_guide.md](01_planning/style_guide.md)、[character_bible.md](01_planning/character_bible.md) 與 [safety_rules_checklist.md](01_planning/safety_rules_checklist.md)。
2. 在 `02_scripts/` 下使用 `編號_英文主題` 建立資料夾（例如 `04_rainy_day_visibility/`），並撰寫符合三層格式的 `script.md`。
3. 執行驗證腳本（僅檢查單集或全部劇集）：

   ```bash
   # 驗證單集腳本（會自動同步檢查同目錄的 shot_manifest.json）
   python3 scripts/validate_scripts.py 02_scripts/01_crosswalk_stop_look_listen/script.md

   # 驗證 02_scripts/ 底下所有 script.md
   python3 scripts/validate_scripts.py
   ```

### 3. 轉換 JSON、安全審查與產製影片

1. 依照 [md_to_json_converter.md](prompts/md_to_json_converter.md)，由 AI Agent 將 `script.md` 同步轉換為 `shot_manifest.json`，再執行 `python3 scripts/validate_scripts.py` 確認零錯誤。
2. 依照 [safety_qa_reviewer.md](prompts/safety_qa_reviewer.md) 執行交通安全與適齡審查；確認判定為 `PASS` 後，方可將 `script.md` 的 `status` 更新為 `approved`。
3. 透過 [build_video_pipeline.py](scripts/build_video_pipeline.py) 執行混合產製管線，輸出至 `04_output/`：

   ```bash
   # 1) 免費匯出 Google Flow 逐鏡貼上清單（善用 Google AI Pro 每月 1,000 點）
   python3 scripts/build_video_pipeline.py --manifest 02_scripts/01_crosswalk_stop_look_listen/shot_manifest.json --stage export-flow

   # 2) 產出 SRT 字幕檔
   python3 scripts/build_video_pipeline.py --manifest 02_scripts/01_crosswalk_stop_look_listen/shot_manifest.json --stage subtitles

   # 3) 呼叫 AI Studio Gemini TTS 批次生成台灣中文配音（先加 --dry-run 預覽）
   pip3 install -r requirements.txt
   cp .env.example .env   # 填入 GEMINI_API_KEY
   python3 scripts/build_video_pipeline.py --manifest 02_scripts/01_crosswalk_stop_look_listen/shot_manifest.json --stage tts --dry-run

   # 4) 選用：Veo API 成本試算（預設不自動扣費）
   python3 scripts/build_video_pipeline.py --manifest 02_scripts/01_crosswalk_stop_look_listen/shot_manifest.json --stage video --dry-run

   # 5) 本機 FFmpeg 合成最終成片（需先安裝 ffmpeg，如 `brew install ffmpeg`）
   python3 scripts/build_video_pipeline.py --manifest 02_scripts/01_crosswalk_stop_look_listen/shot_manifest.json --stage assemble --dry-run
   ```

---

## 📝 分支與版本控管規範

* `main`：已通過格式驗證與交通安全審查、可用於產製影片的穩定版本。
* `feat/script-<主題>`：新增或修改單集腳本。
* `refactor/prompt-<模組>`：調整共用提示詞或視覺風格設定。
* **PR 審查清單**：合併前請確認符合以下項目：
  - [ ] YAML frontmatter 必填欄位完整，且時間軸從 `00:00` 連續無缺漏
  - [ ] `python3 scripts/validate_scripts.py` 驗證通過（`[PASS]`）
  - [ ] 英文 `video_prompt` 符合角色聖經與台灣街景風格（`Warm bright 3D Pixar-style animation`、`24fps`）
  - [ ] 通過 [safety_qa_reviewer.md](prompts/safety_qa_reviewer.md) 兒童防禦性行走合規檢查（零危險示範）

---

## 📄 授權條款

本專案預設為個人家庭教育與非商業用途使用，如需公開分享或調整授權，請自行更新 `LICENSE` 檔案。
