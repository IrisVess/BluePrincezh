// BluePrinceDisplayFix — 纯展示文档运行时精准修复插件（与逻辑读文本修复 BluePrinceLogicReadFix.dll 彻底解耦）
// 职责边界：不修改 BluePrinceJP.dll、不干预任何 PlayMaker 游戏逻辑、100% 兼容中英热切换（写入 BluePrinceJP.Plugin.Swaps）；
// 任何异常可单独删除本 DLL 回退，不影响游戏功能性逻辑修复。
// 热路径性能设计：
//   1. OnEnable / ApplyTranslation 入口第一行即用静态 HashSet<string> CandidateNames 对 go.name 做 O(1) 预筛；
//      非特判对象（>98% TMP）立即返回，0 次 parent 遍历、0 次 IL2CPP .text 封送；
//   2. 命中候选名后，仍先校验 parent.name / 祖先对象名，最后一步才按需读取 instance.text；
//   3. 异常统一限次记入 BepInEx Error 日志（绝不静默吞异常）。
using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using BepInEx;
using BepInEx.Logging;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;
using TMPro;
using UnityEngine;
using UnityEngine.Rendering;

namespace BluePrinceDisplayFix
{
    [BepInPlugin("com.blueprincezh.displayfix", "BluePrinceDisplayFix", "1.1.9")]
    [BepInDependency("com.blueprincejp.plugin", BepInDependency.DependencyFlags.SoftDependency)]
    public class Plugin : BasePlugin
    {
        internal static ManualLogSource L;
        internal static Type SwapType;
        internal static FieldInfo SwapsField, FComp, FOrig, FJa, FOrigFont, FOrigMat, FJaFont;
        internal static FieldInfo ShowOriginalField, JaFontField;
        internal static MethodInfo SetInPatchMethod;
        internal static bool SwapsIsStatic;

        public override void Load()
        {
            L = Log;
            try
            {
                Type pluginType = null;
                foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
                {
                    if (string.Equals(asm.GetName().Name, "BluePrinceJP", StringComparison.Ordinal))
                    {
                        pluginType = asm.GetType("BluePrinceJP.Plugin", false);
                        break;
                    }
                }
                if (pluginType == null) pluginType = AccessTools.TypeByName("BluePrinceJP.Plugin");
                if (pluginType == null)
                {
                    L.LogWarning("[DisplayFix] BluePrinceJP.Plugin not found; fix inactive");
                    return;
                }

                var swapType = pluginType.GetNestedType("TextSwap", BindingFlags.Public | BindingFlags.NonPublic);
                if (swapType == null)
                {
                    L.LogWarning("[DisplayFix] TextSwap not found; fix inactive");
                    return;
                }

                const BindingFlags IF = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance;
                SwapType = swapType;
                FComp = swapType.GetField("comp", IF);
                FOrig = swapType.GetField("orig", IF);
                FJa = swapType.GetField("ja", IF);
                FOrigFont = swapType.GetField("origFont", IF);
                FOrigMat = swapType.GetField("origMat", IF);
                FJaFont = swapType.GetField("jaFont", IF);
                if (FOrig == null || FJa == null)
                {
                    L.LogWarning("[DisplayFix] TextSwap orig/ja fields not found; fix inactive");
                    return;
                }

                const BindingFlags SF_ALL = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static;
                ShowOriginalField = pluginType.GetField("ShowOriginal", SF_ALL);
                JaFontField = pluginType.GetField("JaFont", SF_ALL);

                const BindingFlags SF = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static | BindingFlags.Instance;
                foreach (var f in pluginType.GetFields(SF))
                {
                    var t = f.FieldType;
                    if (!t.IsGenericType || !typeof(IDictionary).IsAssignableFrom(t)) continue;
                    var args = t.GetGenericArguments();
                    if (args.Length == 2 && args[0] == typeof(int) && args[1] == swapType)
                    {
                        SwapsField = f;
                        SwapsIsStatic = f.IsStatic;
                        break;
                    }
                }
                if (SwapsField == null || !SwapsIsStatic)
                {
                    L.LogWarning("[DisplayFix] static Dictionary<int, TextSwap> Swaps not found; fix inactive");
                    return;
                }

                var bpAsm = pluginType.Assembly;
                var setTextPatchType = bpAsm.GetType("BluePrinceJP.TmpTextSetTextPatch", false);
                if (setTextPatchType == null)
                {
                    L.LogWarning("[DisplayFix] TmpTextSetTextPatch not found; fix inactive");
                    return;
                }

                SetInPatchMethod = setTextPatchType.GetMethod("SetInPatch", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                var mApply = setTextPatchType.GetMethod("ApplyTranslation", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                if (SetInPatchMethod == null || mApply == null)
                {
                    L.LogWarning("[DisplayFix] SetInPatch / ApplyTranslation not found; fix inactive");
                    return;
                }

                var harmony = new Harmony("com.blueprincezh.displayfix");
                var applyPost = new HarmonyMethod(typeof(DisplayPatches).GetMethod(nameof(DisplayPatches.ApplyTranslation_Postfix), BindingFlags.Static | BindingFlags.Public));
                harmony.Patch(mApply, postfix: applyPost);

                // 低优先级 OnEnable Postfix（排在 BluePrinceJP 之后），捕获未经过 SetText 的静态涂黑条/首字下沉等对象
                var onEnPost = new HarmonyMethod(typeof(DisplayPatches).GetMethod(nameof(DisplayPatches.OnEnable_Postfix), BindingFlags.Static | BindingFlags.Public))
                {
                    priority = Priority.Low
                };
                bool tmpEn = false, uguiEn = false;
                var mTmpEn = AccessTools.Method(typeof(TextMeshPro), "OnEnable");
                var mUguiEn = AccessTools.Method(typeof(TextMeshProUGUI), "OnEnable");
                if (mTmpEn != null) { harmony.Patch(mTmpEn, postfix: onEnPost); tmpEn = true; }
                if (mUguiEn != null) { harmony.Patch(mUguiEn, postfix: onEnPost); uguiEn = true; }

                // Hook BluePrinceJP.Plugin.ApplySwaps Postfix，使左 Ctrl 切中英文时同步显隐 3D 运行时覆盖层（泵房铭牌 / 元素周期表标题）
                bool swapsHooked = false;
                var mApplySwaps = AccessTools.Method(pluginType, "ApplySwaps");
                if (mApplySwaps != null)
                {
                    var swPost = new HarmonyMethod(typeof(DisplayPatches).GetMethod(nameof(DisplayPatches.ApplySwaps_Postfix), BindingFlags.Static | BindingFlags.Public));
                    harmony.Patch(mApplySwaps, postfix: swPost);
                    swapsHooked = true;
                }

                L.LogInfo($"[DisplayFix] loaded v1.1.3 (candidates={DisplayPatches.CandidateNames.Count}, tmpOnEnable={tmpEn}, uguiOnEnable={uguiEn}, applySwapsHook={swapsHooked})");
            }
            catch (Exception e)
            {
                L.LogError("[DisplayFix] init failed, fix inactive: " + e);
            }
        }
    }

    public static class DisplayPatches
    {
        // =========================================================================
        // 热路径 O(1) 预筛白名单：覆盖全部 11 类展示修复目标的精确 GameObject 名称。
        // 任何不在此集合中的 TMP 在入口首行即返回，0 次 parent 访问、0 次 .text 封送！
        // =========================================================================
        static readonly Dictionary<string, string> DiaryRoomZh = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            { "Guest Bedroom", "客房<space=0.82em><color=#00000000>.</color>" },
            { "Servants Quarters", "仆人房<space=0.85em><color=#00000000>.</color>" },
            { "Master Bedroom", "主卧室<space=0.92em><color=#00000000>.</color>" },
        };

        internal static readonly HashSet<string> CandidateNames = new HashSet<string>(StringComparer.Ordinal)
        {
            // 15. 共用键按文档单独改写
            "Room Name", "text", "Text (2)",
            // 16. 整体上下挪位（v1.1.7）：顶部对齐的单行/首行 <voffset> 会被 TMP 抵消，只能动物体
            "TEXT", "Title",
            // 1. 神龛确认按钮
            "CONFIRM",
            // 2. 收发室装箱单保护词
            "Item 1", "Item 2", "Item 3",
            // 3. 《抽选策略 Vol.4》保护词 GEMS
            "ITEM TITLE (1)",
            // 4. 《大厅分隔卡》动态日期
            "Drafting Note Date New",
            // 5. 图书馆借阅卡动态日期（全场景枚举完毕）
            "DATE 1", "Date 1", "Date 1 (1)", "Date 2", "Date 3", "Date 4", "Date 5", "Date 6", "Date 6 (1)",
            "Simon Date 1", "Simon Date 1 (1)", "Simon Date 1 (2)",
            // 6. 《勒索信》剪报拼贴英文还原
            "Text", "Text (1)",
            // 7-11. 《奥林迪亚史》二版涂黑条/正文、《遗嘱 P3》黑点、《黑桥》大号 M、《地契》to、《新线索草稿》HE
            "censorship",
            "Text (2)", "Text (3)", "Text (4)", "Text (5)", "Text (6)", "Text (7)", "Text (8)", "Text (9)",
            "Text (10)", "Text (11)", "Text (11)_1", "Text (12)", "Text (13)", "Text (14)", "Text (14)_1",
            "Text (15)", "Text (16)", "Text (17)", "Text (18)", "Text (19)", "Text (20)", "Text (21)",
            "Text (22)", "Text (24)", "Text (25)", "Text (26)", "Text (27)", "Text (28)",
            // 13. 《房屋网格草图》(House Grid Sketch - doc) 45 room 后的手写 's' (id=316357)
            "TITLE_8",
            // 14. 泵房 8 块 3D 水位/水箱铭牌运行时覆盖触发器（仅存在于 Pump Room 内）
            "RESERVE TANK text", "Text Letter (12)",
            // 15. 元素周期表标题 3D 运行时覆盖触发器（UI 文档与 Laboratory 墙面实物共用）
            "H Row Elements", "NUMBERS 3",
        };

        static readonly HashSet<string> CheckoutDateNames = new HashSet<string>(StringComparer.Ordinal)
        {
            "DATE 1", "Date 1", "Date 1 (1)", "Date 2", "Date 3", "Date 4", "Date 5", "Date 6", "Date 6 (1)",
            "Simon Date 1", "Simon Date 1 (1)", "Simon Date 1 (2)",
        };

        static readonly Dictionary<string, string> ProtectedDisplayWords = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
        {
            { "Gems", "宝石" },
            { "Gem", "宝石" },
            { "Keys", "钥匙" },
            { "Key", "钥匙" },
            { "Coins", "硬币" },
            { "Coin", "硬币" },
            { "Bananas", "香蕉" },
        };

        static readonly Dictionary<string, int> MonthMap = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase)
        {
            { "Jan", 1 }, { "Feb", 2 }, { "Mar", 3 }, { "Apr", 4 },
            { "May", 5 }, { "Jun", 6 }, { "Jul", 7 }, { "Aug", 8 },
            { "Sep", 9 }, { "Oct", 10 }, { "Nov", 11 }, { "Dec", 12 },
        };

        static readonly Dictionary<string, string> WeekdayMap = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
        {
            { "MON", "周一" }, { "TUE", "周二" }, { "WED", "周三" }, { "THU", "周四" },
            { "FRI", "周五" }, { "SAT", "周六" }, { "SUN", "周日" },
        };

        // 非空透明占位符（与 v20_fixes.py HIDE 一致）：
        // 绝不使用空串 ""，否则 BluePrinceToggleFix 在左 Ctrl 切换时会把空文本条目判定为 State.Empty 并从 Swaps 移除，导致无法恢复英文原版！
        const string HIDE = "<color=#00000000>.</color>";

