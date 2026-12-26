# 蓝途王子（Blue Prince）简体中文汉化 · 完整包

> 如有问题，请进Q群：1125913560

> 如果这个汉化帮到了你，欢迎来爱发电请我喝杯奶茶https://afdian.com/a/IrisVess

> 包内的贴图、场景数据和过场视频由游戏原版素材修改而来。

> 🚧 **这一版存在小部分文字错位、图标重叠、个别文本未翻译等问题，后续版本会陆续修复。**

## 🖼️ 截图

| | |
| --- | --- |
| ![主菜单](screenshots/01_主菜单.jpg) | ![开场来信](screenshots/02_开场来信.jpg) |
| ![抽选房间](screenshots/03_抽选房间.jpg) | ![会客厅信件](screenshots/04_会客厅信件.jpg) |

---

## 📦 包含内容

| 部分 | 说明 |
| --- | --- |
| 📝 文字汉化 | BepInEx 6 (`be.793`，含 `XUnity.Common.dll`) + `BluePrinceJP` 原版插件 + 中文翻译表（43,169 条）+ 中文字体，覆盖菜单、物品、图书、信件、终端、谜题说明与全量结束一天结算评语；已对图书/信件做整书统一排版 |
| 🔁 Ctrl 切换修复 | `BluePrinceToggleFix.dll`：按左 Ctrl 中英切换后，不再残留已经消失的旧提示 |
| 🧠 逻辑读文本修复 | `BluePrinceLogicReadFix.dll`（v1.1.0）：修复 12 处游戏 PlayMaker FSM 直接读取 UI 文本做逻辑比较导致的异常（保安室术语表词条点击、蓝图当前房间显示、结束一天结算、终端/菜单交互等），纯逻辑层隔离、零显示钩子 |
| 🎨 展示层修正（**必装**） | `BluePrinceDisplayFix.dll`（v1.1.9）：**与中文翻译表存在 2 项强依赖，不可单独删除**——①《黑桥的诅咒》隐藏英文首字下沉防与中文正文碰撞；②第二版《奥林迪亚史》按版次隔离涂黑（避免初版泄涂黑/双重涂黑）。另含神龛/收发室装箱单/借阅日期等展示修正，内置 O(1) 名称预筛与限次错误日志 |
| 🃏 贴图 | 房间卡片、抽选卡、地图、家谱等 1200 多张贴图上的文字换成中文 |
| 🏷️ 场景标题 | 你发现了 / 你购买了 / 你组装了 / 你挖到了等物品标题与场景内文字 |
| 🎬 过场视频 | 片头（旁白字幕、书桌段落）、算命机阿尔扎拉第 1–6 段，以及两段后期过场动画的字幕为中文，保持原版字体风格与淡入淡出 |

适用版本：**2026-11-20 的 Steam 版**。游戏更新后，安装脚本会自动检测到并停止，需要重新生成补丁。
当前版本：**v6.3（2026-12-12）**。

---

## 📝 更新记录

**v6.3（2026-12-12）**
- 支持直接覆盖更新：新版本解压到旧版本文件夹里覆盖，再运行 `apply.bat`。
- 图书与信件排版：逐页对照中英截图，复查约 600 页文档，修正 200 多处错位、字号过小、行距压线、标题挤压与图标错位（练习纸、工头日志、宝座便条、温室便条、地契、出生证明、日记、剪贴簿、《新线索》草稿等）。
- 贴图：再替换 22 处贴图文字（男爵难题说明框、档案室照片、邮戳与邮票、礼品店、地图等 12 张图集）。
- `BluePrinceDisplayFix.dll` 升级到 v1.1.9：同一段英文在不同文档里需要不同排版时按文档单独处理（日记房间名、园丁日志标题、印刷版《红王子》）；部分文档的中文整体上下微调以对齐横线（切回英文时自动还原）；大厅分隔卡日期铺满整行；3D 字牌（泵房铭牌等）显示中文。

