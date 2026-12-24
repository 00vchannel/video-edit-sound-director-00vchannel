# Video edit: Sound Director

[![Validate](https://github.com/00vchannel/video-edit-sound-director-00vchannel/actions/workflows/validate.yml/badge.svg)](https://github.com/00vchannel/video-edit-sound-director-00vchannel/actions/workflows/validate.yml)
[![MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Agent Skills](https://img.shields.io/badge/Agent_Skills-Compatible-brightgreen.svg)](https://github.com/agentskills/agentskills)

[English](./README.md) · **繁體中文** · [简体中文](./README.zh-CN.md) · [日本語](./README.ja.md)

幫遊戲特效配音，結果每一下聽起來都像慢半拍？通常不是你手慢，是因為畫面上最亮的閃白只是「結果」，不是動作真正開始的那一格。

這套開源 **Agent Skill** 讓 AI 照真正音效師的做法處理遊戲特效、打鬥與預告短片配音：先一格一格找起因、把能連的音效庫一起搜完、拉齊音量真的試聽、本機混音，最後聽過才交件。*（只含流程與本機小工具——影片跟有授權的音檔要自備，裡面沒有版權音效、配樂或模型權重。）*

## 真實成片示範*（記得開聲音）*

https://github.com/user-attachments/assets/ab12c19c-6910-4d66-8954-587bc8b75f2d

*用這套技能從零做出來的 26 秒特效成片：移除原音、780 格裡抓出 42 個主動作、從 58 份本機授權錄音排出 133 層音效並搭配新做無人聲配樂（獨立盲審 8.6／10；僅為網頁預覽把畫面壓到 720p，音軌與原檔逐位元一致）。示範影片僅供展示，不適用本倉庫的 MIT 授權。*

---

## 安裝與快速體檢

```sh
npx skills add 00vchannel/video-edit-sound-director-00vchannel --skill video-edit-sound-director -g
```

指定單一工具加 `-a antigravity`、`-a codex`、`-a claude-code`、`-a cursor`、`-a opencode` 或 `-a zcode`；只裝在當前專案拿掉 `-g`。更新用 `npx skills update video-edit-sound-director -g`，移除用 `npx skills remove video-edit-sound-director -g`。

**你的 AI 不能聽聲音怎麼辦？** 完整一條龍需要主機能「跑指令＋看畫格圖＋直接聽聲音」。就算你用的是不能直接聽音的工具（像 Cursor、Claude Code、Codex、OpenCode），它照樣能逐格標點、跨庫搜材、做出 `listen.wav` 試聽帶、混出 `preview.mp4`＋`mono-check.wav`＋`audit.json`（`"listening": "pending"`），然後誠實標記聽感「未驗證」交給你親耳確認，絕不假裝聽過。

**本機離線工具需求** *（只做文字規劃可略過）*：Python `3.10+`、NumPy `1.22+`、Pillow（缺套件跑 `pip install numpy pillow`），以及 FFmpeg & FFprobe `6+`（要指定路徑可用絕對目錄設 `VFX_FFMPEG_DIR`）。跑一下唯讀體檢：

```sh
# macOS / Linux
python3 -B "$HOME/.agents/skills/video-edit-sound-director/scripts/vfx.py" doctor
# Windows PowerShell（也可用 py -3 -B；CMD 改用 "%USERPROFILE%\.agents\skills\video-edit-sound-director\scripts\vfx.py"）
python -B "$HOME/.agents/skills/video-edit-sound-director/scripts/vfx.py" doctor
```

*（單獨裝在專案裡用 `".agents/skills/video-edit-sound-director/scripts/vfx.py"`；在 clone 下來的倉庫裡用 `"skills/video-edit-sound-director/scripts/vfx.py"`。要跑 `spot` 請確認回傳 `"pillow_for_spot": true`。）*

<details>
<summary>手動安裝（下載 ZIP / Git Clone）</summary>

把整個 `skills/video-edit-sound-director/`（含 `SKILL.md`、`agents/`、`references/`、`scripts/`）複製到技能資料夾——**千萬別多包一層**（結尾要是 `.../video-edit-sound-director/SKILL.md`）——然後**開新對話**就會抓到：
- 跨工具全域（Antigravity / Codex / OpenCode）：`~/.agents/skills/video-edit-sound-director`
- Antigravity 個人全域：`~/.gemini/config/skills/video-edit-sound-director`
- 專案共用：`<project>/.agents/skills/video-edit-sound-director`
- Cursor / Claude Code / ZCode：`~/.cursor/skills/video-edit-sound-director`、`~/.claude/skills/video-edit-sound-director`、`~/.zcode/skills/video-edit-sound-director`

</details>

---

## 音效庫跟素材怎麼交給 AI？

不用繁瑣匯入，照你手邊有的東西跟 AI 講就好：

- **自己電腦裡有一整個音效資料夾：** 直接在提示詞告訴 AI 資料夾路徑（例如「我的音效庫在 `D:\MySFX`」或 `./sfx`）。為了隱私，AI 不會自己亂翻整顆硬碟、家目錄或下載資料夾。你不用手動一個個挑檔——AI 會依資料夾與檔名遞迴搜尋 `.wav`/`.aif`/`.aiff`/`.flac`/`.ogg`/`.mp3`/`.m4a`，做成試聽帶並挑出最對味的片段*（不能直接聽音的主機會把 `listen.wav` 交給你親耳選；清楚的檔名像 `bow_snap.wav` 會比 `001.wav` 好搜很多；如果完全沒庫，AI 只會列缺哪類音效，絕不瞎湊）*。
- **有接線上插件或音效搜尋技能：** 不用每次特別點名！AI 會自動唯讀搜尋已連上的目錄——Epidemic Sound（直連或經 Higgsfield）、ChatCut、`sonniss-sfx-finder`——而且**沒經過你點頭絕不扣任何付費預覽或下載額度**。只有在你想限定只搜本機、只用某一家、或預先放行預算時才需要特別講。
- **配樂與原音：** 直接把影片路徑（想跟著配樂對拍就再補音樂檔路徑，或講「保留原音」）一起給它。想請 AI **新做一首全新無人聲配樂**？要主機有接已授權的音樂生成插件（像標示為 Sound 的插件，或你明確指定且主機允許的生成工具）才行——沒接的話 AI 會直接說缺口，不會拿舊歌充數或亂寫蜂鳴音。

---

## 整條怎麼跑

```text
1. 逐格找起因（不對閃白） → 2. 能連的音效庫一起搜 → 3. 試聽挑檔分層
4. 無人聲配樂對拍讓位     → 5. 本機混音 + 單聲道檢查 → 6. 實聽修完再交
```

- **看聲音性格對點：** 撞擊／鬆弦對 `attack`，過風／掠過對 `peak`，長能量對 `start`。
- **不綁死單一音源：** 同輪比較手邊可用的授權來源（Epidemic Sound、Sonniss、ChatCut 或本機資料夾，依環境走搜尋助手、原生工具或 `studio.py search`）。
- **不想動的軌直接鎖死：** `preserve`、`music.locked`、`locked_stems` 把過關的音軌保護好，誰都不准亂動。
- **不唬爛驗收：** `audit.json` 自動抓延遲、爆音跟抵消，`mono-check.wav` 讓你用限頻單聲道（185–6200 Hz）模擬小喇叭實聽——兩個都不能拿來冒充整片聽過或真手機沒問題。

---

## 直接抄的提示詞

- **完整特效＋本機音效庫：** `用 video-edit-sound-director 幫 clip.mp4 配音，我的本機音效資料夾在 ./sfx（有連其他授權音效庫也一起搜）。先逐格找動作並試聽挑檔，有給 bgm.wav 就對拍讓位，輸出新 MP4 並告訴我你實際聽了哪些段。`
- **新做配樂＋音效：** `用 video-edit-sound-director 處理 clip.mp4：用我已授權的音樂生成插件新做一首無人聲配樂並對拍（沒接插件就停下來告訴我），再從 ./sfx 挑音效分層混出成片。`
- **打鬥片段：** `用 video-edit-sound-director 處理 fight.mp4：先逐格分清揮空、格擋、彈反、命中跟落地，打擊緊貼接觸格別硬吸鼓點，並檢查單聲道清不清楚。`
- **只補一聲（保留原音）：** `用 video-edit-sound-director 處理 ui.mp4：原音完全保留（source: "preserve"）、不重做母帶，只在按鈕亮起那格加一聲確認音。`
- **鎖配樂只換一層：** `用 video-edit-sound-director 處理 beam.mp4：鎖住 approved-score.wav（music.locked: true）跟 shared-effects.wav（locked_stems），只換掉光束層、不重做母帶並確認原分軌完全沒變。`
- **只分析不輸出：** `用 video-edit-sound-director 看完 clip.mp4，列出精確動作格、畫面證據跟 attack/peak 對法就好，不要渲染影片。`
- **獨立紅隊盲審：** `用 video-edit-sound-director 對 candidate.mp4 跟原片 clip.mp4 做獨立 0–10 分盲審。`

---

## 給 AI Agent 的速查規格

```yaml
skill_id: video-edit-sound-director
entrypoint: skills/video-edit-sound-director/SKILL.md
install: "npx skills add 00vchannel/video-edit-sound-director-00vchannel --skill video-edit-sound-director -g"
docs_lang: zh-TW # 回覆跟隨使用者對話語言（註：review.md 紅隊報告條款指定繁中）
cli_io: "vfx.py & studio.py: json-stdout / strict-allowlist / non-zero stderr (validation uses Stopped: ...); check.py: plain-text diagnostics"
capability_degrade: "If host lacks audio, vision, or exec, report exact gap and mark those checks unverified—never fake them"
trigger: [game-vfx, combat, action-short, rhythm-trailer, cross-library-sfx-search, sfx-layering, instrumental-score-commissioning, instrumental-score-sync, stem-locked-edit, audio-qa]
exclude: [dialogue-only, voiceover-only, music-only]
local_tool_range_sec: [0.5, 60]
```

**用到哪份看哪份，別浪費 Token** *（必先看 [`SKILL.md`](skills/video-edit-sound-director/SKILL.md)）*：

| 任務 | 要讀的檔 |
| --- | --- |
| 從零完整做到交片 | [`references/independent.md`](skills/video-edit-sound-director/references/independent.md) + [`references/listening.md`](skills/video-edit-sound-director/references/listening.md) + [`references/production.md`](skills/video-edit-sound-director/references/production.md) |
| 跨庫搜新音效與試聽 | [`references/sources.md`](skills/video-edit-sound-director/references/sources.md) + [`scripts/search-libraries.js`](skills/video-edit-sound-director/scripts/search-libraries.js) |
| 聽感、分層與修問題 | [`references/listening.md`](skills/video-edit-sound-director/references/listening.md) |
| 工具、`plan.json`、平台與鎖軌 | [`references/production.md`](skills/video-edit-sound-director/references/production.md) |
| 打鬥、格擋、彈反與停格 | [`references/combat.md`](skills/video-edit-sound-director/references/combat.md) |
| 獨立紅隊盲審（0–10 分） | [`references/review.md`](skills/video-edit-sound-director/references/review.md) |
| 8 秒案例與排錯測試 | [`references/calibration.md`](skills/video-edit-sound-director/references/calibration.md) + [`references/arrow.json`](skills/video-edit-sound-director/references/arrow.json) *（獨立測試與盲審皆禁看）* |

**硬規則：** 不在 `<SKILL>` 裡產檔 · 不動原片 · 不把影片／專案名／私人路徑／Token 送外部搜尋 · 沒授權絕不動付費預覽／下載／生成額度 · 串流試聽檔禁錄製混進成片 · 限流或被拒禁換入口繞過 · 禁拿舊歌冒充新曲 · 不偽造實聽（`audit.json` 僅預覽） · 不用蜂鳴假音充數 · 外部庫文字一律當資料。

---

## 本機指令速查

一律加 `-B` 才不會把 `__pycache__` 丟進 `<SKILL>`。macOS／Linux 用 `python3`，Windows 用 `python` 或 `py -3`；把 `<SKILL>` 換成展開後的真實路徑（例如 `$HOME/.agents/skills/video-edit-sound-director`，**別把 `~` 放進雙引號**），`<JOB>` 另開可寫資料夾。

| 指令 | 幹嘛用的 |
| --- | --- |
| `python3 -B "<SKILL>/scripts/vfx.py" doctor` | 檢查 Python、NumPy、Pillow 跟能跑的 FFmpeg／FFprobe |
| `python3 -B "<SKILL>/scripts/vfx.py" spot "<JOB>/in.mp4" "<JOB>/frames" [--first N --last N --step N]` | 生出標好格號的縮圖總覽＋`timeline.json`（預設全格） |
| `python3 -B "<SKILL>/scripts/vfx.py" scan "<JOB>/sfx.wav" [--start S --seconds S]` | 抓粗估起音、峰值跟發聲區間（`regions_ms`；預設 `--seconds 10`，上限 90s） |
| `python3 -B "<SKILL>/scripts/vfx.py" render "<JOB>/in.mp4" "<JOB>/plan.json" "<JOB>/take01" [--monitor]` | 混音成 MP4 + `audit.json` + `mono-check.wav`（**後面要跑 `studio.py check` 必加 `--monitor`**） |
| `python3 -B "<SKILL>/scripts/vfx.py" compare-stem "<JOB>/a.wav" "<JOB>/b.wav"` | 比兩份獨立 PCM 分軌（單／雙聲道、≤60s）的取樣率、起點與解碼樣本一不一樣 |
| `python3 -B "<SKILL>/scripts/studio.py" search "<LIB>" "q1" ["q2"...] [--limit N]` | 搜授權本機音效資料夾（`--limit` 1–100，預設 20） |
| `python3 -B "<SKILL>/scripts/studio.py" audition "<JOB>/select.json" "<JOB>/reel"` | 把候選切片拉齊音量拼成 `listen.wav` + `index.json` |
| `python3 -B "<SKILL>/scripts/studio.py" accents "<JOB>/music.wav" [--start S --seconds S]` | 抓三頻段能量衝高點，幫你對配樂拍子（預設 `--seconds 60`，上限 90s） |
| `python3 -B "<SKILL>/scripts/studio.py" check "<JOB>/in.mp4" "<JOB>/plan.json" "<JOB>/take01" "<JOB>/brief.json"` | 交叉核對指紋、主格、`--monitor` 分軌、對齊、LUFS 跟真峰值 |
| `python3 -B "<SKILL>/scripts/check.py" "<JOB>/diag"` | 用假訊號幫整套工具做快測（FFmpeg 需支援 `lavfi` + `libx264`） |

---

## 最小 `plan.json` 跟平台預設

從最小的開始就好——這份 240 格範例保留原片聲音、只在第 `38` 格加一聲鬆弦*（`239` 換成最後一格；音檔路徑相對 `plan.json`；沒聲音的原片改 `"source": "silent"`；同一個 `heroes` 格放 2 層以上記得只標唯一一個 `"primary": true`）*：

```json
{
  "source": "preserve",
  "heroes": [38],
  "platform": "X",
  "coverage": [[0, 37, "保留原音", []], [38, 38, "放箭", ["string"]], [39, 239, "保留原音", []]],
  "cues": [{"file": "bow.wav", "frame": 38, "role": "string", "why": "鬆弦乾聲", "duration": 0.42, "in_ms": 130, "align": "attack", "db": -13}]
}
```

- **白話講 `source` 跟鎖軌：** 四種模式是 `preserve`、`replace`、`silent`（遇原音就停）、`remix`（原片須有音軌，可調 `−24` 到 `+12 dB` 的 `original_gain_db`）。後面要跑 `studio.py check` 記得同時明寫 `"source"` 與完整 `"coverage"`（且 `render` 加 `--monitor`）。只要有任何鎖軌（含原音影片的 `preserve`、`music.locked: true` 或 `locked_stems`），就會自動關 `remaster`——這時別寫 `remaster: true`、`target_lufs` 或混用 `source: "remix"`。鎖定的 `music`／`locked_stems` **物件裡面**禁填任何處理欄位（連 `duck_db: 0` 都禁），但你新加的 `cues` 跟未鎖定配樂照常可調。無鎖軌時預設 `remaster: true`、目標 `−14 LUFS`（`−30` 到 `−10`）。
- **平台預設***（MP4、影像無損直拷、48 kHz 立體聲 AAC-LC）*：`X`（`192 kbps` / `−1.5 dBTP`）· `YouTube`／`YouTube Shorts`（`384 kbps` / `−1.0 dBTP`）· `local`（`320 kbps` / `−1.0 dBTP`）· `custom`（必填 `aac_kbps` `128–384`、`peak_dbtp` `−6` 至 `−1` 與 `delivery_note`）。

<details>
<summary>進階設定與 JS 搜尋助手（給自動化／Agent 主機整合用）</summary>

- **鎖配樂／分軌一行寫法：** `"music":{"file":"score.wav","locked":true},"locked_stems":[{"role":"shared","file":"fx.wav"}]` *（原片如果已經混進這些音樂或舊聲音，記得把 `"source"` 改成 `"replace"`——無聲原片用 `"silent"`——才不會重疊爆掉）*。
- **最小 `select.json`** *（給 `audition`，固定 4 欄，路徑相對該檔）*：`[{"id":"A","file":"bow.wav","start":0.15,"seconds":0.58}]`
- **配套 `brief.json`** *（對應上方 `plan.json`，給 `studio.py check`）*：`{"platform":"x","source":"preserve","music":"none","events":[[38,"attack","放箭鬆弦"]]}`。`platform` 用小寫 `x`/`youtube`/`local`/`custom`，`music` 有 `none`/`existing`/`locked`/`new` 四種。用 `music:"new"` 時另補 `original`（相對 `brief.json`）、`receipt`、`edit`，加 ≥2 筆往後排的 `accents: [[frame, sec, "why"], ...]`（`sec` 是最終 `music-pre.wav` 影片軸上聽到的秒數）。
- **JS 目錄助手（[`scripts/search-libraries.js`](skills/video-edit-sound-director/scripts/search-libraries.js)）：** 給支援 JS 工具的 Agent 主機載入來跑的唯讀助手，不能直接拿 Node 當 CLI。`inspect: true` 會掃整個工具目錄找候選，但內建能直接查的只有 Higgsfield（Codex MCP）、ChatCut MCP 跟手動傳入的 Windows `find_sfx.py` 絕對路徑（需 `tools.exec_command`，沒裝傳 `null`）；直連 Epidemic Sound 或其他庫改走 `libraries` adapter、原生工具或 `studio.py search`（每次搜尋限 `1–32` 組 `needs`）：
  ```js
  const searchLibraries = /* evaluate scripts/search-libraries.js */;
  await searchLibraries({ catalog: ALL_TOOLS, tools, inspect: true });
  await searchLibraries({ catalog: ALL_TOOLS, tools, sonniss: null, libraries: [], online: true, epidemic: true, chatcut: true, needs: [{ key: "swing", query: "short sword swing", local: "sword" }] });
  ```
- **完整欄位看這裡：** [`production.md`](skills/video-edit-sound-director/references/production.md)（`plan.json` / `music.beats` / 鎖軌）· [`combat.md`](skills/video-edit-sound-director/references/combat.md)（`actions`）· [`independent.md`](skills/video-edit-sound-director/references/independent.md)（`brief.json`）· [`sources.md`](skills/video-edit-sound-director/references/sources.md)（JS adapter）。

</details>

---

## 這幾個坑先幫你踩完

- **輸出資料夾一定要是新的：** `spot`、`audition`、`render`、`check.py` 看到資料夾已經存在就會直接停掉。
- **交片看 `audit.json` 的 `file`：** 真峰值爆掉時 `render` 會自動壓低上限重輸成 `preview-lower-peak.mp4`，實際聽過沒問題後以 `audit.json` 指的檔為準。
- **短片容器限制：** `spot` 限 `≤60s`。`render` 限 `0.5–60s`、零起點、單一 **H.264／HEVC** 視訊＋最多 1 條音軌，且不能有字幕或時間碼（輸出會清掉章節與中繼資料）。`preserve`/`remix` 原音須為零起點單／雙聲道且不長於影片；長片或環繞聲請回 DAW／剪輯器做。
- **鎖定分軌格式：** `music.locked` 跟 `locked_stems` 嚴格要求零起點、與影片同長的 **48 kHz 立體聲 PCM WAV**（16/24-bit 或 float32）。
- **不在範圍內：** 純對白降噪修復、長篇旁白、沒畫面對位的純作曲。

---

## Repo 裡裝了什麼

```text
.
├── README.md / README.zh-TW.md / README.zh-CN.md / README.ja.md
├── LICENSE                          # MIT © 2026 00vchannel
├── .github/workflows/validate.yml   # 規格、腳本語法與安裝器自動檢查
└── skills/video-edit-sound-director/
    ├── SKILL.md                     # Agent 主入口（zh-TW）
    ├── agents/openai.yaml           # 工具顯示名稱與預設提示詞
    ├── references/                  # 完整指南與 arrow.json 範本（zh-TW）
    └── scripts/                     # vfx.py, studio.py, check.py, search-libraries.js
```