        // 《奥林迪亚史》第二版（HISTORY OF ORINDIA - doc）内联涂黑精准译文（严格不触及 first edition；词根已统一「埃拉贾」）
        // v1.1.0: TMP <mark> 本身为半透明，必须将涂黑段内文字设为全透明 <color=#00000000> 防止透过黑条读出原字
        const string M0 = "<mark=#000000FF><color=#00000000>";
        const string M1 = "</color></mark>";

        // 泵房 8 块 3D Hatches_Atlas 铭牌译名表（与 game_ja.tsv 严格一致：RESERVOIR=蓄水池；
        // TANK 1 PANEL 经 Mesh UV2 实测原文为 TANK 1 DRAIN，TANK 2 PANEL 原文为 TANK 1 FILL）
        static readonly (string goName, string zh, bool isTank)[] PumpPanelSpecs = new[]
        {
            ("Well Panel",       "喷泉",         false),
            ("Reservoir Panel",  "蓄水池",       false),
            ("Aquarium Panel",   "水族馆",       false),
            ("Kitchen Panel",    "厨房",         false),
            ("Greenhouse Panel", "温室",         false),
            ("Pool Panel",       "泳池",         false),
            ("TANK 1 PANEL",     "1号水箱 排水",  true),
            ("TANK 2 PANEL",     "1号水箱 注水",  true),
        };

        const string OverlayChildName = "BPZH_Overlay";
        static readonly List<GameObject> ActiveOverlays = new List<GameObject>();

        static readonly Dictionary<string, string> OrindiaRedacted = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            {
                "2/Text (2)",
                "<size=100%>" + M0 + "<b><size=3.4>奥林迪亚</size></b>曾是" + M1 + "东方水域诸王国的统称。"
                + M0 + "虽然如今政坛" + M1 + "已不再" + M0 + "使用这个名称，" + M1 + "普通百姓也"
                + M0 + "大多不知道它，但在那些来自它曾经涵盖的土地的人们心中，对它的记忆依然闪烁不熄。许多" + M1
                + "老一辈人" + M0 + "在私下的小圈子里，仍以奥林迪亚人自称。" + M1
                + "\n\n\n"
                + M0 + "然而，" + M1 + "我们" + M0 + "决不" + M1 + "能"
                + M0 + "让历史的火焰在窃窃私语中黯淡、湮没，也决不能" + M1 + "任由我们的领袖命令我们抛弃"
                + M0 + "自己土地的名字。我们必须让" + M1 + "往昔" + M0 + "的余烬继续燃烧，并为后世子孙将其保存下去。" + M1 + "\n"
            },
            {
                "3/Text (4)",
                M0 + "奥林达城堡" + M1
            },
            {
                "3/Text (5)",
                "<size=100%>大多数史学家把第一个纪元——通常称为<i>阿杰拉</i>——的开端定在" + M0 + "奥林迪亚" + M1
                + "第一位国王登基之时。他的名字<b>奥里斯</b>后来被用来命名他加冕时所在的那座新兴城镇。"
                + "奥里斯加冕之前是一位声名显赫、家财万贯的商人领主，他在该地区的影响力使他成为统一周边诸省的理想人选。"
                + "\n\n遗憾的是，历史并不总是坦诚相告，那些逝去岁月留存下来的记录，大多仅限于贸易协议和销售收据。\n"
            },
            {
                "3/Text (6)",
                "<size=100%><line-height=110%>尽管如此，我们仍可以从这些账册中推断出奥里斯只有一个目标：扩张。"
                + "领土从奥里斯的中心向外蔓延，到第一个世纪末，"
                + M0 + "从奥里斯一直到西岸，每一座村落和客栈、每一条大道上都能看到奥林迪亚的黑色旗帜在飘扬。一个" + M1
                + "新的王国诞生了。"
            },
            {
                "4/Text (6)",
                "<size=100%>正是" + M0 + "奥林迪亚" + M1 + "的第四位国王把这片辽阔的疆域一分为三，三个王国分给他的三个孩子。"
                + "\n\n他把曾祖父的田野与山脉——王国的中部行省与命脉之源——赐给了长子。长子接受了这份馈赠，"
                + M0 + "并以天使般的王室典范奥林达之名，将他的新王国命名为<b><size=3>奥林达艾瑞斯</size></b>。" + M1
                + "\n\n他把<b><size=3>阿奇艾瑞斯</size></b>" + M0 + "王国" + M1 + "赐给了幼子，那是北方风暴之地，一片荒蛮未驯的\n\n"
            },
            {
                "4/Text (7)",
                "<size=100%>广袤土地，那片土地当时虽不如长子的封地发达，却要辽阔得多。"
                + "\n\n而对他排行第二的孩子、他唯一的女儿，他赠予了南方的<b><size=3>埃拉贾</size></b>——"
                + M0 + "祖先的神秘王国，" + M1 + "一片浸润在传统、" + M0 + "魔法与古语诗歌之中的土地。" + M1
            },
            {
                "5/Text (8)",
                "<size=100%><line-height=110%>随着第二纪元接近尾声，三个主权王国迎来了一段非凡的进步与繁荣时期。"
                + "这三个各具特色的地区分别由互为手足的君主统治，它们欣欣向荣，开发着各自土地上丰富的资源，并形成了独特的性格与文化，彼此迥然不同。"
                + "\n\n\n尽管存在这些差异，这几位手足君主终其一生都保持着友好的关系，并以在贸易和交通事务上的合作而闻名。"
                + "他们的后代继承了这一传统，而第三纪元的标志，便是" + M0 + "修建了" + M1
            },
            {
                "5/Text (7)",
                "<size=100%><line-height=115%>"
                + M0 + "一张庞大的\n铁路网，它纵横\n贯穿全境，\n将<b>阿奇艾瑞斯</b>\n北方的群山\n与<b>埃拉贾</b>的\n南部海岸紧紧\n相连。这一\n发展大大促进了" + M1
                + "\n三个王国之间的\n往来与贸易，\n进一步巩固了\n彼此的纽带，\n为一个繁荣光明的未来\n奠定了基础"
                + M0 + "——然而正如读者们很快就会看到的，这个承诺不幸未能兑现。" + M1
            },
            {
                "6/Text (10)",
                "<size=100%><line-height=110%>随着" + M0 + "奥林达艾瑞斯" + M1
                + "王国进入第四纪元，一位与众不同的统治者执掌了大权。<b>德西莱三世</b>是一位"
                + M0 + "倾听所有臣民声音的国王，从最有权势的谋臣到最卑微的平民，他都一视同仁。" + M1
                + "\n\n人们常常看到这位国王" + M0 + "出现在百姓之中，与他们一起吃" + M1 + "喝、" + M0 + "交谈" + M1
                + "——这一幕让贵族和朝臣大为震惊，也让平民百姓"
                + M0 + "难以置信：他们这些农民竟然有一天能与君王共进晚餐。" + M1
            },
            {
                "6/Text (11)",
                "<size=100%><line-height=110%>德西莱素有“" + M0 + "人民" + M1 + "之王”的美誉，"
                + M0 + "因此没有人感到意外，" + M1 + "当他决定" + M0 + "把都城从与世隔绝的雷丁顿群山迁到众目睽睽之下的" + M1
                + "奥里斯、把城堡和宫廷抛在身后时。百姓们对"
                + M0 + "这一决定欣喜若狂，整座城市张开双臂、大张旗鼓地迎接他们的国王。然而，并非所有人都" + M1
                + "这么容易被打动。有些人认为国王的举止有失身份，并对他"
                + M0 + "如此轻易地被平民百姓的眼泪" + M1 + "和故事所左右感到担忧。"
                + "\n\n这些" + M0 + "异议" + M1 + "之声播下了" + M0 + "不满" + M1 + "的种子，在"
                + M0 + "芬恩——或者按照别人吩咐我的说法，在" + M1 + "芬恩大城" + M0 + "贵族们的草坪与花园中" + M1 + "生根发芽。"
            },
            {
                "8/Text (12)",
                "<size=100%><line-height=110%>德西莱三世驾崩后，第四纪元戛然而止。所幸国王离世之时"
                + M0 + "年事已高、寿终正寝，在奥里斯被他的子民环绕着，远离西部城市芬恩日益加剧的动荡。" + M1
                + "\n\n就在第二天，即 10 月 6 日，" + M0 + "自封的" + M1 + "芬恩王子利尔森宣布自己才是真正的君主。"
                + "这一宣言得到了" + M0 + "数量惊人的" + M1 + "支持者的拥护，原因在于德西莱四世虽继承了"
                + M0 + "父亲的好名声，却几乎没有继承" + M1 + "他的美德。"
                + "\n\n眼看内战已无可避免，王国的各军团火速撤离"
            },
            {
                "10/Text (15)",
                "<size=100%><line-height=110%>如今，由“三子”继承的诸王国——<b>芬恩艾瑞斯</b>、<b>阿奇艾瑞斯</b>和<b>埃拉贾</b>——再次作为盟友团结在一起。"
                + "尽管我们各族人民之间的距离越来越远，我们与这片土地的联系却一如既往地牢固。"
                + "横跨我们各王国的云杉与白桦时刻提醒着我们：我们拥有共同的过去。"
                + M0 + "随着这些树木不断生长，我们对共同未来的希望也在不断增长。在那样的未来里，定义我们的不是我们所举旗帜的颜色，而是将我们联系在一起的东西——一片我们每个人都称之为家园的土地。" + M1
            },
            {
                "10/Text (16)",
                "<size=100%><line-height=110%>因为尽管有着这一切，这仍是一片历史丰厚的土地，一片充满神话与奇迹的土地，一片孕育出世上前所未有之伟大帝国的土地，我们父辈、母辈与子孙的土地。"
                + "\n\n" + M0 + "毕竟，经历了这一切之后，这片土地……" + M1
            },
            {
                "11/Text (14)",
                M0 + "……仍是奥林迪亚。" + M1
            },
        };

        static readonly HashSet<string> LoggedCategories = new HashSet<string>(StringComparer.Ordinal);
        static int ErrorLogCount;

        static void LogOnce(string cat, string msg)
        {
            if (LoggedCategories.Add(cat))
                Plugin.L.LogInfo("[DisplayFix] " + msg);
        }

        static void LogErrorLimited(string where, Exception ex)
        {
            if (ErrorLogCount < 10)
            {
                ErrorLogCount++;
                Plugin.L.LogError($"[DisplayFix] {where} error ({ErrorLogCount}/10): {ex.GetType().Name}: {ex.Message}");
            }
        }

        static bool TryParseCheckoutDate(string raw, out string formatted)
        {
            formatted = null;
            if (string.IsNullOrEmpty(raw)) return false;
            var parts = raw.Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
            if (parts.Length != 3) return false;
            if (!MonthMap.TryGetValue(parts[0], out int mo)) return false;
            if (!int.TryParse(parts[1], out int day) || day < 1 || day > 31) return false;
            string y = parts[2];
            if (y.Length != 3 || y[0] != '\'' || !char.IsDigit(y[1]) || !char.IsDigit(y[2])) return false;
            formatted = $"{y.Substring(1)}.{mo}.{day}";
            return true;
        }

        static bool TryParseDividerDate(string raw, out string formatted)
        {
            formatted = null;
            if (string.IsNullOrEmpty(raw)) return false;
            var parts = raw.Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
            if (parts.Length != 3) return false;
            if (!WeekdayMap.TryGetValue(parts[0], out string wk)) return false;
            if (!MonthMap.TryGetValue(parts[1], out int mo)) return false;
            if (!int.TryParse(parts[2], out int day) || day < 1 || day > 31) return false;
            formatted = $"{wk}<space=3.1em>{mo}月<space=3.1em>{day}日";   // 英文左对齐、SAT / NOV / 14 铺满整行（v1.1.6）
            return true;
        }

