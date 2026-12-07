# 蓝途王子（Blue Prince）简体中文汉化 · 完整包

> 如有问题，请进Q群：1125913560

> 如果这个汉化帮到了你，欢迎来爱发电请我喝杯奶茶https://afdian.com/a/IrisVess

> 包内的贴图、场景数据和过场视频由游戏原版素材修改而来。

> 🚧 **这一版仍存在部分文字错位、图标重叠、个别文本未翻译等问题，后续版本会陆续修复。**

## 🖼️ 截图

| | |
| --- | --- |
| ![主菜单](screenshots/01_主菜单.jpg) | ![开场来信](screenshots/02_开场来信.jpg) |
| ![抽选房间](screenshots/03_抽选房间.jpg) | ![会客厅信件](screenshots/04_会客厅信件.jpg) |

---

## 📦 包含内容

| 部分 | 说明 |
| --- | --- |
| 📝 文字汉化 | BepInEx + BluePrinceJP 插件（原版）+ 中文翻译表 + 中文字体，覆盖菜单、物品、信件、终端、谜题说明等文本；图标留位、行距、换行按中文重排 |
| 🔁 Ctrl 切换修复 | `BluePrinceToggleFix` 插件：按左 Ctrl 中英切换后，不再残留已经消失的旧提示 |
| 🃏 贴图 | 房间卡片、抽选卡、地图、家谱等 1200 多张贴图上的文字换成中文 |
| 🏷️ 场景标题 | 你发现了 / 你购买了 / 你组装了 / 你挖到了等物品标题与场景内文字 |
| 🎬 过场视频 | 片头（旁白字幕、书桌段落）、算命机阿尔扎拉第 1–4 段字幕为中文，保持原版字体风格与淡入淡出 |

适用版本：**2026-11-20 的 Steam 版**。游戏更新后，安装脚本会自动检测到并停止，需要重新生成补丁。
当前版本：**v6（2026-12-06）**。

---

## 🚀 安装

1. 打开右侧 **Releases** → 最新版本 → 在 **Assets** 里下载 zip。
2. 解压到任意位置（不需要放进游戏目录）。
3. **关闭游戏**，双击 `apply.bat`。
4. 看到绿色的「全部完成」即可启动游戏。

脚本会自动从 Steam 库里找到游戏目录，找不到时会让你手动输入。
**第一次启动会比平时慢一两分钟**（BepInEx 在生成文件），之后就正常了。

> 仓库本身不含补丁数据 `data/*.bin`（体积太大），只在 Releases 的 zip 里。

---

## ↩️ 还原

- **贴图、场景和视频恢复英文**：关闭游戏，双击 `restore.bat`（需要保留安装时生成的 `backup` 文件夹）。
- **文字临时看英文原文**：游戏里按 **左 Ctrl**。部分英文字谜依赖原文，卡住时可以切换查看。
- **彻底恢复原版**：Steam 里右键游戏 → 属性 → 已安装文件 → **验证游戏文件完整性**，再删除游戏目录里的 `BepInEx`、`dotnet`、`winhttp.dll`、`doorstop_config.ini`。

---

## 🛡️ 安装脚本的安全检查

- 补丁数据逐个校验 SHA-256，下载不完整会直接停止。
- 游戏文件必须是原版（或已经是汉化版）才会写入；对不上就**什么都不改**。
- 写入前把会被覆盖的原始数据备份到 `backup`（`level2` 整个文件备份），写入后再校验一遍。

---

## ❓ 常见问题

**还是英文？**
确认游戏目录里有 `winhttp.dll` 和 `BepInEx` 文件夹，`BepInEx/LogOutput.log` 在启动后会更新。从 Steam 启动没效果时，试试直接双击 `BLUE PRINCE.exe`。

**提示「游戏文件和补丁对不上」？**
游戏更新过。贴图/场景/视频补丁需要重新生成。

**提示「请先关闭游戏」？**
游戏还在运行，关掉后再试。

---

## 🗂️ 目录结构

```
apply.bat / restore.bat     一键安装 / 还原
apply.ps1 / restore.ps1     实际执行的脚本（common.ps1 为共用函数）
manifest.json               补丁清单（文件、位置、长度、SHA-256；level2 为整文件替换）
data/*.bin                  补丁数据（只在 Releases 的 zip 里）：tex_* 贴图、assets_* 资源、level2_* 场景、video_* 视频
game_files/                 文字汉化：BepInEx、插件、翻译表、字体
screenshots/                README 用的截图（不在 zip 里）
source/                     源码与工具：翻译表构建（tools/fix_tsv.py + v6_fixes.py）、场景补丁、贴图、
                            回归测试（tests/）、视频字幕脚本（video/）、ToggleFix 插件源码（plugins/）、文档（docs/）
```

---

## 🙏 致谢

- 加载插件：BluePrinceJP（日文汉化作者）
- 框架：BepInEx
- 字体：Noto Sans CJK SC / Noto Serif CJK SC（SIL Open Font License 1.1）
- 游戏《Blue Prince》版权归 Dogubomb 与 Raw Fury 所有
