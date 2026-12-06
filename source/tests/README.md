# 回归测试（tests/）

每次改完翻译表、场景、贴图或插件 DLL、**部署之前**跑一遍：

    python tests/bp_regression_tests.py            # 检查游戏目录里的全部产物
    python tests/bp_regression_tests.py <某个tsv>   # 检查一个还没部署的新翻译表

有任何 FAIL 就不要部署；完整报告在 `tests/report.md`。场景改动后先重跑 `python tests/scan_scene_meta.py` 更新 `scene_texts.json`。

| 编号 | 拦截的 bug（用户实际报过的） | 级别 |
|---|---|---|
| T01 | `<alpha=#00>` 没有闭合标签，后文整段隐身（探测铲、结算标签） | FAIL |
| T02 | `<pos=..em>`：插件缩小中文字号，em 位置偏短（零钱包、营地、图书馆） | FAIL |
| T02b | `<space>`/`<voffset>` 用 em（同上，需复查） | WARN |
| T03 | 同一行 `<pos>` 重复或倒退 | FAIL |
| T04 | 多余闭合标签（残留 `</size>`，实验室信件） | FAIL |
| T05 | 被插件 skippedProtected 正则吞掉的条目（SET OF GEMS、SPREAD GOLD） | FAIL |
| T06 | 原文含 `\r`、表里只有去掉 `\r` 的版本（放大镜说明、工头日志） | FAIL |
| T07 | 负行距组件里中文行距塌陷（实验室信件、剪贴簿下划线） | FAIL |
| T08 | NotoSansJP 缺字（方块） | FAIL |
| T09 | 靠 `\n` 定位的标签行结构被改（结算画面错位） | FAIL |
| T10 | 行尾透明锚点用全角“。”（居中行撑宽、图标偏） | FAIL |
| T11 | 三处部署的翻译表不一致 | FAIL |
| T12 | 游戏里显示过却没翻的文字（读插件日志 `FONTTRACE`，v5 起升级为 FAIL；白名单每条均在 `allow.json` `T12_reasons` 注明理由） | FAIL |
| T13 | 译文尾随空格或 `<nobr>` 在原文/译文之间不一致 | WARN |
| T14 | 键规范化或 `\r` 切分导致插件查不到译文（A6 霍利山右页及全场景 180 个 `\r` TMP 同类 bug） | FAIL |
| T15 | 译文水平宽度超界或与相邻元素重叠（B1 北极星、B2 27 条借阅卡日期、B5 `[R]` 图标行纵横对齐与紧贴） | FAIL |
| T16 | 纵向重叠或跨行挤压（B4 多字号 `<line-height>` 碰撞含 10 处同类标题、B2 `M. Lowry` 大字号压行、B3 书名压红花纹） | FAIL |
| T17 | 贴图文字清查与部署一致性（`tests/texture_text_inventory.json`，覆盖全量 1,642 张 Texture2D 中含文字的 1,213 张，含 A1 收发室、24 张遗漏房间卡、A8 观光地图、地铁图、家谱；`pending` 或 MD5 不符即 FAIL） | FAIL |
| T18 | 玩家需手打的英文密码/密钥词条不得丢失英文原词（`tests/input_words.json`，D1 `SWANSONG` 等） | FAIL |
| T19 | `BluePrinceJP.dll` 必须为修复 C1 切换残影 bug 的补丁版本，且原版备份 `.orig` 存在、游戏目录与私有包 MD5 一致（`tests/dll_expected.json`） | FAIL |
| T20 | 历史案例库回归校验（`tests/cases.json`：登记旧文档《有问题.docx》27 张 + 新文档《有问题 1.docx》18 项 + 第 10 节 v5.2 21 项 + 第 11 节乐谱 2 项共 68 项，任何案例退回即 FAIL） | FAIL |
| T21 | 第 8.3 节全表质量门禁（34,056 条全量校验：核心专有名词术语一致、非小数字完整一致、非双语谜题行无残留长英文） | FAIL |
| T22 | 第 8.5 节全量文本审计门禁（`audit/s1_tmp.json`–`s6_runtime.json` 全部 `pending == 0`） | FAIL |
| T23 | 第 10.1/11.1 节白名单防作弊封闭枚举与高风险审批门禁（严格限制 `ALLOWED_WHITELIST_ENUM`、严禁 `dropcap`/`split_*`、`numbers_or_symbols` 严格 `< 3` 字母、`inactive_dev_or_protected` 严格 `m_IsActive == 0`、所有活跃 `UI Documents/` & `Popups/` `>= 2` 英文词白名单必须登记在 `tests/allow_approved.json` 且任何 `rejected_*` 状态立即 FAIL） | FAIL |
| T24 | 第 10.2/11.2 节 A2 寄存凭证 Claim Ticket 完整运行时克隆与 `.bak` 网格完整门禁（校验 3 处 `BluePrinceJP.dll` MD5 与运行时材质+网格/UV2 克隆符号、3 处 `claimticket_zh.png` MD5、`sharedassets2.assets` `Claim Ticket` 顶点缓冲严格等于 `.bak` 原样、以及 3D 预览对比图） | FAIL |