        static bool HasAncestorNamed(Transform t, string exactName, int maxDepth = 8)
        {
            var cur = t != null ? t.parent : null;
            for (int i = 0; i < maxDepth && cur != null; i++)
            {
                if (string.Equals(cur.name, exactName, StringComparison.Ordinal))
                    return true;
                cur = cur.parent;
            }
            return false;
        }

        static bool HasAncestorContaining(Transform t, string sub, int maxDepth = 6)
        {
            var cur = t != null ? t.parent : null;
            for (int i = 0; i < maxDepth && cur != null; i++)
            {
                if (cur.name.IndexOf(sub, StringComparison.OrdinalIgnoreCase) >= 0)
                    return true;
                cur = cur.parent;
            }
            return false;
        }

        static void ApplyCustomSwap(TMP_Text instance, string origFallback, string ja, bool useJaFont, string logCat, string logMsg)
        {
            var swaps = Plugin.SwapsField.GetValue(null) as IDictionary;
            if (swaps == null) return;

            var jaFont = useJaFont && Plugin.JaFontField != null ? Plugin.JaFontField.GetValue(null) as TMP_FontAsset : null;
            bool showOrig = Plugin.ShowOriginalField != null && (bool)Plugin.ShowOriginalField.GetValue(null);

            int id = instance.GetInstanceID();
            if (swaps.Contains(id))
            {
                object existing = swaps[id];
                if (existing != null)
                {
                    Plugin.FJa?.SetValue(existing, ja);
                    if (useJaFont && jaFont != null)
                        Plugin.FJaFont?.SetValue(existing, jaFont);
                }
            }
            else if (Plugin.SwapType != null)
            {
                object swap = Activator.CreateInstance(Plugin.SwapType);
                Plugin.FComp?.SetValue(swap, instance);
                Plugin.FOrig?.SetValue(swap, origFallback);
                Plugin.FJa?.SetValue(swap, ja);
                Plugin.FOrigFont?.SetValue(swap, instance.font);
                Plugin.FOrigMat?.SetValue(swap, instance.fontSharedMaterial);
                Plugin.FJaFont?.SetValue(swap, useJaFont ? (jaFont ?? instance.font) : instance.font);
                swaps[id] = swap;
            }

            if (showOrig) return;

            if (instance.text == ja && (!useJaFont || jaFont == null || instance.font == jaFont))
                return;

            Plugin.SetInPatchMethod.Invoke(null, new object[] { true });
            try
            {
                if (useJaFont && jaFont != null) instance.font = jaFont;
                instance.text = ja;
            }
            finally
            {
                Plugin.SetInPatchMethod.Invoke(null, new object[] { false });
            }

            if (logCat != null)
                LogOnce(logCat, logMsg);
        }

        // 注意：valueFromSetText 仅在 ApplyTranslation 路径提供；OnEnable 路径传 null，
        // 严格要求在确认 parent/ancestor 完全命中之后才按需封送读取 instance.text！
        static void ProcessDisplayFix(TMP_Text instance, string valueFromSetText)
        {
            if (instance == null) return;
            var go = instance.gameObject;
            if (go == null) return;

            // [热路径预筛 Stage 1] O(1) HashSet 查表，>98% TMP 在此直接退出，0 parent 遍历 / 0 .text 封送
            string nm = go.name;
            if (!CandidateNames.Contains(nm)) return;

            var tr = instance.transform;
            var parent = tr.parent;
            if (parent == null) return;
            string pName = parent.name;

            // 14'. 泵房铭牌：在任何泵房内 TMP（RESERVE TANK / 控制面板 / 示意图各 Text）启用时都尝试一次（v1.1.1）
            if (nm == "RESERVE TANK text" ||
                ((nm == "Text Letter (12)" || nm.StartsWith("Text (", StringComparison.Ordinal)) && HasAncestorContaining(tr, "Pump Room", 14)))
            {
                try { EnsurePumpRoomOverlays(tr); }
                catch (Exception ex) { LogErrorLimited("EnsurePumpRoomOverlays", ex); }
                if (nm == "RESERVE TANK text" || nm == "Text Letter (12)") return;
            }

            // 15. 共用翻译键按文档单独改写（v1.1.6）：同一英文在别处（房间名 UI / 草稿本）需要另一种排版
            if (nm == "Room Name" || nm == "text" || nm == "Text (2)")
            {
                string raw = (valueFromSetText ?? "").Trim();
                if (raw.Length == 0) raw = (instance.text ?? "").Trim();
                string ja = null;
                if (nm == "Room Name" && HasAncestorNamed(tr, "DIARY - doc", 6) && DiaryRoomZh.TryGetValue(raw, out string room))
                    ja = "<size=100%>" + room;                                       // 日记右页房名：组件右对齐，尾部留空把中文推到横线中间（v1.1.7）
                else if (nm == "text" && raw == "GARDENER'S LOGBOOK" && HasAncestorContaining(tr, "Logbook - doc", 6))
                    ja = "<size=160%>园丁日志";                                      // 英文两行大标题；房间/道具里同键仍是普通大小
                else if (nm == "Text (2)" && raw.StartsWith("He could not stand the sight,", StringComparison.Ordinal)
                         && HasAncestorNamed(tr, "RED PRINCE - doc", 6))
                    ja = "<size=90%><line-height=2.13em>他受不了看见\n一只金丝雀或乌鸦的模样。\n他受不了那片白，\n雪中天鹅的白。\n";  // 印刷版没有草稿里的图标，去掉对位空格
                if (ja != null)
                {
                    ApplyCustomSwap(instance, raw, ja, true, "shared_key_" + nm, $"{nm} \"{raw}\" -> per-document layout");
                    return;
                }
            }

            // 16. 中文显示时整体上下挪（单位 = 物体本地单位；3D TMP 的本地单位 = 字号单位 × 0.1，
            //     文档画面里 1 本地单位 ≈ 92px：v1.1.7 误按字号单位填了 10 倍）（v1.1.8）
            if (nm == "TEXT" && HasAncestorContaining(tr, "FOREMANS LOG", 4))
                RegisterShift(tr, 0.2f, "foreman");          // 工头日志：横线压住中文字底（行尾最贴）→ 上移约 18px（1.1.8 的 12px 行尾仍贴线）
            else if (nm == "Text" && pName == "PAPER" && HasAncestorNamed(tr, "THE DEED - DOC", 5) && tr.parent.Find("Text (1)") != null)
                RegisterShift(tr, 0.61f, "deed");            // 地契黑色大字：0.77 实测上移 85px（≈110px/单位）压到「地产」→ 0.61
            else if (nm == "Text (1)" && pName == "PAPER" && HasAncestorNamed(tr, "THE DEED - DOC", 5))
                RegisterShift(tr, 0.77f, "deed_ghost");      // 地契浅色底字：比黑字低约 85px → 上移到黑字背后（原文 DEED 叠在空心字上）
            else if (nm == "Title" && pName == "5" && HasAncestorNamed(tr, "MT HOLLY SCRAPBOOK - doc", 4))
                RegisterShift(tr, -0.49f, "scrapbook5");     // 剪贴簿第 5 页标题：「我造的」压在方框上沿 → 下移约 45px
            else if (nm == "Text" && pName == "Page 1" && HasAncestorNamed(tr, "conservatory Note - doc", 4))
            {
                string cur = (valueFromSetText ?? instance.text ?? "");
                if (cur.Contains("WEST WING ONLY") || cur.Contains("仅限西翼"))
                    RegisterShift(tr, -0.49f, "conservatory"); // 温室便条正文：比原文高约 45px，顶到标题
            }

            // 1. 神龛 CONFIRM 按钮中文隐身修复
            if (nm == "CONFIRM")
            {
                if (pName == "USE BUTTON")
                {
                    if (instance.fontStyle == FontStyles.Bold)
                        instance.fontStyle = FontStyles.Normal;
                    instance.ForceMeshUpdate(true, true);
                    LogOnce("shrine_confirm", $"Shrine CONFIRM refreshed (font={instance.font?.name})");
                }
                return;
            }

            // 2. 收发室装箱单保护词 (Item 1..3)
            if (nm == "Item 1" || nm == "Item 2" || nm == "Item 3")
            {
                if (!pName.StartsWith("PACKING SLIP", StringComparison.OrdinalIgnoreCase)) return;
                string raw = valueFromSetText ?? instance.text;
                if (string.IsNullOrEmpty(raw)) return;
                if (ProtectedDisplayWords.TryGetValue(raw.Trim(), out string zh))
                {
                    ApplyCustomSwap(instance, raw, "<size=80%>" + zh + "</size>", true, "packing_slip", $"PackingSlip fix: {pName}/{nm} \"{raw}\" -> \"{zh}\"");
                }
                return;
            }

            // 3. 《抽选策略 Vol.4》保护词 GEMS（压装饰横线，微调 <voffset=-0.8>）
            if (nm == "ITEM TITLE (1)")
            {
                if (pName == "Page 1" && HasAncestorNamed(tr, "DRAFTING STRATEGY VOL 4 - doc", 5))
                {
                    string raw = valueFromSetText ?? instance.text ?? "";
                    if (string.Equals(raw.Trim(), "GEMS", StringComparison.OrdinalIgnoreCase))
                        ApplyCustomSwap(instance, raw, "<voffset=-0.8>宝石</voffset>", true, "ds4_gems", "DS Vol.4 GEMS -> 宝石");
                }
                return;
            }

            // 4. 《大厅分隔卡》动态日期 (SAT   NOV   14 -> 周六   11月   14日)
            if (nm == "Drafting Note Date New")
            {
                string raw = (valueFromSetText ?? instance.text ?? "").Trim();
                if (TryParseDividerDate(raw, out string ja))
                    ApplyCustomSwap(instance, valueFromSetText ?? raw, ja, true, "divider_date", $"DividerCard Date \"{raw}\" -> \"{ja}\"");
                return;
            }

            // 5. 图书馆借阅卡动态日期 (Nov 14 '93 -> 93.11.14)
            if (CheckoutDateNames.Contains(nm))
            {
                if (HasAncestorContaining(tr, "Checkout Card", 5))
                {
                    string raw = (valueFromSetText ?? instance.text ?? "").Trim();
                    if (TryParseCheckoutDate(raw, out string ja))
                        ApplyCustomSwap(instance, valueFromSetText ?? raw, ja, true, "checkout_date", $"CheckoutCard Date \"{raw}\" -> \"{ja}\"");
                }
                return;
            }

            // 6. 《勒索信》剪报拼贴英文还原（仅针对 RANSOM NOTE - DOC 下的 Text / Text (1)）
            if (nm == "Text" || nm == "Text (1)")
            {
                if (pName.StartsWith("PAPER", StringComparison.Ordinal) && HasAncestorNamed(tr, "RANSOM NOTE - DOC", 4))
                {
                    var swaps = Plugin.SwapsField.GetValue(null) as IDictionary;
                    int id = instance.GetInstanceID();
                    if (swaps != null && swaps.Contains(id))
                    {
                        object existing = swaps[id];
                        string orig = existing != null ? Plugin.FOrig?.GetValue(existing) as string : null;
                        if (!string.IsNullOrEmpty(orig))
                        {
                            var origFont = Plugin.FOrigFont?.GetValue(existing) as TMP_FontAsset;
                            Plugin.FJa?.SetValue(existing, orig);
                            if (origFont != null) Plugin.FJaFont?.SetValue(existing, origFont);
                            Plugin.SetInPatchMethod.Invoke(null, new object[] { true });
                            try
                            {
                                if (origFont != null) instance.font = origFont;
                                instance.text = orig;
                            }
                            finally
                            {
                                Plugin.SetInPatchMethod.Invoke(null, new object[] { false });
                            }
                            LogOnce("ransom_keep_en", $"RANSOM NOTE keep EN cutout: \"{orig}\"");
                        }
                    }
                }
                return;
            }

            // 7. 《奥林迪亚史》第二版（HISTORY OF ORINDIA - doc）：隐藏错位 '-' 涂黑条（先判 parent/name，再判祖先）
            // 使用非空透明 HIDE，避免 BluePrinceToggleFix 将空文本当成 State.Empty 删除导致 Ctrl 切回英文时黑条消失
            if (string.Equals(pName, "CENSORSHIP", StringComparison.OrdinalIgnoreCase) || string.Equals(nm, "censorship", StringComparison.OrdinalIgnoreCase))
            {
                if (HasAncestorNamed(tr, "HISTORY OF ORINDIA - doc", 5))
                {
                    string raw = valueFromSetText ?? instance.text ?? "";
                    if (!string.IsNullOrEmpty(raw) && raw != HIDE)
                        ApplyCustomSwap(instance, raw, HIDE, false, "orindia_hide_bars", $"History of Orindia 2nd Ed hide censorship bars ({pName}/{nm})");
                }
                return;
            }

            // 8. 《地契》封面 "to" -> "致"
            if (nm == "Text (10)" && pName == "PAPER")
            {
                if (HasAncestorNamed(tr, "THE DEED - DOC", 5))
                {
                    string raw = valueFromSetText ?? instance.text ?? "";
                    if (string.Equals(raw.Trim(), "to", StringComparison.OrdinalIgnoreCase))
                        ApplyCustomSwap(instance, raw, "致", true, "deed_to", "THE DEED 'to' -> '致'");
                }
                return;
            }

            // 9. 《新线索草稿》第 5 页独立词 "HE" -> "他"（不误伤场景中其它 VersicaSerif 符号）
            if (nm == "Text (2)" && pName == "5")
            {
                if (HasAncestorNamed(tr, "A NEW CLUE DRAFT - DOC", 4))
                {
                    string raw = valueFromSetText ?? instance.text ?? "";
                    if (string.Equals(raw.Trim(), "HE", StringComparison.Ordinal))
                        ApplyCustomSwap(instance, raw, "他", true, "ancd_he", "A NEW CLUE DRAFT P5 'HE' -> '他'");
                }
                return;
            }

            // 10. 《黑桥之诅咒》隐藏 2 个残留英文首字下沉大号 M (PAGE TURN/4/Text (6) & 17/Text (6))
            if (nm == "Text (6)" && (pName == "4" || pName == "17"))
            {
                if (HasAncestorNamed(tr, "CURSE OF BLACKBRIDGE - doc", 4))
                {
                    string raw = valueFromSetText ?? instance.text ?? "";
                    if (string.Equals(raw.Trim(), "M", StringComparison.Ordinal))
                        ApplyCustomSwap(instance, raw, HIDE, false, "cb_dropcap_m", $"Curse of Blackbridge hide drop-cap M ({pName}/{nm})");
                }
                return;
            }

            // 11. 《赫伯特遗嘱》第 3 页隐藏 4 个错位静态黑点 (THE WILL - DOC/Page 3/Text (4..7))
            if (pName == "Page 3" && (nm == "Text (4)" || nm == "Text (5)" || nm == "Text (6)" || nm == "Text (7)"))
            {
                if (HasAncestorNamed(tr, "THE WILL - DOC", 3))
                {
                    string raw = valueFromSetText ?? instance.text ?? "";
                    string trm = raw.Trim();
                    if (trm == "." || trm == "..")
                        ApplyCustomSwap(instance, raw, HIDE, false, "will_p3_dots", $"THE WILL P3 hide static redaction dot ({nm})");
                }
                return;
            }

            // 13. 《房屋网格草图》(House Grid Sketch - doc)：隐藏 "45 room" 后的手写 's' (id=316357)，不影响全局其它 92 处 's'
            if (nm == "TITLE_8" && pName == "Page 1")
            {
                if (HasAncestorNamed(tr, "House Grid Sketch - doc", 4))
                {
                    string raw = valueFromSetText ?? instance.text ?? "";
                    if (string.Equals(raw.Trim(), "s", StringComparison.Ordinal))
                        ApplyCustomSwap(instance, raw, HIDE, false, "house_grid_s", "House Grid Sketch hide handwritten 's' (TITLE_8)");
                }
                return;
            }

            // 14. 泵房 8 块 3D 水位/水箱铭牌运行时覆盖（不动 Hatches_Atlas 与网格，随左 Ctrl 自动显隐）

            // 15. 元素周期表标题运行时覆盖（UI 文档 PERIODIC TABLE/NUMBERS - doc 与 Laboratory 墙面实物通用）
            // 严格区分触发器：PERIODIC NUMBERS - doc 下的 H Row Elements 在隐藏层 layer=30，必须只用 NUMBERS 3（可见层 28/27）触发！
            if (nm == "H Row Elements" && pName == "Page 1")
            {
                if (HasAncestorNamed(tr, "PERIODIC TABLE - doc", 3))
                    EnsurePeriodicTableOverlay(parent, go.layer);
                return;
            }
            if (nm == "NUMBERS 3" && pName == "Page 1")
            {
                if (HasAncestorNamed(tr, "PERIODIC NUMBERS - doc", 3))
                    EnsurePeriodicTableOverlay(parent, go.layer);
                return;
            }

            // 12. 《奥林迪亚史》第二版（HISTORY OF ORINDIA - doc）：14 段正文内联精准中文涂黑（绝不影响 first edition）
            var grandParent = parent.parent;
            if (grandParent != null && grandParent.name == "PAGE TURN")
            {
                var bookGo = grandParent.parent;
                if (bookGo != null && string.Equals(bookGo.name, "HISTORY OF ORINDIA - doc", StringComparison.Ordinal))
                {
                    string key = pName + "/" + nm;
                    if (key == "7/Text (10)") key = "6/Text (10)";
                    else if (key == "7/Text (11)_1") key = "6/Text (11)";

                    if (OrindiaRedacted.TryGetValue(key, out string redactedZh))
                    {
                        string origFallback = valueFromSetText ?? instance.text ?? "";
                        ApplyCustomSwap(instance, origFallback, redactedZh, true, "orindia_inline_" + key, $"History of Orindia 2nd Ed inline redaction: {pName}/{nm}");
                    }
                }
            }
        }

