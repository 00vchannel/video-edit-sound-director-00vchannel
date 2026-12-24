# Video edit: Sound Director

An Agent Skill for frame-accurate game VFX, combat, action short, and trailer sound design — covering frame-by-frame spotting, automated cross-library SFX search and auditioning (Epidemic Sound, Sonniss, and other authorized sources), SFX layering, instrumental soundtrack alignment, local mixing, self-review, and independent red-team QA.

為遊戲特效、技能動畫、動作短片、打鬥、戰鬥與節奏型預告打造的 AI Agent 音效導演技能。整合逐格畫面判讀、跨庫音效搜尋與試聽、分層混音、無人聲配樂對位、自主回聽修正與獨立審核流程，並附帶可離線執行的本機檢視、試聽、搜尋與混音工具。

> 本儲存庫提供 AI 開發／創作工具使用的流程指引、基準參考與本機腳本；**不包含**任何商用音效素材、配樂或模型權重，使用者須自行提供有使用權的影片與聲音素材。

## 核心能力

- **畫面先行、逐格對點**：依實際呈現時間戳逐格檢視全片，分清動作起因與結果閃白，並依素材特性區分起音（`attack`）、峰值（`peak`）與切點（`start`）。
- **跨庫自動搜尋與試聽**：自動盤點目前環境可用的音效來源（包含 Epidemic Sound、Higgsfield、Sonniss、ChatCut 與已授權本機資料夾），對同一組聲音需求同輪查詢並比較實際聽感，可跨庫混用不同聲部。
- **選材試聽與分層邏輯**：先建立有辨識度的乾聲與主擊，再按功能補齊重量、動勢、空間與尾韻；提供連續能量層（如持續蓄能）與打鬥接觸判讀準則。
- **配樂對位與分軌保護**：支援保留原音（`preserve`）、鎖定核准配樂與分軌（`locked` / `locked_stems`），或依畫面主擊重剪／對位無人聲配樂並讓位混音。
- **離線本機工具與客觀查驗**：隨附 `vfx.py`、`studio.py`、`check.py` 與 `search-libraries.js`，可產出逐格聯絡表、跨庫查目錄、掃描起音、產生等響度試聽帶、執行混音輸出，並輸出 `audit.json` 與限頻單聲道檢查檔（`mono-check.wav`）。
- **獨立實作與紅隊審核**：內建製作者與審核者角色邊界，抽查跨庫搜尋與實聽紀錄，區分「已看、已聽、已量測、未驗證」，避免以工具執行成功冒充聽感驗收。

## 安裝

### 使用 Skills CLI（推薦）

在已安裝 Node.js 與 npm 的環境執行，安裝為全域技能：

```sh
npx skills add 00vchannel/video-edit-sound-director-00vchannel --skill video-edit-sound-director -g
```

若要指定特定 AI 工具，可加上對應參數（省略 `-g` 則安裝至目前專案）：

```sh
npx skills add 00vchannel/video-edit-sound-director-00vchannel --skill video-edit-sound-director -g -a codex
npx skills add 00vchannel/video-edit-sound-director-00vchannel --skill video-edit-sound-director -g -a claude-code
npx skills add 00vchannel/video-edit-sound-director-00vchannel --skill video-edit-sound-director -g -a cursor
npx skills add 00vchannel/video-edit-sound-director-00vchannel --skill video-edit-sound-director -g -a opencode
npx skills add 00vchannel/video-edit-sound-director-00vchannel --skill video-edit-sound-director -g -a zcode
```