**v6.2（2026-12-10）**
- 插件架构与稳定性：BepInEx 升级至 `be.793`（保留 `XUnity.Common.dll`）；默认关闭 `LogTextFontTrace` 消除进游戏日志卡顿；新增双独立修复插件 `BluePrinceLogicReadFix.dll`（12 处逻辑读文本修复）与 **必装** `BluePrinceDisplayFix.dll`（展示层修正与 2 项翻译表强依赖，拆分为独立 DLL 便于排查/回退）；`BluePrinceJP.dll` 维持原版 `.orig`。
- 文字与术语：全量补齐结束一天庄园结算评语、收发室信件与术语表词条；统一关键定名——区域名 `Grounds` 统一为「户外区」（与室内 `Courtyard`「庭院」区分，普通名词 `groundskeeper` 保持「园丁」）、`Eraja/Erajan` 词根统一为「埃拉贾」、`Ajeran` 统一为「阿杰兰」、伦道夫署名与「管理员密钥」全表统一。
- 图书与信件精排：基于 159 张实机中英对比截图完成全游戏图书、日记、红信与手稿精装排版（消除 Flush 末行拉裂、对齐横线本草稿行高、修复《黑桥的诅咒》《奥林迪亚史》《上下铺日记》《遗嘱》等数十处错位与溢出）。
- 贴图策略：《新线索》插图贴图维持英文原版不剧透谜题；其余 v6.1 全部房间卡/地图贴图与视频完整保留。

**v6.1（2026-12-08）**
- 文字：修正 85 处误译、漏译和译名不一致（例如钥匙开锁提示的肯定/否定、撬锁扩音器、房间效果说明、诗句译文），6 个备用房间的名字与房间卡片统一。
- 贴图：重绘 90 张房间卡片与图集（重复印字、残留英文、图标压字、撞名的房间名、断行等）。
- 视频：新增算命机阿尔扎拉第 5、6 段及两段后期过场动画的中文字幕。

**v6（2026-12-06）**：首个完整包。

---

## 🚀 安装

### Windows

1. 打开右侧 **Releases** → 最新版本 → 在 **Assets** 里下载 zip。
2. 解压到任意位置（不需要放进游戏目录）。
3. **关闭游戏**，双击 `apply.bat`。
4. 看到绿色的「全部完成」即可启动游戏。

> **从旧版本更新**：把新版本解压到旧版本的文件夹里，重名文件全部替换，再双击 `apply.bat` 就行，不用先还原。

脚本会自动从 Steam 库里找到游戏目录，找不到时会让你手动输入。
**第一次启动会比平时慢一两分钟**（BepInEx 在生成文件），之后就正常了。

> 仓库本身不含补丁数据 `data/*.bin`（体积太大），只在 Releases 的 zip 里。

### Linux（Steam Play / Proton）

Linux 版使用 `apply.sh`，安装同一份补丁数据、文字汉化与插件；游戏仍由 Steam 通过 Proton 启动。脚本需要系统提供 `python3`，不需要安装 PowerShell。

1. 下载并**完整解压**完整包；从旧版更新时，把新包解压到旧版本的文件夹里，重名文件全部替换。
2. **关闭游戏**。打开终端，进入本文件夹并运行：

   ```bash
   chmod +x apply.sh restore.sh
   ./apply.sh
   ```

3. 脚本会自动查找原生 Steam、Flatpak、Snap 目录以及 `libraryfolders.vdf` 中登记的其他 Steam 库。找不到游戏时会在终端询问目录，也可以直接指定：

   ```bash
   ./apply.sh --game "/path/to/Steam/steamapps/common/Blue Prince"
   ```

4. 看到绿色的“全部完成”即可启动游戏。首次启动需要生成 IL2CPP 互操作文件，可能等待一到两分钟。

Linux 下必须让 Wine 使用补丁自带的 `winhttp.dll`，否则 BepInEx 不会启动，表现为房间卡片和图标已有中文，但系统界面及游戏文本仍是英文。`apply.sh` 会自动在已有的 Proton 前缀中为 `BLUE PRINCE.exe` 设置 `winhttp=native,builtin`。如果脚本提示尚未找到 Proton 前缀，请先在 Steam 的 Blue Prince 启动选项里填写：

```text
WINEDLLOVERRIDES="winhttp=n,b" %command%
```

**Linux 字体兼容处理**：预填充 `ZenKurenaido-Regular.ttf` 会在 Proton/Wine 下阻塞 Unity 主线程并导致启动卡死。Linux 脚本不会启用这个字体，而会保留为 `ZenKurenaido-Regular.ttf.linux-disabled`；BluePrinceJP 会自动把手写体回退到已正常加载的 Noto Sans，系统界面和游戏内容仍使用完整中文翻译表。