        // =========================================================================
        // 3D 运行时覆盖层（泵房 8 块铭牌 & 元素周期表标题）
        // 背板复用原物体材质（Bequest_Invert / Bequest__MasterMaterial），仅把 UV3(Hatches_Atlas) 指向纯白空白区，
        // 实现 100% 同光照/同质感无缝遮盖原字母，且绝不改动任何贴图或网格资产！
        // =========================================================================
        static bool IsShowOriginal()
        {
            return Plugin.ShowOriginalField != null && (bool)Plugin.ShowOriginalField.GetValue(null);
        }

        static void RegisterOverlay(GameObject overlayRoot)
        {
            if (overlayRoot == null) return;
            for (int i = ActiveOverlays.Count - 1; i >= 0; i--)
            {
                if (ActiveOverlays[i] == null) ActiveOverlays.RemoveAt(i);
            }
            if (!ActiveOverlays.Contains(overlayRoot))
                ActiveOverlays.Add(overlayRoot);
            overlayRoot.SetActive(!IsShowOriginal());
        }

        static Mesh BuildBackingQuadMesh(float width, float height, Vector2 uv0, Vector2 uv1, Vector2 uv2Blank, Vector2 uv3)
        {
            float hw = width * 0.5f;
            float hh = height * 0.5f;
            var mesh = new Mesh();
            mesh.name = "BPZH_BackingQuad";
            mesh.vertices = new[]
            {
                new Vector3(-hw, -hh, 0f),
                new Vector3(-hw,  hh, 0f),
                new Vector3( hw,  hh, 0f),
                new Vector3( hw, -hh, 0f),
            };
            mesh.normals = new[]
            {
                Vector3.back, Vector3.back, Vector3.back, Vector3.back
            };
            mesh.tangents = new[]
            {
                new Vector4(1f, 0f, 0f, 1f),
                new Vector4(1f, 0f, 0f, 1f),
                new Vector4(1f, 0f, 0f, 1f),
                new Vector4(1f, 0f, 0f, 1f),
            };
            var white = new Color32(255, 255, 255, 255);
            mesh.colors32 = new[] { white, white, white, white };
            // Unity Mesh API 映射：uv=UV0(Color_Atlas), uv2=UV1(Materials/Detail), uv3=UV2(Hatches_Atlas), uv4=UV3
            mesh.uv  = new[] { uv0, uv0, uv0, uv0 };
            mesh.uv2 = new[] { uv1, uv1, uv1, uv1 };
            mesh.uv3 = new[] { uv2Blank, uv2Blank, uv2Blank, uv2Blank };
            mesh.uv4 = new[] { uv3, uv3, uv3, uv3 };
            mesh.triangles = new[] { 0, 1, 2, 0, 2, 3 };
            mesh.RecalculateBounds();
            return mesh;
        }

        static void CreateOverlayChild(
            Transform targetParent,
            Vector3 plateLocalPos,
            Vector3 textLocalPos,
            Quaternion localRot,
            float plateW,
            float plateH,
            float textW,
            float textH,
            Vector2 uv0,
            Vector2 uv1,
            Vector2 uv3,
            string zhText,
            Color textColor,
            float fontSizeMin,
            float fontSizeMax,
            int plateLayer,
            int textLayer,
            string logCat)
        {
            var existing = targetParent.Find(OverlayChildName);
            if (existing != null)
            {
                RegisterOverlay(existing.gameObject);
                return;
            }

            var parentMr = targetParent.GetComponent<MeshRenderer>();
            if (parentMr == null || parentMr.sharedMaterial == null) { LogOnce(logCat + "_nomr", "Overlay skipped (no MeshRenderer/material): " + PathOf(targetParent)); return; }

            var jaFont = Plugin.JaFontField != null ? Plugin.JaFontField.GetValue(null) as TMP_FontAsset : null;
            if (jaFont == null) { LogOnce(logCat + "_nofont", "Overlay skipped (JaFont not ready): " + PathOf(targetParent)); return; }

            var rootGo = new GameObject(OverlayChildName);
            rootGo.layer = plateLayer;
            var rootTr = rootGo.transform;
            rootTr.SetParent(targetParent, false);
            rootTr.localPosition = Vector3.zero;
            rootTr.localRotation = Quaternion.identity;
            rootTr.localScale = Vector3.one;

            // 1. 无缝背板（复用原物体材质 + Hatches_Atlas 纯白空白 UV3，只盖字母区不盖边框）
            var plateGo = new GameObject("Plate");
            plateGo.layer = plateLayer;
            var plateTr = plateGo.transform;
            plateTr.SetParent(rootTr, false);
            plateTr.localPosition = plateLocalPos;
            plateTr.localRotation = localRot;
            plateTr.localScale = Vector3.one;

            var mf = plateGo.AddComponent<MeshFilter>();
            mf.sharedMesh = BuildBackingQuadMesh(plateW, plateH, uv0, uv1, new Vector2(0.02f, 0.02f), uv3);
            var mr = plateGo.AddComponent<MeshRenderer>();
            mr.sharedMaterial = parentMr.sharedMaterial;
            mr.shadowCastingMode = ShadowCastingMode.Off;
            mr.receiveShadows = parentMr.receiveShadows;

            // 2. 3D TextMeshPro 中文标签（SetInPatch 保护，不进入 BluePrinceJP.Swaps，由 rootGo.SetActive(!ShowOriginal) 同步切换）
            var textGo = new GameObject("Label");
            textGo.layer = textLayer;
            var textTr = textGo.transform;
            textTr.SetParent(rootTr, false);
            textTr.localPosition = textLocalPos;
            textTr.localRotation = localRot;
            textTr.localScale = Vector3.one;

            var tmp = textGo.AddComponent<TextMeshPro>();
            Plugin.SetInPatchMethod.Invoke(null, new object[] { true });
            try
            {
                tmp.font = jaFont;
                tmp.text = zhText;
                tmp.color = textColor;
                tmp.alignment = TextAlignmentOptions.Center;
                tmp.enableWordWrapping = false;
                tmp.overflowMode = TextOverflowModes.Overflow;
                tmp.enableAutoSizing = true;
                tmp.fontSizeMin = fontSizeMin;
                tmp.fontSizeMax = fontSizeMax;
                var rt = tmp.rectTransform;
                if (rt != null) rt.sizeDelta = new Vector2(textW, textH);
                tmp.ForceMeshUpdate(true, true);
            }
            finally
            {
                Plugin.SetInPatchMethod.Invoke(null, new object[] { false });
            }

            RegisterOverlay(rootGo);
            LogOnce(logCat, $"Created 3D overlay on {targetParent.name} -> \"{zhText}\" (layer={plateLayer}/{textLayer})");
        }