其他 CLI 選項請見 [Skills CLI](https://github.com/vercel-labs/skills)。

### 手動安裝

透過 **Code → Download ZIP** 下載後，將完整的 `skills/video-edit-sound-director` 資料夾（包含 `SKILL.md`、`agents/`、`references/` 與 `scripts/`）複製到對應技能目錄，然後重新開啟對話：

| 工具 / 用途 | 技能目錄 |
| --- | --- |
| 跨工具全域（Antigravity / Codex 等） | `~/.agents/skills/video-edit-sound-director` |
| Antigravity 個人全域設定 | `~/.gemini/config/skills/video-edit-sound-director` |
| 專案共用（Antigravity / 多工具） | `<project>/.agents/skills/video-edit-sound-director` |
| Cursor / Claude Code / ZCode | `~/.cursor/skills/`、`~/.claude/skills/`、`~/.zcode/skills/` |

## 本機腳本環境需求

純文字分析與規劃不需要額外套件；若要執行內附本機工具（`scripts/vfx.py`、`scripts/studio.py`、`scripts/check.py`），請確認本機具備：

- **Python** 3.10+
- **NumPy** 1.22+
- **FFmpeg / FFprobe** 6+（若需指定特定工具路徑，可設定環境變數 `VFX_FFMPEG_DIR`）
- **Pillow**（產生逐格聯絡表時需要）

跨庫目錄搜尋助手 `scripts/search-libraries.js` 供支援 JavaScript 工具呼叫環境的 Agent 載入使用（唯讀目錄查詢，不自動下載或扣費）。

執行前可先檢查環境：

```sh
python -B skills/video-edit-sound-director/scripts/vfx.py doctor
```

## 使用範例

在支援 Agent Skills 的工具中指定 `video-edit-sound-director`，並提供影片路徑與本次需求（例如是否保留原音、是否加無人聲配樂、交付平台；Agent 會自動盤點環境中可用的音效庫與本機素材）：

> 請使用 `video-edit-sound-director` 為這支 8 秒遊戲技能特效影片跨庫搜尋、試聽並製作分層音效：逐格檢查畫面並列出主動作，同輪比較目前可用的音效來源，保留清楚的物理材質辨識聲與連續能量變化，最後回聽成片與單聲道檢查檔並交付完整影片。

## 適用範圍與限制

- 適用於遊戲特效、技能展示、動作短片、打鬥、戰鬥與節奏型預告；不適用於純對白修復、長篇人聲配音或純音樂創作。
- 內附混音工具針對 0.5–60 秒、零起點、單一 H.264／HEVC 視訊與最多一條原音軌的短片設計；複雜多軌、環繞聲或長片請依相同準則於原剪輯器製作。
- 腳本產生的 `audit.json` 與量測值屬於客觀篩檢與預覽證據，不能取代實際聽音確認或目標社群平台的實機轉碼複核。

## 檔案導覽

- [SKILL.md](skills/video-edit-sound-director/SKILL.md)：技能入口、適用範圍、跨庫搜尋觸發、製作順序與交付前判斷。
- [references/sources.md](skills/video-edit-sound-director/references/sources.md)：音效來源盤點、跨庫搜尋（Epidemic Sound、Sonniss、Higgsfield、ChatCut 等）與實聽取得邊界。
- [references/independent.md](skills/video-edit-sound-director/references/independent.md)：從空白專案獨立完成看片、跨庫選材、配樂對位、混音與回聽的完整流程。
- [references/listening.md](skills/video-edit-sound-director/references/listening.md)：聽感判準、選材切片、能量層遷移與聽覺問題排查。
- [references/production.md](skills/video-edit-sound-director/references/production.md)：本機工具指令、計畫檔結構、平台交付條件、分軌鎖定與驗收邊界。
- [references/combat.md](skills/video-edit-sound-director/references/combat.md)：打鬥、格擋、招架、連擊、停格與戰鬥接觸紀錄格式。
- [references/review.md](skills/video-edit-sound-director/references/review.md)：獨立實作與紅隊盲審的角色隔離、跨庫抽查、審查要點與評分標準。
- [references/calibration.md](skills/video-edit-sound-director/references/calibration.md)：《七彩箭》案例拆解、五版光束實測數據與跨工具排錯檢查題。
- [references/arrow.json](skills/video-edit-sound-director/references/arrow.json)：8 秒特效配音時間表範例模板。
- [scripts/search-libraries.js](skills/video-edit-sound-director/scripts/search-libraries.js)：跨庫唯讀目錄搜尋助手（支援工具目錄盤點與多庫整合查詢）。
- [scripts/vfx.py](skills/video-edit-sound-director/scripts/vfx.py)：環境檢測、逐格抽圖、素材起音掃描、混音渲染與鎖定分軌比對工具。
- [scripts/studio.py](skills/video-edit-sound-director/scripts/studio.py)：本機素材搜尋、等響度試聽帶產生、配樂重音偵測與成片一致性檢查工具。
- [scripts/check.py](skills/video-edit-sound-director/scripts/check.py)：可選的跨工具校準自測腳本。
- [agents/openai.yaml](skills/video-edit-sound-director/agents/openai.yaml)：Codex 等支援工具的顯示設定。

## License

[MIT](LICENSE) © 2026 00vchannel