## 配套数据与共享模块
- `text_match.py`：共享判定与封闭枚举模块，由 `bp_regression_tests.py`（`T12`、`T23`）与 `tools/audit_all_text.py`（`S1`–`S6`）共同导入，保证 `S6 pending == T12 FAIL` 且白名单严格落入封闭枚举。
- `allow.json`：仅放人工核对过、确认无害的例外；`T12_reasons` / `T14_reasons` 为每条注明理由。
- `allow_approved.json`：第 10.1/11.1 节高风险白名单审批清册（Claude 已批准的 43 条活跃 `UI Documents/` `>= 2` 英文词白名单条目，供 `T23` 强制校验；任何 `rejected_*` 状态自动 FAIL）。
- `cases.json`：68 项历史、v5、第 10 节及第 11 节案例库（供 `T20` 逐条校验）。
- `input_words.json`：玩家手打英文口令/密钥清单（供 `T18` 校验）。
- `texture_text_inventory.json`：全量 Texture2D 文字清查清单与预期 MD5（供 `T17` 校验）。
- `dll_expected.json`：`BluePrinceJP.dll` 原版与 v5.3 补丁版（C1 + A2 运行时材质与网格/UV2 克隆）MD5、`claimticket_zh.png` MD5、以及 `sharedassets2.assets` `Claim Ticket` 原始 `.bak` 顶点缓冲预期 MD5（供 `T19`、`T24` 校验）。

新发现一类 bug 时：先在这里加测试、在 `cases.json` 登记案例、确认未修版本稳定 FAIL，再去修。

## 已知问题状态（v5 / v5.3 已解决）

| 编号 | 现象 | 原因 | 解决方案 | 状态 |
|---|---|---|---|---|
| K01 | 按 Ctrl 中英切换后，之前已消失的提示（如“你似乎撬不开这扇门的锁。”）重新出现并一直挂在屏幕底部 | `TmpTextSetTextPatch::Postfix` 在空文本时直接 return 未移除缓存，`ApplySwaps()` 切换时盲目把旧缓存写回已清空/失活的 `TEXT POP UP` | 用可复现 Cecil 补丁工具 `tools/patch_dll/` 修改 `BluePrinceJP.Plugin::ApplySwaps()`：跳过并移除当前已清空、已被游戏改写或已失活的 TMP（v5.3 合并 A2 运行时克隆后 MD5 `998d67f0d6c31d4368ca675a79de4635`，`T19` / `T24` 守门） | **已修复（待实机重启游戏最终确认）** |
| K02 | 网络密码 `SWANSONG` 被翻成中文，终端只能输入英文 | tsv 把 `SWANSONG` 翻成了纯中文「绝唱」 | 在 `fix_tsv.py` 中改为保留英文原词的双语形式（如 `SWANSONG（绝唱）`），由 `T18` + `input_words.json` 守门 | **已修复** |
| K03 | 剪贴簿寄存凭证 3D 网格上的 `008 CLAIM CHECK` 复用全游戏共享图集 `Hatches_Atlas`（无法直接改共享贴图） | `Claim Ticket.asset` UV2 采样全游戏共享 `Hatches_Atlas` 上的 `CLAIM CHECK` 图块 | 第 10.2/11.2 节完整运行时方案：`sharedassets2.assets` 网格保持 `.bak` 原样；`tools/fix_claimticket.py` 生成外置 `BepInEx/BluePrinceJP/textures/claimticket_zh.png`；`tools/patch_dll/` 注入 `BluePrinceJP.ClaimTicketPatch` 仅对 `claimticket` 运行时克隆独立 `Material`（替换 `_HashesTex`）与独立 `Mesh`（仅重映射 `CLAIM CHECK` UV2，完整保留 `008` 与两行细小印刷装饰字）；PNG 或 DLL 任一缺失均 100% 完整回退原版效果，`T24` 守门 | **v5.3 已修复（3D 渲染预览已核验，待实机确认）** |
