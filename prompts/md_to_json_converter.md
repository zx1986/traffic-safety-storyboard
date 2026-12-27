# Markdown 轉 JSON 分鏡檔轉換提示詞（md_to_json_converter）

你是一位精準的 AI 影音自動化管線資料轉換師。請將輸入的 `02_scripts/<情境>/script.md` 嚴格解析為結構化 JSON 檔案 `shot_manifest.json`（作為後續 Google Video AI、TTS 與 FFmpeg 管線的 Single Source of Truth）。

---

## 1. 輸入檔案

- 必讀來源：`02_scripts/<情境>/script.md`
- 輔助對齊：`01_planning/character_bible.md`、`01_planning/style_guide.md`

---

## 2. 解析規則

### 2.1 `project_meta`（來自 YAML Frontmatter）
| JSON 欄位 | 來源與型別 |
| :--- | :--- |
| `id` | frontmatter `id`（string） |
| `title` | frontmatter `title`（string） |
| `target_age` | frontmatter `target_age`（string，預設 `"5-9"`） |
| `aspect_ratio` | frontmatter `aspect_ratio`（string，固定 `"16:9"`） |
| `fps` | 固定整數 `24`（或自 `video_prompt` 核對為 `24fps`） |
| `style_preset` | frontmatter `style_preset`（string） |
| `total_duration_sec` | frontmatter `duration_sec`（integer，必須等於所有鏡頭 `duration_sec` 總和） |

### 2.2 `scenes`（每個 `### SCxx-SHxx (MM:SS - MM:SS)` 轉為一筆物件）
- `shot_id`：取標題中的 `SCxx-SHxx`。
- `scene_id`：取 `shot_id` 的前半段 `SCxx`。
- `start_sec` / `end_sec`：將 `MM:SS` 換算為整數秒（例如 `01:04` → `64`）。
- `duration_sec`：`end_sec - start_sec`（整數秒，建議介於 `5`–`8`）。
- `visual.shot_type`：依 `[視覺]` 或 `[提示詞]` 對應 `01_planning/style_guide.md` 的標準英文景別標籤（如 `medium_tracking`、`medium_two_shot`、`wide_to_medium`、`close_up`、`child_eye_level`、`shot_reverse_shot`、`celebratory_medium_wide`）。
- `visual.description`：完整保留 `[視覺]` 內容。
- `visual.video_prompt`：**逐字保留 `[提示詞]` 英文內容**，不得擅自刪改或翻譯。
- `visual.reference_assets`：依畫面出現的角色與代表場景對齊 `03_assets/` 路徑：
  - 出現哥哥「小宇」→ `"03_assets/characters/brother_v1.png"`
  - 出現妹妹「小晴」→ `"03_assets/characters/sister_v1.png"`
  - 常見場景參考 → `"03_assets/environments/taiwan_arcade_sidewalk_v1.png"`、`"03_assets/environments/taiwan_crosswalk_v1.png"`、`"03_assets/environments/taiwan_pedestrian_signal_v1.png"`、`"03_assets/environments/taiwan_park_sidewalk_v1.png"`

### 2.3 說話者 (`speaker`) 與語氣 (`tone`) 對照表

從 `- **[配音]**：角色（語氣）：「台詞」` 解析出 `speaker`、`tone` 與不含外層書名號／引號的純文字 `text`：

| 中文角色 | `speaker` |
| :--- | :--- |
| 哥哥 / 小宇 | `brother` |
| 妹妹 / 小晴 | `sister` |
| 旁白 / 安全博士 | `narrator` |
| 駕駛 / 友善駕駛 | `driver` |

| 中文語氣 | `tone` |
| :--- | :--- |
| 開朗 / 開心 / 有精神 | `cheerful` |
| 好奇 | `curious` |
| 穩定 / 冷靜 | `calm` |
| 溫暖 | `warm` |
| 清晰 | `clear` |
| 鼓勵 | `encouraging` |
| 興奮 | `excited` |

### 2.4 音效與配樂
- 由 `[音效]` 拆分為簡潔的英文 snake_case 識別鍵：
  - `audio.sfx`（例如 `soft_footsteps`、`taiwan_pedestrian_signal_beep`）
  - `audio.bgm`（例如 `upbeat_xylophone_loop`、`soft_xylophone_loop`、`upbeat_xylophone_outro`）

---

## 3. 驗證條件（輸出前自檢）

1. 必須是合法 UTF-8 JSON（無註解、無結尾逗號）。
2. 第一個鏡頭 `start_sec == 0`，且每一鏡 `start_sec` 等於前一鏡 `end_sec`。
3. `sum(scene.duration_sec) == project_meta.total_duration_sec`。
4. 所有 `video_prompt` 皆包含 `3D Pixar` 與 `24fps`。
5. 轉換完成後，執行 `python3 scripts/validate_scripts.py <script.md>` 確認零錯誤。

---

## 4. 標準輸出 Schema 範例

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
        "description": "中景跟拍。晴朗台灣早晨，兄妹走在騎樓旁人行道內側。",
        "video_prompt": "Warm bright 3D Pixar-style animation, ..., 24fps.",
        "reference_assets": [
          "03_assets/characters/brother_v1.png",
          "03_assets/characters/sister_v1.png"
        ]
      },
      "audio": {
        "voiceover": {
          "speaker": "brother",
          "tone": "cheerful",
          "text": "今天是小小安全偵探任務！"
        },
        "sfx": "soft_footsteps",
        "bgm": "upbeat_xylophone_loop"
      }
    }
  ]
}
```

僅輸出合法 JSON 物件，不要包裹多餘說明文字。
