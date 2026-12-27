# 角色設定聖經（Character Bible）

本文件鎖定所有劇集的核心角色與配角外型、服裝配色、書包反光條、語音性格與英文 `Prompt Anchor`，確保跨鏡頭、跨集數使用 Google Video AI（Veo）生成時維持視覺一致性。

---

## 1. 主要角色

### 1.1 哥哥「小宇」(`brother`)

| 項目 | 設定 |
| :--- | :--- |
| 年齡與身份 | 8 歲，台灣國小二年級哥哥，責任感強、喜歡帶隊當「安全偵探」 |
| 外型特徵 | 俐落黑色短髮、明亮圓眼、溫暖笑容、身材略高於妹妹約一顆頭 |
| 固定服裝 | 天空藍翻領 Polo 衫、深藍及膝短褲、藍白運動球鞋、白色短襪 |
| 關鍵識別配件 | **海軍藍配亮黃色書包，背面與肩帶皆有明顯螢光黃綠反光條** |
| 配音設定 | `speaker: "brother"`；童聲開朗、穩定、有領隊精神（`cheerful`、`calm`、`proud`） |
| 參考圖路徑 | `03_assets/characters/brother_v1.png` |

**固定英文 `Prompt Anchor`：**
```text
an 8-year-old Taiwanese boy with neat short black hair, sky-blue polo shirt, navy shorts, blue-and-white sneakers, wearing a navy-and-yellow school backpack with bright neon yellow-green reflective strips
```

---

### 1.2 妹妹「小晴」(`sister`)

| 項目 | 設定 |
| :--- | :--- |
| 年齡與身份 | 6 歲，台灣幼兒園大班／國小一年級妹妹，好奇心旺盛、樂於學習口訣 |
| 外型特徵 | 及肩深黑髮、左右兩側綁著小小低雙馬尾並夾有亮黃色髮夾、可愛酒窩 |
| 固定服裝 | 溫暖珊瑚橘圓領短袖 T 恤、淺牛仔吊帶短褲、珊瑚橘配白色運動鞋、白色短襪 |
| 關鍵識別配件 | **薄荷綠小書包，背面與肩帶皆有明顯螢光黃綠反光條** |
| 配音設定 | `speaker: "sister"`；活潑清脆、帶有好奇提問感（`curious`、`cheerful`、`excited`） |
| 參考圖路徑 | `03_assets/characters/sister_v1.png` |

**固定英文 `Prompt Anchor`：**
```text
a 6-year-old Taiwanese girl with shoulder-length black hair in two small low pigtails with yellow hair clips, coral-orange t-shirt, light denim overall shorts, coral-and-white sneakers, wearing a mint-green school backpack with bright neon yellow-green reflective strips
```

---

## 2. 配角與旁白

### 2.1 旁白「安全博士」(`narrator`)

| 項目 | 設定 |
| :--- | :--- |
| 角色定位 | 溫暖可靠的成年旁白聲音，負責在關鍵時刻總結口訣與安全觀念 |
| 配音設定 | `speaker: "narrator"`；溫柔清晰、語速適中、適合 5–9 歲理解（`warm`、`encouraging`、`clear`） |
| 畫面出現方式 | 僅配音，不需真人出鏡 |

### 2.2 友善駕駛 (`driver`)

| 項目 | 設定 |
| :--- | :--- |
| 外型與車輛 | 約 35–40 歲台灣成年駕駛（左駕駕駛座），穿著簡潔淺米色襯衫、面帶友善微笑與點頭手勢；駕駛乾淨的圓潤款白色休旅車（`white SUV`） |
| 關鍵動作 | 提前減速、於白色停止線前完全停妥、與兄妹眼神確認並微笑點頭禮讓 |
| 參考圖路徑 | 依情境參考 `03_assets/environments/` 或於提示詞直接鎖定特徵 |

**固定英文 `Prompt Anchor`：**
```text
a friendly Taiwanese adult driver in a light beige shirt sitting on the left-hand driver seat of a clean white SUV, smiling warmly and nodding calmly
```

---

## 3. 一致性與連戲守則（Continuity Rules）

1. **服裝與書包不可更換**：在同一集甚至同一系列中，兄妹的衣服顏色、髮夾與反光條書包配色須全程一致，不得擅自換裝或遺漏反光條。
2. **身高比例固定**：雙人同框時，哥哥「小宇」固定略高於妹妹「小晴」（約半顆至一顆頭差距）。
3. **舉手慣用手統一**：過馬路示警時，兩位主角統一**高舉右手**，並保持微笑與眼神專注前方來車。
4. **參考資產對齊**：凡鏡頭畫面出現哥哥、妹妹或台灣街景代表物，於 `shot_manifest.json` 的 `visual.reference_assets` 中皆須引用對應路徑（例如 `03_assets/characters/brother_v1.png`、`03_assets/characters/sister_v1.png`）。
