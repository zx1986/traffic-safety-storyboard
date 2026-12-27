# 視覺風格指南（Style Guide）

本文件定義 `xTraffic` 兒童交通安全教育短片的統一美術風格、光影色彩、台灣街景視覺語彙與 AI 影片生成提示詞規範。

---

## 1. 技術規格與預設風格

| 項目 | 規範值 |
| :--- | :--- |
| 畫面比例 (`aspect_ratio`) | `16:9` 寬螢幕 |
| 影格率 (`fps`) | `24fps` |
| 風格預設 (`style_preset`) | `3d-pixar-taiwan-street` |
| 單鏡頭時長 | `5–8 秒`（配合 Google Video AI / Veo 穩定生成節奏） |
| 目標觀眾年齡 | `5–9 歲`（明亮清晰、構圖單純、焦點明確） |

---

## 2. 美術風格與光影設定

- **整體風格**：溫暖明亮的 3D 卡通動畫（Pixar / 現代兒童繪本質感），圓潤友善的人物與環境比例、細緻但不過度寫實的材質紋理。
- **光影基調**：晴朗台灣早晨的自然陽光（`bright sunny morning light`），色溫溫暖微金、陰影柔和透明（`soft natural shadows`），避免昏暗、陰森、高對比逆光或霓虹眩光。
- **配色原則**：
  - 環境底色：米白磁磚騎樓、淺灰柏油路面、磚紅／暖灰實體人行道或柔和綠色標線型人行道、翠綠行道樹。
  - 安全焦點色：純白枕木紋斑馬線、螢光黃綠書包反光條、清晰的紅燈小人／小綠人號誌、清爽的天藍與珊瑚橘主角服裝。

---

## 3. 台灣街景視覺語彙與英文 Prompt Anchors

| 台灣街景元素 | 視覺特徵說明 | 建議英文 Prompt Anchor |
| :--- | :--- | :--- |
| 行人號誌（小綠人／紅燈小人） | 台灣雙層直立式行人專用號誌，上方紅燈靜止小人、下方動態小綠人與數字倒數 | `Taiwanese pedestrian countdown traffic signal with animated little green man` / `red standing pedestrian signal` |
| 白色斑馬線（枕木紋行人穿越道） | 台灣道路清晰白色長條枕木紋，搭配白色停止線 | `crisp white zebra crosswalk and white stop line on Taiwanese asphalt road` |
| 騎樓 | 台灣社區一樓連貫有遮蔽的走廊、淺色方格磁磚柱列、溫暖日常店招 | `Taiwanese covered arcade (qilou) with tiled pillars and cozy low-rise storefronts` |
| 人行道 | 實體地磚人行道（可配黃色導盲磚）或綠色標線型人行道 | `raised Taiwanese brick-tile sidewalk with yellow tactile paving` / `green painted roadside pedestrian walkway` |
| 道路交通方向 | 靠右行駛（左駕駕駛座）、常見白色休旅車／小型轎車／社區速克達機車 | `right-hand traffic lane, left-hand drive white SUV` |
| 街區環境 | 台灣低至中層住宅大樓、社區小公園、繁體中文簡潔路牌 | `sunny Taiwanese residential neighborhood with lush street trees, neighborhood park, and subtle Traditional Chinese street signs` |

---

## 4. 鏡頭語言與剪輯節奏

- **兒童平視視角優先**：多採用 `child eye-level` 中景與中特寫，讓小朋友產生代入感，並清楚呈現轉頭「左看、右看、再左看」與「舉起右手」的動作。
- **視線清晰原則**：每個鏡頭只強調 **1 個核心安全動作**，避免背景過度雜亂或大量車輛同時快速竄出。
- **駕駛確認對切**：過馬路鏡頭必須安排「兒童舉手」與「友善駕駛點頭＋輪胎完全靜止」的清晰對切（`shot-reverse-shot`）。
- **常用景別標籤 (`shot_type`)**：
  - `wide_to_medium`、`medium_tracking`、`medium_two_shot`、`medium_close_up`、`child_eye_level`、`close_up`、`shot_reverse_shot`、`celebratory_medium_wide`。

---

## 5. Prompt 固定句型與禁用元素

### 必須包含
- 開頭固定：`Warm bright 3D Pixar-style animation, ...`
- 結尾固定：`..., 24fps.`
- 至少一項明確台灣場景特徵（如 `Taiwanese community sidewalk`、`Taiwanese pedestrian signal`、`white zebra crosswalk`）。

### 負面與避免清單（Negative / Avoid）
- 禁止寫實恐怖風、陰雨灰暗氛圍、過度複雜或扭曲的中文看板文字。
- 禁止歐美黃色雙線過街燈、日本靠左行駛街道、右駕駕駛座。
- 禁止任何危險交通動作（奔跑闖紅燈、急煞揚塵、車輛擦身而過、人物驚慌哭泣）。
- 禁止未經授權之商業品牌 Logo、真實車牌號碼或特定政治符號。
