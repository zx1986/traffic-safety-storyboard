# AGENTS.md — AI Agent 核心運作規範

本文件定義 AI Agent（含 Antigravity CLI）在 `xTraffic`（兒童交通安全短片腳本專案）中的系統提示詞與工作流規範。所有撰寫、修改、轉換與審查腳本的動作都必須嚴格遵守本文件。

---

## 1. 專案定位與目標受眾

- **目標受眾**：台灣學齡前至國小低中年級兒童（約 5–9 歲，主角為 8 歲哥哥「小宇」與 6 歲妹妹「小晴」）。
- **敘事基調**：溫暖、明亮、正向鼓勵的「小小安全偵探」教育口吻，搭配簡短易記的口訣，避免恐嚇或說教。
- **視覺技術規格**：`16:9` 寬螢幕、`24fps`、溫暖明亮的 3D Pixar / 繪本風卡通動畫，場景以台灣社區街道、騎樓、斑馬線與小綠人號誌為主。

---

## 2. 撰寫與修改前的必讀順序

進行任何腳本創作、分鏡調整、提示詞生成或安全審查前，請依序閱讀以下文件：

1. `01_planning/style_guide.md` — 視覺風格、光影、台灣街景元素與鏡頭節奏規範
2. `01_planning/character_bible.md` — 兄妹與配角固定外型、配色、書包反光條與 `Prompt Anchor`
3. `01_planning/safety_rules_checklist.md` — 台灣交通法規與兒童防禦性行走合規檢查表

---

## 3. 交通安全與零危險示範紅線

- **嚴格遵守台灣交通法規**：靠右行駛、白色枕木紋行人穿越道（斑馬線）、動態小綠人／紅燈小人倒數號誌、標線型或實體人行道、騎樓等在地要素不得混用左駕或國外街景規則。
- **絕對禁止危險示範畫面**：不得生成或描寫兒童闖紅燈、奔跑衝入車道、站在大車死角或內輪差區域、躲在車輛後方、滑手機過馬路、險象環生的急煞或碰撞畫面。
- **正向示範原則**：若需要提醒風險（例如轉彎車或視線死角），應以「退後一步」「聽見聲音」「遠遠停在安全線後」等正確且安心的動作呈現，不得先拍一次錯誤動作。
- **適齡與情緒安全**：不得出現血腥、受傷、驚嚇表情、刺耳喇叭或暴力畫面。

---

## 4. 三層指令碼格式規範

所有單集腳本位於 `02_scripts/<編號_英文主題>/`，並遵守三層結構：

1. **第一層（AV 雙欄腳本總表）**：於 `script.md` 前段提供 Markdown 表格，方便企劃與人工快速校對鏡頭編號、秒數、畫面、台詞與音效。
2. **第二層（`script.md`）**：
   - 檔頭必須包含標準 YAML frontmatter，必填欄位：
     - `id`（字串，如 `"EP01-crosswalk"`）
     - `title`（字串，如 `"小小安全偵探：過馬路停看聽"`）
     - `target_age`（字串，如 `"5-9"`）
     - `duration_sec`（整數，等於所有鏡頭秒數總和）
     - `aspect_ratio`（固定 `"16:9"`）
     - `style_preset`（預設 `"3d-pixar-taiwan-street"`）
     - `status`（`"draft"` | `"in_review"` | `"approved"`）
   - 每個鏡頭標題格式必須為：`### SCxx-SHxx (MM:SS - MM:SS)`，時間區間須從 `00:00` 起算、首尾連續無重疊無缺漏，且結束時間等於 `duration_sec`。
   - 每個鏡頭必須包含以下 4 個標籤：
     - `- **[視覺]**：`
     - `- **[提示詞]**：`
     - `- **[配音]**：`
     - `- **[音效]**：`
3. **第三層（`shot_manifest.json`）**：作為 AI 影音產製管線的 Single Source of Truth，須依 `prompts/md_to_json_converter.md` 由 `script.md` 同步產生，不得擅自與 `script.md` 分歧。

### 英文 `video_prompt` 強制規範

- 必須以 **`Warm bright 3D Pixar-style animation`** 開頭，並於結尾標註 **`24fps`**。
- 必須鎖定台灣街景元素（`Taiwanese community street`、`Taiwanese pedestrian signal`、`little green man`、`white zebra crosswalk`、`covered arcade` 等）。
- 凡兄妹或配角出現之鏡頭，須沿用 `01_planning/character_bible.md` 定義之英文外型描述與書包反光條特徵，避免 AI 生成漂移。
- 單鏡頭長度建議維持在 **5–8 秒**，以符合 Google Video AI（Veo）最佳生成節奏。

---

## 5. 標準工作流與驗證步驟

新增或修改任何腳本後，完成前必須依序執行：

1. **格式與一致性驗證**：
   ```bash
   python3 scripts/validate_scripts.py 02_scripts/<情境資料夾>/script.md
   ```
   若同時有 `shot_manifest.json`，驗證腳本會一併檢查 JSON 與 `script.md` 的 `shot_id`、總秒數與 `video_prompt` 是否一致。
2. **安全與適齡審查**：依 `prompts/safety_qa_reviewer.md` 逐項對照 `01_planning/safety_rules_checklist.md` 進行審查，確認無危險示範且符合台灣法規。
3. **狀態管理**：僅在格式驗證通過且安全審查為 `PASS` 後，方可將 `status` 由 `draft` 更新為 `approved`。