旧版 `apply.ps1` 留下的 `backup` 会按内容 SHA-256 识别，升级时无需先手动还原。

---

## ↩️ 还原

- **Windows**：关闭游戏，双击 `restore.bat`（需要保留安装时生成的 `backup` 文件夹）。
- **Linux**：关闭游戏，在本文件夹的终端里运行 `./restore.sh`（同样需要保留 `backup`）。它只还原贴图、场景和视频；文字汉化仍保留，可在游戏里按左 Ctrl 切换英文原文。
- **文字临时看英文原文**：游戏里按 **左 Ctrl**。部分英文字谜依赖原文，卡住时可以切换查看。
- **彻底恢复原版**：Steam 里右键游戏 → 属性 → 已安装文件 → **验证游戏文件完整性**，再删除游戏目录里的 `BepInEx`、`dotnet`、`winhttp.dll`、`doorstop_config.ini`。

---

## 🛡️ 安装脚本的安全检查

- 补丁数据逐个校验 SHA-256，下载不完整会直接停止。
- 游戏文件必须是原版（或已经是汉化版）才会写入；对不上就**什么都不改**。
- 写入前把会被覆盖的原始数据备份到 `backup`（`level2` 整个文件备份），写入后再校验一遍。

---

## ❓ 常见问题

**Xbox / 微软商店（XGP）版能用吗？**
目前只适配 Steam 版。商店版的游戏程序与 Steam 版不同，正在测试中，暂时请不要安装。

**还是英文？**
确认游戏目录里有 `winhttp.dll` 和 `BepInEx` 文件夹，`BepInEx/LogOutput.log` 在启动后会更新。从 Steam 启动没效果时，试试直接双击 `BLUE PRINCE.exe`。

**Linux 下只有图标变中文，界面和内容仍是英文？**
这是 Proton 没有加载本地 `winhttp.dll`，不是翻译表缺失。关闭游戏后重新运行 `./apply.sh`，脚本会给已有的 Proton 前缀补上配置；若尚未生成 Proton 前缀，请按上方 Linux 安装步骤填写 Steam 启动选项。

**Linux 下启动时卡在加载画面或黑屏？**
确认 `BepInEx/BluePrinceJP/ZenKurenaido-Regular.ttf` 不存在且同目录有后缀为 `.linux-disabled` 的文件。关闭游戏后重新运行 `./apply.sh` 即可恢复这项 Linux 专用处理；不要把被禁用的字体改回原名。日志停在 `ZenKurenaido-Regular` 的 `Pre-populated` 行就是遇到了这个问题。

**提示「游戏文件和补丁对不上」？**
游戏更新过。贴图/场景/视频补丁需要重新生成。

**提示「请先关闭游戏」？**
游戏还在运行，关掉后再试。

---

## 🗂️ 目录结构

```
apply.bat / restore.bat     Windows 一键安装 / 还原
apply.ps1 / restore.ps1     Windows 实际执行的脚本（common.ps1 为共用函数）
apply.sh / restore.sh       Linux 一键安装 / 还原
common.py                   Linux 实际执行的脚本（由 .sh 调用，需要 Python 3.8+）
manifest.json               补丁清单（文件、位置、长度、SHA-256；level2 为整文件替换）
data/*.bin                  补丁数据（只在 Releases 的 zip 里）：tex_* 贴图、assets_* 资源、level2_* 场景、video_* 视频
game_files/                 文字汉化：BepInEx、插件、翻译表、字体
screenshots/                README 用的截图（不在 zip 里）
source/                     源码与工具：翻译表构建（tools/fix_tsv.py + v6_fixes.py + v8_fixes.py + v14_book_layout.py）、
                            场景/贴图补丁、回归测试（tests/，T01–T29）、视频字幕脚本（video/）、
                            修复插件源码（plugins/logic_read_fix、plugins/display_fix、plugins/toggle_fix）、文档（docs/）
```

---

## 🙏 致谢

- 加载插件：BluePrinceJP（日文汉化作者）
- 框架：BepInEx
- 字体：Noto Sans CJK SC / Noto Serif CJK SC（SIL Open Font License 1.1）
- 游戏《Blue Prince》版权归 Dogubomb 与 Raw Fury 所有