        static string PathOf(Transform t)
        {
            var parts = new List<string>();
            for (int i = 0; i < 16 && t != null; i++) { parts.Add(t.name); t = t.parent; }
            parts.Reverse();
            return string.Join("/", parts);
        }

        static Transform FindPanelNames(Transform from)
        {
            // 1) 逐级向上直到场景根，每级试 _GAMEPLAY/PANEL NAMES（不限层数）
            for (var cur = from; cur != null; cur = cur.parent)
            {
                var cand = cur.Find("_GAMEPLAY/PANEL NAMES");
                if (cand != null) return cand;
            }
            // 2) 运行时 _CULLABLE 可能被挪走：按名字全局找 Well Panel，再取父物体
            var well = GameObject.Find("Well Panel");
            if (well != null && well.transform.parent != null && well.transform.parent.name == "PANEL NAMES")
                return well.transform.parent;
            return null;
        }

        static void EnsurePumpRoomOverlays(Transform reserveTankTextTr)
        {
            Transform panelNamesTr = FindPanelNames(reserveTankTextTr);
            if (panelNamesTr == null)
            {
                LogOnce("pump_nopanel_" + PathOf(reserveTankTextTr), "Pump overlay: PANEL NAMES not found from " + PathOf(reserveTankTextTr));
                return;
            }

            var rot = Quaternion.Euler(0f, 90f, 0f); // 前面(-Z)朝向 -X 外法线，+X(右)朝向 -Z，+Y(上)朝向 +Y
            var textCol = new Color(0.92f, 0.90f, 0.86f, 1f);
            var uv0 = new Vector2(0.9180f, 0.0235f);
            var uv1 = new Vector2(0.8880f, 0.1041f);
            var uv3 = new Vector2(0.1060f, 0.2593f);

            foreach (var spec in PumpPanelSpecs)
            {
                var pTr = panelNamesTr.Find(spec.goName);
                if (pTr == null) { LogOnce("pump_nochild_" + spec.goName, "Pump overlay: child missing " + spec.goName + " under " + PathOf(panelNamesTr)); continue; }
                var mf = pTr.GetComponent<MeshFilter>();
                if (mf == null || mf.sharedMesh == null) { LogOnce("pump_nomesh_" + spec.goName, "Pump overlay: no mesh on " + spec.goName); continue; }

                // 中文按运行时实际装上的铭牌网格决定（网格由游戏脚本赋值，不一定与物体名一一对应）
                string zhText = spec.zh;
                bool isTank = spec.isTank;
                if (PumpMeshZh.TryGetValue(mf.sharedMesh.name ?? "", out var byMesh)) { zhText = byMesh.zh; isTank = byMesh.tank; }

                Bounds b = mf.sharedMesh.bounds;
                if (b.size.y < 0.005f || b.size.z < 0.005f || b.size.z > 0.5f)
                {
                    LogOnce("pump_bounds_" + spec.goName, $"Pump overlay: odd bounds on {spec.goName} mesh={mf.sharedMesh.name} size={b.size}");
                    continue;
                }

                float cy = b.center.y + b.size.y * 0.02f;
                var platePos = new Vector3(b.center.x - 0.0008f, cy, b.center.z);
                var textPos  = new Vector3(b.center.x - 0.0014f, cy, b.center.z);
                float plateW = b.size.z * 0.94f;
                float plateH = b.size.y * 0.68f;
                float textW  = b.size.z * 0.90f;
                float textH  = b.size.y * 0.64f;
                float maxSz  = isTank ? 0.17f : 0.22f;
                int layer    = pTr.gameObject.layer;

                CreateOverlayChild(
                    pTr, platePos, textPos, rot,
                    plateW, plateH, textW, textH,
                    uv0, uv1, uv3,
                    zhText, textCol, 0.05f, maxSz,
                    layer, layer,
                    "pump_panel_" + spec.goName
                );
            }
        }

        static void EnsurePeriodicTableOverlay(Transform page1Tr, int siblingTextLayer)
        {
            var paperTr = page1Tr.Find("PAPER");
            if (paperTr == null) return;

            // Peridoic Table.asset 外法线 +Z，纸面 Z=-0.00181；标题字母区实测 X=[-0.371,+0.087], Y=[0.184,0.260]
            var rot = Quaternion.Euler(0f, 180f, 0f); // 前面(-Z)朝向 +Z 外法线，+X(右)朝向 -X，+Y(上)朝向 +Y
            var platePos = new Vector3(-0.142f, 0.224f, -0.00181f + 0.0008f);
            var textPos  = new Vector3(-0.142f, 0.224f, -0.00181f + 0.0014f);
            var uv0 = new Vector2(0.1380f, 0.0470f);
            var uv1 = new Vector2(0.9000f, 0.6000f);
            var uv3 = Vector2.zero;
            var inkCol = new Color(0.11f, 0.11f, 0.11f, 1f);
            int paperLayer = paperTr.gameObject.layer;

            CreateOverlayChild(
                paperTr, platePos, textPos, rot,
                0.470f, 0.082f, 0.450f, 0.074f,
                uv0, uv1, uv3,
                "元素周期表", inkCol, 0.10f, 0.56f,
                paperLayer, siblingTextLayer,
                "periodic_title_" + paperLayer
            );
        }


        // =========================================================================
        // v1.1.1 (Claude, 12-11)：其余 3D 字母牌的通用运行时覆盖（衣帽间门牌、配电间开关 ON/OFF、监控录像带、
        // 收发室 DELIVERED、通行证、书封）。坐标取自网格资产（tools/letter_mesh_scan，audit/3d_letter_meshes.md），
        // 运行时按「网格名 + 顶点数」认出物体，最多每 4 秒扫描一次（由 TMP OnEnable 触发），每个 MeshFilter 只处理一次。
        // =========================================================================
        struct Label3D
        {
            public string mesh; public int vc; public Vector3 c, r, u; public float w, h; public int sub;
            public Vector2 uv0, uv1, uv3; public string zh;
        }

