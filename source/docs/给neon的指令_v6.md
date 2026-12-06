# 给 neon 的指令 v6：视频字幕汉化试跑（ALZARA 1）

日期：2026-12-06　发令：Claude　验收：**画面效果与译文由用户验收**；§4 的技术硬指标（1–3、6、8）由 Claude 自己重测，不以回报结论为准

先读：`经验总结.md`、本文件全文。本轮**只做 ALZARA 1 一条**，验收通过后再发下一批。

---

## 0. 硬性边界（违反任何一条，整批退回）

1. **不碰游戏目录** `E:\YOUXI\steamapps\common\Blue Prince\` 下的任何文件（包括 `.resource`、`.assets`、`level2`、`BepInEx\` 全部内容）。写回游戏由 Claude 做。
2. **不改** `_工作文件\tests\`、`tests\allow*.json`、`tools\` 下任何已有文件。tests 目录 12 个文件的 md5 已登记，交付时会比对。
3. **不碰插件 / DLL**。BluePrinceJP.dll 按用户决定保持原版 `.orig`（md5 0b4f8750ad24bf7cbe667cf700feb024）。v5.4 插件、T26 冷启动冒烟**不再推进**，T19/T24/T26 的预期由 Claude 另行处理。
4. 原片只读：`ExportedProject\Assets\VideoClip\*.m4v` 不得改写。
5. 所有产出只写到 `E:\!!!!!\_工作文件\video_work\v6\ALZARA_1\`。
6. 回报里只写可复核的事实（命令、数字、文件路径）。没跑过的检查不要写"通过"。

允许：在本机安装 ffmpeg（winget 或 `imageio-ffmpeg` 均可，**必须带 libx264**）、`fonttools`；下载 Noto Serif CJK SC（OFL 字体，见 §3）。不需要 tesseract，也不需要 whisper。

---

## 1. 背景（已查清，不要重复调研）

- 游戏里的过场字幕是**烧进视频画面**的，不是文本对象，翻译表管不到，只能重做视频。
- 字幕位于画面下方黑色遮幅带（1080p 下约 y=940–1080）。之前片头 `_INTRO` 已用 `video_work\render.py` + `vlib.py` 汉化成功并已部署：方法是把字幕带涂黑，再按原字幕出现/消失的亮度曲线叠加中文。
- 写回游戏的方式（Claude 负责）：新视频**原位覆盖**在 `resources.resource` 里原片的字节位置上，再改 VideoClip 的大小字段。**所以新文件必须 ≤ 原片字节数。**
- 原片编码（ffprobe 实测）：H.264 **Constrained Baseline、level 4.0、无 B 帧**、yuv420p、1920×1080、24/1 fps；音频 AAC-LC。已部署的 `_INTRO_zh_final.m4v` 也是这套参数，照抄。

ALZARA 1 原片：`ExportedProject\Assets\VideoClip\ALZARA 1.m4v`，62,083,153 字节，2771 帧，115.477 s。

---

## 2. 任务步骤

### 2.1 字幕分段（帧精确）
- 逐帧读取字幕带（参考 `video_work\seg.py`），按亮度切出每一条字幕的 `[起始帧, 结束帧]`，**包含淡入淡出帧**。
- 同时记录每帧字幕带的最大亮度，供渲染时复现淡入淡出（参考 `render.py` 的 `FR` / `P` 百分位做法）。
- 检查遮幅带是否始终纯黑：在字幕文字以外，带内像素最大值 > 12 的帧要列出来（说明那里有画面内容，不能整条涂黑，需要只擦文字）。

### 2.2 读英文
- 每条字幕取中间帧，裁出字幕带拼成编号对照图（`segments_en.jpg`），由你看图读出英文。
- 写入 `segments.json`：`[{"id":1,"start":帧,"end":帧,"en":"...","zh":"..."}, ...]`。

### 2.3 翻译规则
- 人名地名、术语与 `_工作文件\game_ja.tsv` 一致：Alzara = **阿尔扎拉**，Simon = 西蒙，Mount Holly = 霍利山，Room 46 = 46号房。拿不准的先在 tsv 里搜英文原词。
- 语气贴合原文：算命机的台词是神秘、庄重的旁白腔。
- 中文标点（，。……「」），不加译注、不加解释（用户决定）。
- 一条英文字幕对应一条中文字幕，时间不变；不要合并或拆分。
- 中文行宽不超过 1500 px，超了就改写得更短，不换行。

### 2.4 渲染
- 字体：**完整版** Noto Serif CJK SC Medium（现有 `serif_sc_sub.otf` 只是 404 字的子集，会缺字）。从 notofonts/noto-cjk 官方发布下载，放到 `video_work\v6\fonts\`。
- 用 fonttools 检查：`segments.json` 里所有中文字符必须都在字体 cmap 中；缺字列表写进 `verify.json`，必须为空。
- 字号、颜色、垂直位置：以原英文字幕为准实测（文字高度、字幕带内的垂直中心、颜色取文字像素中位数）。中文字号让汉字视觉高度约等于英文大写字母高度的 1.15 倍。在 `verify.json` 里写下测得的值。
- 淡入淡出：中文的透明度逐帧跟随原英文的亮度曲线（原来亮度 0 的帧中文也是 0）。
- 擦除：遮幅带纯黑的帧直接涂黑字幕区；2.1 里列出的非纯黑帧只擦文字像素（参考 `vlib.erase_text`），不得涂黑画面内容。

### 2.5 编码
- 视频：libx264，`-profile:v baseline -level 4.0`，无 B 帧，`-pix_fmt yuv420p`，帧率与原片完全一致（24/1），GOP 48。质量先用 CRF 16；若成片 > 原片字节数，逐步调高 CRF 直到 ≤ 原片，并记录最终 CRF。
- 音频：**原样复制**（`-c:a copy`），不得重新编码。
- 帧数必须与原片完全一致（2771）。
- 可以分段渲染再拼接，但拼接处不得有重复帧或丢帧。

---

## 3. 交付物（全部在 `video_work\v6\ALZARA_1\`）

| 文件 | 内容 |
|---|---|
| `ALZARA_1_zh.m4v` | 成片 |
| `segments.json` | 每条字幕的帧范围、英文、中文 |
| `segments_en.jpg` | 原片每条字幕中间帧的字幕带拼图（带编号） |
| `compare.jpg` | 每条字幕中间帧：上原片、下成片，整帧缩到 960 宽，带编号 |
| `fades.jpg` | 任选 2 条字幕，各取淡入 3 帧 + 淡出 3 帧的原片/成片对照 |
| `verify.json` | 见 §4 的各项实测值 |
| `render_v6.py` | 可复现脚本：`python render_v6.py "ALZARA 1" segments.json` 能重新生成同一成片 |
| `回报.md` | 做了什么、遇到什么、各项实测数字 |

---

## 4. 验收标准（4、5、7 由用户看片验收；其余由 Claude 重测）

1. 成片字节数 ≤ 62,083,153。
2. ffprobe：Constrained Baseline、level 40、has_b_frames=0、yuv420p、1920×1080、24/1、nb_frames=2771、时长与原片相差 < 1 帧。
3. 音频流与原片逐字节相同（两边 `ffmpeg -i X -map 0:a -c copy -f md5 -` 的结果一致）。
4. 遮幅带以外的画面与原片一致：逐帧对 y<930 区域算 PSNR，全片最低值 ≥ 38 dB（只有重新编码带来的损失）。
5. 每条字幕的中文出现帧范围与原英文一致（差 ≤ 1 帧）；字幕之间没有残留英文笔画（Claude 会抽帧放大检查）。
6. 缺字列表为空。
7. 译文由用户审看；术语与 tsv 不一致即退回。
8. tests 目录 md5 与登记值一致，游戏目录无任何改动。

用户验收通过、Claude 复测技术指标通过后，由 Claude 写回游戏，再给出剩余视频的批量指令。

---

## 5. 批量（ALZARA 1 已通过：用户看片验收 + Claude 复测，2026-12-06 已写回游戏）

按与 ALZARA 1 完全相同的标准，处理其余视频。`_INTRO` 已于 11 月完成，跳过。

1. **先扫描**：对其余 23 条视频逐帧检测字幕带有无文字，交付 `video_work\v6\scan.json`：`{视频名: {"has_subs": bool, "segments": n, "duration": s}}`。没有字幕的视频不处理。
2. 有字幕的，逐条按 §2–§4 做，每条一个目录 `video_work\v6\<视频名>\`，交付物与 ALZARA 1 相同。
3. 建议顺序：ALZARA 2–6（同一场景、同一样式）→ THE-TRUE-ENDING（红王子诗朗诵，用户已截到英文字幕）→ 其余。
4. 红王子诗（"There was once a red prince…"）在游戏里另有一本绘本《红王子》，它的中文已在 `game_ja.tsv` 里（搜 "red prince"、"canary"）。视频字幕要与绘本译文**完全一致**，不要另译。
5. 每完成 2–3 条就交一次，用户看片，Claude 复测、写回。
6. 每条的帧数、音轨、大小、Baseline 等硬指标照旧；THE-TRUE-ENDING 原片 305 MB，同样必须 ≤ 原片字节数。