        static readonly Label3D[] Labels3D = new[]
        {
            new Label3D { mesh = "Layer 3 - No Shadows [SMC Asset]", vc = 3474, c = new Vector3(4.95389f, 1.37987f, 3.29387f), r = new Vector3(0.99998f, -0.00699f, 0.0f), u = new Vector3(0.00699f, 0.99998f, 0.0f), w = 0.02696f, h = 0.01883f, sub = 1, uv0 = new Vector2(0.793f, 0.3461f), uv1 = new Vector2(0.6106f, 0.9162f), uv3 = new Vector2(0.4577f, 0.3198f), zh = "关" },
            new Label3D { mesh = "Layer 3 - No Shadows [SMC Asset]", vc = 3474, c = new Vector3(4.95348f, 1.33106f, 3.29387f), r = new Vector3(0.99956f, -0.02954f, -1e-05f), u = new Vector3(0.02954f, 0.99956f, -0.0f), w = 0.02894f, h = 0.01929f, sub = 1, uv0 = new Vector2(0.793f, 0.3461f), uv1 = new Vector2(0.6334f, 0.9048f), uv3 = new Vector2(0.5f, 0.2892f), zh = "关" },
            new Label3D { mesh = "Layer 3 - No Shadows [SMC Asset]", vc = 3474, c = new Vector3(4.95322f, 1.28002f, 3.29387f), r = new Vector3(0.99912f, -0.04192f, 0.0f), u = new Vector3(0.04192f, 0.99912f, 0.0f), w = 0.02776f, h = 0.0196f, sub = 1, uv0 = new Vector2(0.793f, 0.3461f), uv1 = new Vector2(0.6575f, 0.8937f), uv3 = new Vector2(0.545f, 0.2587f), zh = "关" },
            new Label3D { mesh = "Layer 3 - No Shadows [SMC Asset]", vc = 3474, c = new Vector3(4.95265f, 1.23053f, 3.29387f), r = new Vector3(0.99999f, -0.00372f, 0.0f), u = new Vector3(0.00372f, 0.99999f, 0.0f), w = 0.0282f, h = 0.01841f, sub = 1, uv0 = new Vector2(0.793f, 0.3461f), uv1 = new Vector2(0.6806f, 0.8821f), uv3 = new Vector2(0.5879f, 0.2277f), zh = "关" },
            new Label3D { mesh = "Layer 3 - No Shadows [SMC Asset]", vc = 3474, c = new Vector3(4.86554f, 1.38025f, 3.29387f), r = new Vector3(0.9999f, -0.01392f, 0.0f), u = new Vector3(0.01392f, 0.9999f, 0.0f), w = 0.02611f, h = 0.01825f, sub = 1, uv0 = new Vector2(0.793f, 0.3461f), uv1 = new Vector2(0.6049f, 0.8827f), uv3 = new Vector2(0.435f, 0.254f), zh = "开" },
            new Label3D { mesh = "Layer 3 - No Shadows [SMC Asset]", vc = 3474, c = new Vector3(4.8662f, 1.3312f, 3.29387f), r = new Vector3(0.99959f, 0.02867f, 0.0f), u = new Vector3(-0.02867f, 0.99959f, 0.0f), w = 0.02424f, h = 0.01886f, sub = 1, uv0 = new Vector2(0.793f, 0.3461f), uv1 = new Vector2(0.6284f, 0.8711f), uv3 = new Vector2(0.4788f, 0.2228f), zh = "开" },
            new Label3D { mesh = "Layer 3 - No Shadows [SMC Asset]", vc = 3474, c = new Vector3(4.86435f, 1.28009f, 3.29387f), r = new Vector3(0.91022f, 0.41414f, 0.0f), u = new Vector3(-0.41414f, 0.91022f, 0.0f), w = 0.03146f, h = 0.02718f, sub = 1, uv0 = new Vector2(0.793f, 0.3461f), uv1 = new Vector2(0.6527f, 0.8594f), uv3 = new Vector2(0.524f, 0.191f), zh = "开" },
            new Label3D { mesh = "Layer 3 - No Shadows [SMC Asset]", vc = 3474, c = new Vector3(4.86388f, 1.23046f, 3.29387f), r = new Vector3(0.99998f, -0.00696f, 0.0f), u = new Vector3(0.00696f, 0.99998f, 0.0f), w = 0.02401f, h = 0.01862f, sub = 1, uv0 = new Vector2(0.793f, 0.3461f), uv1 = new Vector2(0.6762f, 0.8473f), uv3 = new Vector2(0.5674f, 0.1587f), zh = "开" },
            new Label3D { mesh = "Layer 1 - Cast Recieve [SMC Asset]", vc = 3155, c = new Vector3(0.52126f, 1.20778f, -1.50219f), r = new Vector3(0.90671f, -0.01616f, -0.42145f), u = new Vector3(0.24694f, 0.83041f, 0.49944f), w = 0.46096f, h = 0.07447f, sub = 0, uv0 = new Vector2(0.7996f, 0.0251f), uv1 = new Vector2(0.3867f, 0.3757f), uv3 = new Vector2(0.0183f, 0.0966f), zh = "衣帽寄存处" },
            new Label3D { mesh = "Layer 3 - Cast Recieve [SMC Asset]", vc = 3068, c = new Vector3(3.41888f, 0.92966f, 1.42041f), r = new Vector3(0.99874f, 0.01087f, -0.04898f), u = new Vector3(0.01086f, -0.99994f, -0.00053f), w = 0.41979f, h = 0.08123f, sub = 0, uv0 = new Vector2(0.1926f, 0.0367f), uv1 = new Vector2(0.8867f, 0.3596f), uv3 = new Vector2(0.8408f, 0.2502f), zh = "已送达" },
            new Label3D { mesh = "Hallpass", vc = 2636, c = new Vector3(0.00354f, -0.22164f, -0.01899f), r = new Vector3(-0.06278f, 0.99803f, -0.00029f), u = new Vector3(0.99803f, 0.06278f, 0.00119f), w = 0.32503f, h = 0.0942f, sub = 0, uv0 = new Vector2(0.7046f, 0.7236f), uv1 = new Vector2(0.8825f, 0.1332f), uv3 = new Vector2(0.5163f, 0.2324f), zh = "通行证" },
            new Label3D { mesh = "Button Box", vc = 370, c = new Vector3(0.00148f, 0.13207f, 0.04948f), r = new Vector3(-0.99987f, 0.01631f, 0.0f), u = new Vector3(0.01631f, 0.99987f, 0.0f), w = 0.18263f, h = 0.0657f, sub = 1, uv0 = new Vector2(0.9477f, 0.0193f), uv1 = new Vector2(0.6433f, 0.8259f), uv3 = new Vector2(0.1793f, 0.1358f), zh = "电梯" },
            new Label3D { mesh = "EnterB", vc = 74, c = new Vector3(0.00021f, 1e-05f, 0.00269f), r = new Vector3(-0.99883f, -0.04826f, 0.0f), u = new Vector3(-0.04826f, 0.99883f, 0.0f), w = 0.02519f, h = 0.00998f, sub = 0, uv0 = new Vector2(0.2869f, 0.0414f), uv1 = new Vector2(0.3778f, 0.4211f), uv3 = new Vector2(0.4983f, 0.3294f), zh = "确认" },
            new Label3D { mesh = "ClearB", vc = 68, c = new Vector3(9e-05f, 1e-05f, 0.00269f), r = new Vector3(-0.9997f, -0.02459f, 0.0f), u = new Vector3(-0.02459f, 0.9997f, 0.0f), w = 0.02504f, h = 0.0094f, sub = 0, uv0 = new Vector2(0.2869f, 0.0414f), uv1 = new Vector2(0.3778f, 0.4211f), uv3 = new Vector2(0.4983f, 0.3294f), zh = "清除" },
            new Label3D { mesh = "GREEN BOOK", vc = 523, c = new Vector3(0.00106f, 0.12281f, 0.03513f), r = new Vector3(-0.99228f, -0.09451f, -0.08032f), u = new Vector3(-0.09599f, 0.99527f, 0.0147f), w = 0.02255f, h = 0.01659f, sub = 0, uv0 = new Vector2(0.657f, 0.1569f), uv1 = new Vector2(0.3425f, 0.1538f), uv3 = new Vector2(0.5129f, 0.2889f), zh = "绿手指" },
            new Label3D { mesh = "OUT_sign", vc = 244, c = new Vector3(1.49302f, 2.76617f, 1.49566f), r = new Vector3(0.70709f, -0.0f, -0.70713f), u = new Vector3(-0.12279f, 0.98481f, -0.12279f), w = 1.42735f, h = 0.32697f, sub = 0, uv0 = new Vector2(0.4441f, 0.0359f), uv1 = new Vector2(0.6573f, 0.6289f), uv3 = Vector2.zero, zh = "书店" },
            new Label3D { mesh = "", vc = 15258, c = new Vector3(36.47143f, 2.11104f, 68.38528f), r = new Vector3(6e-05f, 0.22637f, -0.97404f), u = new Vector3(-0.00017f, 0.97404f, 0.22637f), w = 0.12404f, h = 0.07826f, sub = 2, uv0 = new Vector2(0.8136f, 0.2863f), uv1 = new Vector2(0.634f, 0.9385f), uv3 = new Vector2(0.1321f, 0.2747f), zh = "夫人寝室" },
            new Label3D { mesh = "", vc = 15258, c = new Vector3(36.47197f, 2.11129f, 68.63407f), r = new Vector3(0.0f, -0.13581f, -0.99074f), u = new Vector3(0.0f, 0.99074f, -0.13581f), w = 0.13836f, h = 0.0719f, sub = 2, uv0 = new Vector2(0.8124f, 0.2849f), uv1 = new Vector2(0.648f, 0.8151f), uv3 = new Vector2(0.185f, 0.2134f), zh = "主卧室" },
            new Label3D { mesh = "", vc = 15258, c = new Vector3(36.47197f, 2.1118f, 68.12982f), r = new Vector3(0.0f, 0.11178f, -0.99373f), u = new Vector3(0.0f, 0.99373f, 0.11178f), w = 0.12771f, h = 0.07001f, sub = 2, uv0 = new Vector2(0.8136f, 0.2863f), uv1 = new Vector2(0.6142f, 0.8743f), uv3 = new Vector2(0.1902f, 0.2039f), zh = "客房" },
            new Label3D { mesh = "", vc = 15258, c = new Vector3(36.47197f, 2.11116f, 67.62522f), r = new Vector3(0.0f, -0.28287f, -0.95916f), u = new Vector3(0.0f, 0.95916f, -0.28287f), w = 0.10091f, h = 0.084f, sub = 2, uv0 = new Vector2(0.8169f, 0.2849f), uv1 = new Vector2(0.7076f, 0.9302f), uv3 = new Vector2(0.1598f, 0.1856f), zh = "上下铺房" },
            new Label3D { mesh = "", vc = 15258, c = new Vector3(36.47197f, 2.11362f, 67.87984f), r = new Vector3(0.0f, -0.05105f, -0.9987f), u = new Vector3(0.0f, 0.9987f, -0.05105f), w = 0.14211f, h = 0.04101f, sub = 2, uv0 = new Vector2(0.8125f, 0.2853f), uv1 = new Vector2(0.6324f, 0.9347f), uv3 = new Vector2(0.2209f, 0.1608f), zh = "育婴室" },
            new Label3D { mesh = "", vc = 15258, c = new Vector3(36.47197f, 2.11359f, 67.3777f), r = new Vector3(0.0f, -0.06867f, -0.99764f), u = new Vector3(0.0f, 0.99764f, -0.06867f), w = 0.12363f, h = 0.04234f, sub = 2, uv0 = new Vector2(0.8147f, 0.2874f), uv1 = new Vector2(0.5722f, 0.8082f), uv3 = new Vector2(0.1775f, 0.1653f), zh = "闺房" },
            new Label3D { mesh = "Layer 1 - Cast Recieve [SMC Asset]", vc = 1008, c = new Vector3(0.9971f, 1.0621f, 2.54387f), r = new Vector3(0.99996f, 0.0024f, -0.00816f), u = new Vector3(-0.0024f, 1.0f, 2e-05f), w = 0.11364f, h = 0.01502f, sub = 0, uv0 = new Vector2(0.078f, 0.0292f), uv1 = new Vector2(0.6173f, 0.3749f), uv3 = new Vector2(0.4855f, 0.2431f), zh = "C 录像带 2 3" },
            new Label3D { mesh = "Layer 1 - Cast Recieve [SMC Asset]", vc = 1008, c = new Vector3(1.03032f, 1.07507f, 2.64369f), r = new Vector3(0.99632f, 0.0f, -0.08573f), u = new Vector3(0.08573f, 0.0f, 0.99632f), w = 0.07839f, h = 0.04863f, sub = 0, uv0 = new Vector2(0.0747f, 0.0223f), uv1 = new Vector2(0.6201f, 0.3784f), uv3 = new Vector2(0.4921f, 0.2513f), zh = "C 摄像头\n2 3" },
            new Label3D { mesh = "Layer 4 - Cast Recieve [SMC Asset]", vc = 11337, c = new Vector3(3.48503f, 0.98332f, 2.15647f), r = new Vector3(0.99072f, 0.00321f, -0.13586f), u = new Vector3(-0.00318f, 0.99999f, 0.00044f), w = 0.09474f, h = 0.01642f, sub = 0, uv0 = new Vector2(0.078f, 0.0292f), uv1 = new Vector2(0.6173f, 0.3749f), uv3 = new Vector2(0.4855f, 0.2431f), zh = "B 录像带 1 2" },
            new Label3D { mesh = "Layer 4 - Cast Recieve [SMC Asset]", vc = 11337, c = new Vector3(3.41007f, 1.02045f, 2.41704f), r = new Vector3(0.76863f, 0.00282f, -0.63968f), u = new Vector3(-0.00216f, 1.0f, 0.0018f), w = 0.10065f, h = 0.01562f, sub = 0, uv0 = new Vector2(0.078f, 0.0292f), uv1 = new Vector2(0.6173f, 0.3749f), uv3 = new Vector2(0.4855f, 0.2431f), zh = "A 录像带 5 6" },
            new Label3D { mesh = "Layer 4 - Cast Recieve [SMC Asset]", vc = 11337, c = new Vector3(3.45393f, 0.97657f, 2.3669f), r = new Vector3(0.93083f, 0.00246f, 0.36545f), u = new Vector3(-0.00229f, 1.0f, -0.0009f), w = 0.11061f, h = 0.01502f, sub = 0, uv0 = new Vector2(0.078f, 0.0292f), uv1 = new Vector2(0.6173f, 0.3749f), uv3 = new Vector2(0.4855f, 0.2431f), zh = "A 录像带 5 6" },
            new Label3D { mesh = "Layer 4 - Cast Recieve [SMC Asset]", vc = 11337, c = new Vector3(3.52248f, 0.9975f, 2.23074f), r = new Vector3(0.9783f, 0.0f, -0.2072f), u = new Vector3(0.2072f, 0.0f, 0.9783f), w = 0.06502f, h = 0.03822f, sub = 0, uv0 = new Vector2(0.0747f, 0.0223f), uv1 = new Vector2(0.6201f, 0.3784f), uv3 = new Vector2(0.4921f, 0.2513f), zh = "B 摄像头\n1 2" },
            new Label3D { mesh = "Layer 4 - Cast Recieve [SMC Asset]", vc = 11337, c = new Vector3(3.48365f, 1.03394f, 2.46061f), r = new Vector3(0.72159f, 0.0f, -0.69232f), u = new Vector3(0.69232f, 0.0f, 0.72159f), w = 0.06892f, h = 0.03916f, sub = 0, uv0 = new Vector2(0.0747f, 0.0223f), uv1 = new Vector2(0.6201f, 0.3784f), uv3 = new Vector2(0.4921f, 0.2513f), zh = "A 摄像头\n5 6" },
            new Label3D { mesh = "Layer 4 - Cast Recieve [SMC Asset]", vc = 11337, c = new Vector3(3.45634f, 0.98954f, 2.44691f), r = new Vector3(0.95067f, 0.0f, 0.31019f), u = new Vector3(-0.31019f, 0.0f, 0.95067f), w = 0.0749f, h = 0.0358f, sub = 0, uv0 = new Vector2(0.0747f, 0.0223f), uv1 = new Vector2(0.6201f, 0.3784f), uv3 = new Vector2(0.4921f, 0.2513f), zh = "A 摄像头\n5 6" },
            new Label3D { mesh = "Layer 1 - Just Cast [SMC Asset]", vc = 3262, c = new Vector3(3.82894f, 1.02407f, 7.53135f), r = new Vector3(0.40197f, 0.00288f, 0.91565f), u = new Vector3(-0.00116f, 1.0f, -0.00264f), w = 0.09463f, h = 0.01502f, sub = 0, uv0 = new Vector2(0.078f, 0.0292f), uv1 = new Vector2(0.6173f, 0.3749f), uv3 = new Vector2(0.4855f, 0.2431f), zh = "C 录像带 1 2" },
            new Label3D { mesh = "Layer 1 - Just Cast [SMC Asset]", vc = 3262, c = new Vector3(3.64051f, 1.17297f, 7.55395f), r = new Vector3(0.00223f, -1.0f, -0.00104f), u = new Vector3(0.906f, 0.00246f, -0.42327f), w = 0.11085f, h = 0.01502f, sub = 0, uv0 = new Vector2(0.078f, 0.0292f), uv1 = new Vector2(0.6173f, 0.3749f), uv3 = new Vector2(0.4855f, 0.2431f), zh = "C 录像带 2 3" },
            new Label3D { mesh = "Layer 1 - Just Cast [SMC Asset]", vc = 3262, c = new Vector3(3.76388f, 1.03705f, 7.58938f), r = new Vector3(0.47145f, 0.0f, 0.88189f), u = new Vector3(-0.88189f, 0.0f, 0.47145f), w = 0.06525f, h = 0.04027f, sub = 0, uv0 = new Vector2(0.0747f, 0.0223f), uv1 = new Vector2(0.6201f, 0.3784f), uv3 = new Vector2(0.4921f, 0.2513f), zh = "C 摄像头\n1 2" },
            new Label3D { mesh = "Layer 1 - Just Cast [SMC Asset]", vc = 3262, c = new Vector3(3.69615f, 1.14134f, 7.6424f), r = new Vector3(-0.03487f, -0.9966f, -0.07464f), u = new Vector3(0.42182f, -0.08238f, 0.90293f), w = 0.07689f, h = 0.05035f, sub = 0, uv0 = new Vector2(0.0747f, 0.0223f), uv1 = new Vector2(0.6201f, 0.3784f), uv3 = new Vector2(0.4921f, 0.2513f), zh = "C 摄像头\n2 3" },
            new Label3D { mesh = "Layer 2 - Cast Receive [SMC Asset]", vc = 5309, c = new Vector3(2.73901f, 0.97619f, 4.60403f), r = new Vector3(-0.99946f, -0.01566f, -0.02903f), u = new Vector3(-0.01527f, 0.99979f, -0.01344f), w = 0.16649f, h = 0.07357f, sub = 0, uv0 = new Vector2(0.2018f, 0.0174f), uv1 = new Vector2(0.8795f, 0.5841f), uv3 = new Vector2(0.8347f, 0.2082f), zh = "糖" },
            new Label3D { mesh = "Purple Book", vc = 379, c = new Vector3(0.00042f, 0.13615f, 0.03796f), r = new Vector3(-0.99866f, 0.02013f, -0.04773f), u = new Vector3(0.0197f, 0.99976f, 0.00965f), w = 0.02539f, h = 0.06387f, sub = 0, uv0 = new Vector2(0.5843f, 0.0964f), uv1 = new Vector2(0.7685f, 0.085f), uv3 = new Vector2(0.4634f, 0.3793f), zh = "卧室\n的\n钥匙" },
            new Label3D { mesh = "Purple Book", vc = 379, c = new Vector3(0.00083f, 0.00919f, 0.03685f), r = new Vector3(-0.99587f, 0.06102f, -0.06716f), u = new Vector3(0.06106f, 0.99813f, 0.00137f), w = 0.01776f, h = 0.0069f, sub = 0, uv0 = new Vector2(0.6051f, 0.0958f), uv1 = new Vector2(0.0504f, 0.0057f), uv3 = new Vector2(0.6255f, 0.1327f), zh = "紫罗兰" },
            new Label3D { mesh = "RED Book", vc = 568, c = new Vector3(0.00047f, 0.01151f, 0.03607f), r = new Vector3(-0.99595f, 0.00193f, -0.08986f), u = new Vector3(0.02244f, 0.97344f, -0.22785f), w = 0.0263f, h = 0.01069f, sub = 0, uv0 = new Vector2(0.6646f, 0.0964f), uv1 = new Vector2(0.0492f, 0.0054f), uv3 = new Vector2(0.6202f, 0.1121f), zh = "缺陷出版社" },
            new Label3D { mesh = "RED Book", vc = 568, c = new Vector3(0.00142f, 0.12827f, 0.03485f), r = new Vector3(-0.9922f, -0.09893f, -0.07583f), u = new Vector3(-0.08609f, 0.98383f, -0.15706f), w = 0.01755f, h = 0.00432f, sub = 1, uv0 = new Vector2(0.937f, 0.0359f), uv1 = new Vector2(0.8519f, 0.1204f), uv3 = new Vector2(0.4842f, 0.3134f), zh = "猩红" },
            new Label3D { mesh = "RED Book", vc = 568, c = new Vector3(0.00065f, 0.14274f, 0.03473f), r = new Vector3(-0.99427f, -0.06193f, -0.08718f), u = new Vector3(-0.06163f, 0.99808f, -0.00617f), w = 0.02765f, h = 0.01017f, sub = 1, uv0 = new Vector2(0.9348f, 0.036f), uv1 = new Vector2(0.8749f, 0.1229f), uv3 = new Vector2(0.4828f, 0.3487f), zh = "漫游者" },
            new Label3D { mesh = "RED Book", vc = 568, c = new Vector3(0.0004f, 0.15623f, 0.03469f), r = new Vector3(-0.99492f, 0.05269f, -0.08578f), u = new Vector3(0.05265f, 0.99861f, 0.00267f), w = 0.0231f, h = 0.01141f, sub = 1, uv0 = new Vector2(0.9325f, 0.036f), uv1 = new Vector2(0.8948f, 0.1252f), uv3 = new Vector2(0.4918f, 0.3758f), zh = "红色" },
            new Label3D { mesh = "GOLD BOOK", vc = 383, c = new Vector3(0.00018f, 0.11112f, 0.038f), r = new Vector3(0.0385f, -0.99922f, -0.00899f), u = new Vector3(-0.99884f, -0.03822f, -0.02913f), w = 0.06406f, h = 0.01496f, sub = 0, uv0 = new Vector2(0.6965f, 0.7825f), uv1 = new Vector2(0.5528f, 0.0621f), uv3 = new Vector2(0.5274f, 0.3076f), zh = "吞金" },
            new Label3D { mesh = "GOLD BOOK", vc = 383, c = new Vector3(0.00171f, 0.00911f, 0.03685f), r = new Vector3(-0.99651f, 0.04448f, -0.07058f), u = new Vector3(0.04458f, 0.99901f, 9e-05f), w = 0.02244f, h = 0.00673f, sub = 0, uv0 = new Vector2(0.7112f, 0.7807f), uv1 = new Vector2(0.0504f, 0.0057f), uv3 = new Vector2(0.6255f, 0.1327f), zh = "市场" },
            new Label3D { mesh = "Orange Book", vc = 332, c = new Vector3(9e-05f, 0.08679f, 0.0364f), r = new Vector3(0.09382f, -0.99519f, 0.02813f), u = new Vector3(-0.98921f, -0.09637f, -0.11032f), w = 0.09693f, h = 0.02153f, sub = 0, uv0 = new Vector2(0.8854f, 0.2404f), uv1 = new Vector2(0.8425f, 0.1112f), uv3 = new Vector2(0.4732f, 0.3145f), zh = "霍利山的走廊" },
            new Label3D { mesh = "Orange Book", vc = 332, c = new Vector3(0.00066f, 0.18222f, 0.03552f), r = new Vector3(-0.99497f, -0.05746f, -0.08206f), u = new Vector3(-0.0702f, 0.9843f, 0.16193f), w = 0.02074f, h = 0.00671f, sub = 0, uv0 = new Vector2(0.8854f, 0.2433f), uv1 = new Vector2(0.8391f, 0.0942f), uv3 = new Vector2(0.4715f, 0.4073f), zh = "橙" },
            new Label3D { mesh = "Orange Book", vc = 332, c = new Vector3(-0.00032f, 0.15624f, 0.035f), r = new Vector3(0.00862f, -0.99956f, 0.02829f), u = new Vector3(-0.99467f, -0.01148f, -0.10243f), w = 0.01951f, h = 0.01334f, sub = 0, uv0 = new Vector2(0.887f, 0.243f), uv1 = new Vector2(0.8447f, 0.1001f), uv3 = new Vector2(0.4491f, 0.3703f), zh = "" },
            new Label3D { mesh = "Coupon Booklet", vc = 326, c = new Vector3(0.00313f, 0.01478f, 0.00164f), r = new Vector3(-1.0f, -0.00035f, -0.00036f), u = new Vector3(0.00036f, -2e-05f, -1.0f), w = 0.09079f, h = 0.06474f, sub = 0, uv0 = new Vector2(0.1787f, 0.0259f), uv1 = new Vector2(0.864f, 0.3585f), uv3 = new Vector2(0.5324f, 0.2304f), zh = "优惠券册" },
        };

        static readonly HashSet<string> Label3DMeshNames = new HashSet<string>(StringComparer.Ordinal)
        {
            "", "Button Box", "ClearB", "Coupon Booklet", "EnterB", "GOLD BOOK", "GREEN BOOK", "Hallpass", "Layer 1 - Cast Recieve [SMC Asset]", "Layer 1 - Just Cast [SMC Asset]", "Layer 2 - Cast Receive [SMC Asset]", "Layer 3 - Cast Recieve [SMC Asset]", "Layer 3 - No Shadows [SMC Asset]", "Layer 4 - Cast Recieve [SMC Asset]", "OUT_sign", "Orange Book", "Purple Book", "RED Book"
        };

        static readonly Dictionary<string, (string zh, bool tank)> PumpMeshZh = new Dictionary<string, (string zh, bool tank)>(StringComparer.Ordinal)
        {
            { "Fountain Panel", ("喷泉", false) }, { "Reservoir Panel", ("蓄水池", false) }, { "Aquarium Panel", ("水族馆", false) },
            { "Kitchen Panel", ("厨房", false) }, { "Greenhouse Panel", ("温室", false) }, { "Pool Panel", ("泳池", false) },
            { "Tank 1 Panel", ("1号水箱 排水", true) }, { "Tank 2 Panel", ("1号水箱 注水", true) },
        };

        static readonly HashSet<string> PumpMeshNames = new HashSet<string>(StringComparer.Ordinal)
        {
            "Fountain Panel", "Reservoir Panel", "Aquarium Panel", "Kitchen Panel", "Greenhouse Panel", "Pool Panel", "Tank 1 Panel", "Tank 2 Panel",
        };

        static float _last3DScan = -100f;
        static int _panelNameLogs = 0;
        static readonly Dictionary<int, bool> _mesh3DMatch = new Dictionary<int, bool>();
        static readonly HashSet<int> _done3D = new HashSet<int>();

        static void TryScan3DLabels()
        {
            float now = Time.realtimeSinceStartup;
            if (now - _last3DScan < 4f) return;
            _last3DScan = now;
            var filters = UnityEngine.Object.FindObjectsOfType<MeshFilter>();
            if (filters == null) return;
            int hits = 0;
            for (int i = 0; i < filters.Length; i++)
            {
                var mf = filters[i];
                if (mf == null) continue;
                int fid = mf.GetInstanceID();
                if (_done3D.Contains(fid)) continue;
                var mesh = mf.sharedMesh;
                if (mesh == null) continue;
                int mid = mesh.GetInstanceID();
                if (!_mesh3DMatch.TryGetValue(mid, out bool ok))
                {
                    ok = false;
                    string mn = mesh.name;
                    if (mn != null && mn.IndexOf("Panel", StringComparison.Ordinal) >= 0 && _panelNameLogs++ < 40)
                        Plugin.L.LogInfo($"[DisplayFix] mesh seen: '{mn}' on {PathOf(mf.transform)}");
                    if (mn != null && PumpMeshNames.Contains(mn)) ok = true;
                    else if (mn != null && Label3DMeshNames.Contains(mn))
                    {
                        int vc = mesh.vertexCount;
                        foreach (var L in Labels3D) if (L.mesh == mn && L.vc == vc) { ok = true; break; }
                        if (!ok && mn.Length > 0) LogOnce("l3d_vc_" + mn + vc, $"3D label: mesh '{mn}' vertexCount {vc} not in table");
                    }
                    _mesh3DMatch[mid] = ok;
                }
                if (!ok) continue;
                _done3D.Add(fid);
                hits++;
                string mname = mesh.name;
                if (PumpMeshNames.Contains(mname))
                {
                    // 泵房铭牌的网格是运行时由游戏脚本赋上的（预制体里 m_Mesh 为空），所以等网格出现后再覆盖
                    try { EnsurePumpRoomOverlays(mf.transform); }
                    catch (Exception ex) { LogErrorLimited("EnsurePumpRoomOverlays(scan)", ex); }
                    continue;
                }
                try { Apply3DLabels(mf, mname, mesh.vertexCount); }
                catch (Exception ex) { LogErrorLimited("Apply3DLabels", ex); }
            }
            if (hits > 0) Plugin.L.LogInfo($"[DisplayFix] 3D label scan: {filters.Length} filters, {hits} new matches");
        }

        class MeshSwap { public MeshFilter mf; public Mesh orig; public Mesh zh; }
        static readonly List<MeshSwap> MeshSwaps = new List<MeshSwap>();

        // 可读网格：复制一份，把要翻译的字母三角形的 Hatches UV（uv3）指到空白处，原表面颜色/形状不变，不再盖背板。
        static bool HideLetters(MeshFilter mf, string meshName, int vc)
        {
            var src = mf.sharedMesh;
            if (src == null || !src.isReadable) return false;
            var m = UnityEngine.Object.Instantiate(src);
            m.name = src.name;
            var verts = m.vertices;
            var uv = m.uv3;
            var tris = m.triangles;
            if (uv == null || verts == null || uv.Length != verts.Length) { UnityEngine.Object.Destroy(m); return false; }
            var mark = new bool[verts.Length];
            int changed = 0;
            for (int k = 0; k < Labels3D.Length; k++)
            {
                var L = Labels3D[k];
                if (L.mesh != meshName || L.vc != vc) continue;
                var fwd = Vector3.Cross(L.r, L.u).normalized;
                float hw = L.w * 0.5f * 1.2f + 0.002f, hh = L.h * 0.5f * 1.35f + 0.002f;
                for (int t = 0; t + 2 < tris.Length; t += 3)
                {
                    int a = tris[t], b = tris[t + 1], c = tris[t + 2];
                    if (!IsLetterUV(uv[a]) || !IsLetterUV(uv[b]) || !IsLetterUV(uv[c])) continue;
                    var d = (verts[a] + verts[b] + verts[c]) / 3f - L.c;
                    if (Math.Abs(Vector3.Dot(d, L.r)) > hw || Math.Abs(Vector3.Dot(d, L.u)) > hh || Math.Abs(Vector3.Dot(d, fwd)) > 0.01f) continue;
                    mark[a] = mark[b] = mark[c] = true;
                }
            }
            for (int i = 0; i < mark.Length; i++)
                if (mark[i]) { uv[i] = new Vector2(0.02f, 0.02f); changed++; }
            if (changed == 0) { UnityEngine.Object.Destroy(m); return false; }
            m.uv3 = uv;
            mf.sharedMesh = m;
            MeshSwaps.Add(new MeshSwap { mf = mf, orig = src, zh = m });
            LogOnce("l3d_hide_" + mf.GetInstanceID(), $"3D label: erased {changed} letter vertices on {PathOf(mf.transform)}");
            return true;
        }

        static bool IsLetterUV(Vector2 t) => t.x > 0.05f && t.x < 0.39f && t.y > 0.77f && t.y < 1.0f;

        static void Apply3DLabels(MeshFilter mf, string meshName, int vc)
        {
            var mr = mf.GetComponent<MeshRenderer>();
            if (mr == null) { LogOnce("l3d_nomr_" + meshName, "3D label: no MeshRenderer on " + PathOf(mf.transform)); return; }
            var mats = mr.sharedMaterials;
            var jaFont = Plugin.JaFontField != null ? Plugin.JaFontField.GetValue(null) as TMP_FontAsset : null;
            if (jaFont == null || mats == null || mats.Length == 0) { _done3D.Remove(mf.GetInstanceID()); return; }
            var parent = mf.transform;
            bool erased = false;
            try { erased = HideLetters(mf, meshName, vc); }
            catch (Exception ex) { LogErrorLimited("HideLetters", ex); }
            for (int k = 0; k < Labels3D.Length; k++)
            {
                var L = Labels3D[k];
                if (L.mesh != meshName || L.vc != vc) continue;
                string nm = "BPZH_Overlay3D_" + k;
                if (parent.Find(nm) != null) continue;
                if (erased && string.IsNullOrEmpty(L.zh)) continue;
                var mat = mats[Math.Min(L.sub, mats.Length - 1)];
                if (mat == null) continue;
                var fwd = Vector3.Cross(L.r, L.u).normalized;   // 指向表面内侧；玩家在 -fwd 一侧
                // 书脊上竖排的英文（沿书脊方向书写）：中文改为字头朝上、逐字竖排
                bool upright = Math.Abs(L.r.y) > 0.7f && L.zh.Length > 0 && L.zh.IndexOf('\n') < 0;
                var rot = upright ? Quaternion.LookRotation(fwd, -L.r) : Quaternion.LookRotation(fwd, L.u);
                float boxW = upright ? L.h : L.w, boxH = upright ? L.w : L.h;
                string zhText = upright ? string.Join("\n", L.zh.ToCharArray()) : L.zh;
                // 原英文极小的标签（红书「猩红」h≈4mm）：中文两字会缩成一个点，抹掉字母后允许略高于原字高
                if (erased && !upright && boxH < 0.0075f) boxH = 0.0075f;
                float eps = erased ? Math.Max(0.0015f, L.h * 0.03f) : Math.Max(0.0008f, L.h * 0.02f);
                int layer = mf.gameObject.layer;

                var rootGo = new GameObject(nm);
                rootGo.layer = layer;
                var rootTr = rootGo.transform;
                rootTr.SetParent(parent, false);
                rootTr.localPosition = Vector3.zero;
                rootTr.localRotation = Quaternion.identity;
                rootTr.localScale = Vector3.one;

                if (!erased) {
                var plateGo = new GameObject("Plate");
                plateGo.layer = layer;
                var pt = plateGo.transform;
                pt.SetParent(rootTr, false);
                pt.localPosition = L.c - fwd * eps;
                pt.localRotation = rot;
                pt.localScale = Vector3.one;
                var pmf = plateGo.AddComponent<MeshFilter>();
                pmf.sharedMesh = BuildBackingQuadMesh(L.w * 1.12f + L.h * 0.25f, L.h * 1.3f, L.uv0, L.uv1, new Vector2(0.02f, 0.02f), L.uv3);
                var pmr = plateGo.AddComponent<MeshRenderer>();
                pmr.sharedMaterial = mat;
                pmr.shadowCastingMode = ShadowCastingMode.Off;
                pmr.receiveShadows = mr.receiveShadows;
                }

                var textGo = new GameObject("Label");
                textGo.layer = layer;
                var tt = textGo.transform;
                tt.SetParent(rootTr, false);
                tt.localPosition = L.c - fwd * (eps * 1.8f);
                tt.localRotation = rot;
                tt.localScale = Vector3.one;
                var tmp = textGo.AddComponent<TextMeshPro>();
                bool light = mat.name != null && mat.name.IndexOf("Invert", StringComparison.OrdinalIgnoreCase) >= 0;
                Plugin.SetInPatchMethod.Invoke(null, new object[] { true });
                try
                {
                    tmp.font = jaFont;
                    tmp.text = zhText;
                    tmp.color = light ? new Color(0.92f, 0.90f, 0.86f, 1f) : new Color(0.11f, 0.11f, 0.11f, 1f);
                    tmp.alignment = TextAlignmentOptions.Center;
                    tmp.enableWordWrapping = false;
                    if (upright) tmp.lineSpacing = -20f;
                    tmp.overflowMode = TextOverflowModes.Overflow;
                    tmp.enableAutoSizing = true;
                    tmp.fontSizeMin = Math.Min(boxW, boxH) * 2f;
                    tmp.fontSizeMax = Math.Min(boxW, boxH) * 9f;
                    var rt = tmp.rectTransform;
                    if (rt != null) rt.sizeDelta = new Vector2(boxW * 1.1f, boxH * 1.25f);
                    tmp.ForceMeshUpdate(true, true);
                }
                finally
                {
                    Plugin.SetInPatchMethod.Invoke(null, new object[] { false });
                }
                RegisterOverlay(rootGo);
                LogOnce("l3d_" + k + "_" + mf.GetInstanceID(), $"Created 3D label '{L.zh}' on {PathOf(parent)}");
            }
        }

        class PosShift { public Transform t; public Vector3 orig, delta; }
        static readonly List<PosShift> PosShifts = new List<PosShift>();

        static void RegisterShift(Transform t, float dyLocal, string tag)
        {
            for (int i = PosShifts.Count - 1; i >= 0; i--)
            {
                if (PosShifts[i].t == null) { PosShifts.RemoveAt(i); continue; }
                if (PosShifts[i].t == t) return;
            }
            var ps = new PosShift { t = t, orig = t.localPosition, delta = t.localRotation * Vector3.Scale(new Vector3(0f, dyLocal, 0f), t.localScale) };
            PosShifts.Add(ps);
            t.localPosition = IsShowOriginal() ? ps.orig : ps.orig + ps.delta;
            LogOnce("shift_" + tag, $"PosShift {tag} {PathOf(t)} dy={dyLocal}");
        }

        public static void ApplySwaps_Postfix()
        {
            try
            {
                bool showOrig = IsShowOriginal();
                for (int i = PosShifts.Count - 1; i >= 0; i--)
                {
                    var ps = PosShifts[i];
                    if (ps.t == null) { PosShifts.RemoveAt(i); continue; }
                    ps.t.localPosition = showOrig ? ps.orig : ps.orig + ps.delta;
                }
                for (int i = MeshSwaps.Count - 1; i >= 0; i--)
                {
                    var sw = MeshSwaps[i];
                    if (sw.mf == null || sw.orig == null || sw.zh == null) { MeshSwaps.RemoveAt(i); continue; }
                    var want = showOrig ? sw.orig : sw.zh;
                    if (sw.mf.sharedMesh != want) sw.mf.sharedMesh = want;
                }
                for (int i = ActiveOverlays.Count - 1; i >= 0; i--)
                {
                    var go = ActiveOverlays[i];
                    if (go == null)
                    {
                        ActiveOverlays.RemoveAt(i);
                        continue;
                    }
                    if (go.activeSelf == showOrig)
                        go.SetActive(!showOrig);
                }
            }
            catch (Exception ex)
            {
                LogErrorLimited("ApplySwaps_Postfix", ex);
            }
        }

        public static void ApplyTranslation_Postfix(TMP_Text instance, string value)
        {
            try
            {
                ProcessDisplayFix(instance, value);
                TryScan3DLabels();
            }
            catch (Exception ex)
            {
                LogErrorLimited("ApplyTranslation_Postfix", ex);
            }
        }

        public static void OnEnable_Postfix(TMP_Text __instance)
        {
            try
            {
                if (__instance == null) return;
                ProcessDisplayFix(__instance, null);
                TryScan3DLabels();
            }
            catch (Exception ex)
            {
                LogErrorLimited("OnEnable_Postfix", ex);
            }
        }
    }
}
