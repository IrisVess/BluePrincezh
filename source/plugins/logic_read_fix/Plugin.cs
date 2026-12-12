// BluePrinceLogicReadFix — 仅负责修复游戏逻辑 FSM 通过 PlayMaker GetProperty 读回已汉化 TMP.text 导致功能失效的问题
// （蓝图当前房间与朝向、保安室术语表点击无响应、外室/营地/洒水壶判定失效）。
// 说明：
// - 不修改 BluePrinceJP.dll、不修改游戏常量、不把屏幕文本改回英文、不挂任何 TMP OnEnable/SetText 钩子；
// - 展示类特判修复已完整拆分至独立插件 BluePrinceDisplayFix.dll；
// - 仅对严格白名单内 12 个已确认逻辑读 TMP.text 的 FSM，在 GetProperty.OnEnter / OnUpdate Postfix 中
//   以 __instance.Pointer 在托管字典 O(1) 判定（非白名单 0 次 IL2CPP 调用、0 次字符串封送），
//   命中后仅当 cur == Swaps[comp.GetInstanceID()].ja 时回退为 swap.orig。
// - 删除本 DLL 即完全复原。
using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using System.Text;
using BepInEx;
using BepInEx.Logging;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;
using HutongGames.PlayMaker.Actions;
using TMPro;
using UnityEngine;

namespace BluePrinceLogicReadFix
{
    [BepInPlugin("com.blueprincezh.logicreadfix", "BluePrinceLogicReadFix", "1.1.0")]
    [BepInDependency("com.blueprincejp.plugin", BepInDependency.DependencyFlags.SoftDependency)]
    public class Plugin : BasePlugin
    {
        internal static ManualLogSource L;
        internal static FieldInfo SwapsField, FOrig, FJa;
        internal static bool SwapsIsStatic;

        // 严格白名单：全场景 12 个确认翻译后必然失效的 GetProperty(TMP.text) FSM 所在 GO 的完整层级路径
        internal static readonly HashSet<string> WhitelistPaths = new HashSet<string>(StringComparer.Ordinal)
        {
            // 5× Player Icon Menu (读 __SYSTEM/HUD/Rank Text -> StringContains("Rank"))
            "__SYSTEM/FPS Home/FPSController - Prince/Player Core/Player Icon Menu",
            "FPS Home/FPSController - Prince/Player Core/Player Icon Menu",
            "FPSController - Reddington (1)/Player Core/Player Icon Menu",
            "FPSController - Reddington/Player Core/Player Icon Menu",
            "FPSController - Underground/Player Core/Player Icon Menu",
            // 蓝图当前房间与悬停 (读 Rank Text + Room Text)
            "UI OVERLAY CAM/MENU/'Blue Print '/Tile Hovers/HOVER TILE",
            // 抽牌与纸王冠外室判定 (读 Rank Text -> StringContains("ank"))
            "__SYSTEM/THE DRAFT/anchor/DRAFT UI",
            "__SYSTEM/THE DRAFT/anchor/DRAFT UI/Draw New Floor Plans/Draw New Floor Plans - Crown",
            // 结束今日 & 零步结算营地判定 (读 Room Text -> StringCompare("Campsite"))
            "UI OVERLAY CAM/PAUSE/CALL IT A DAY TEXT",
            "UI OVERLAY CAM/ZERO STEP ENDING",
            // 安保室术语表 (读 GLOSSARY/TERM LIST/LIST/0..19 -> HashTableGet 英文键)
            "UI OVERLAY CAM/Computer System/GLOSSARY/TERM LIST/selection arrow",
            // 左下角道具弹窗 (读 TEXT POP/Item Name -> StringCompare("Watering Can"))
            "UI OVERLAY CAM/The Lower Left/TEXT POP",
        };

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
                    L.LogWarning("[LogicReadFix] BluePrinceJP.Plugin not found; fix inactive");
                    return;
                }

                var swapType = pluginType.GetNestedType("TextSwap", BindingFlags.Public | BindingFlags.NonPublic);
                if (swapType == null)
                {
                    L.LogWarning("[LogicReadFix] TextSwap not found; fix inactive");
                    return;
                }

                const BindingFlags IF = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance;
                FOrig = swapType.GetField("orig", IF);
                FJa = swapType.GetField("ja", IF);
                if (FOrig == null || FJa == null)
                {
                    L.LogWarning("[LogicReadFix] TextSwap orig/ja fields not found; fix inactive");
                    return;
                }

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
                    L.LogWarning("[LogicReadFix] static Dictionary<int, TextSwap> Swaps not found; fix inactive");
                    return;
                }

                var mEnter = AccessTools.Method(typeof(GetProperty), nameof(GetProperty.OnEnter));
                var mUpdate = AccessTools.Method(typeof(GetProperty), nameof(GetProperty.OnUpdate));
                if (mEnter == null || mUpdate == null)
                {
                    L.LogWarning("[LogicReadFix] GetProperty.OnEnter/OnUpdate not found; fix inactive");
                    return;
                }

                var harmony = new Harmony("com.blueprincezh.logicreadfix");
                var post = new HarmonyMethod(typeof(Patches).GetMethod(nameof(Patches.Postfix), BindingFlags.Static | BindingFlags.Public));
                harmony.Patch(mEnter, postfix: post);
                harmony.Patch(mUpdate, postfix: post);

                L.LogInfo($"[LogicReadFix] loaded v1.1.0 (whitelist={WhitelistPaths.Count}, container={SwapsField.Name}:{SwapsField.FieldType.Name})");
            }
            catch (Exception e)
            {
                L.LogError("[LogicReadFix] init failed, fix inactive: " + e);
            }
        }
    }

    public static class Patches
    {
        static readonly HashSet<IntPtr> IgnoredActions = new HashSet<IntPtr>();
        static readonly Dictionary<IntPtr, (int ownerId, string path)> MatchedActions = new Dictionary<IntPtr, (int, string)>(32);
        static readonly HashSet<string> LoggedFirstHits = new HashSet<string>(StringComparer.Ordinal);
        static int ErrorLogCount;

        static string GetTransformPath(Transform t)
        {
            if (t == null) return string.Empty;
            var stack = new List<string>(8);
            var cur = t;
            while (cur != null)
            {
                stack.Add(cur.name);
                cur = cur.parent;
            }
            var sb = new StringBuilder(96);
            for (int i = stack.Count - 1; i >= 0; i--)
            {
                if (sb.Length > 0) sb.Append('/');
                sb.Append(stack[i]);
            }
            return sb.ToString();
        }

        static string Trunc(string s)
        {
            if (s == null) return "";
            s = s.Replace("\r", "\\r").Replace("\n", "\\n");
            return s.Length > 48 ? s.Substring(0, 48) + "…" : s;
        }

        static bool TryGetWhitelistedPath(GetProperty action, out string fsmPath)
        {
            fsmPath = null;
            IntPtr ptr = action.Pointer;
            if (IgnoredActions.Contains(ptr)) return false;

            if (MatchedActions.TryGetValue(ptr, out var cached))
            {
                var ow = action.Owner;
                if (ow != null && ow.GetInstanceID() == cached.ownerId)
                {
                    fsmPath = cached.path;
                    return true;
                }
                MatchedActions.Remove(ptr);
            }

            if (IgnoredActions.Count > 2048) IgnoredActions.Clear();

            var tp = action.targetProperty;
            if (tp == null || tp.PropertyName != "text")
            {
                IgnoredActions.Add(ptr);
                return false;
            }

            var fsm = action.Fsm;
            GameObject owner = fsm != null ? fsm.GameObject : null;
            if (owner == null) owner = action.Owner;
            if (owner == null) return false;

            string fullPath = GetTransformPath(owner.transform);
            if (!Plugin.WhitelistPaths.Contains(fullPath))
            {
                IgnoredActions.Add(ptr);
                return false;
            }

            MatchedActions[ptr] = (owner.GetInstanceID(), fullPath);
            fsmPath = fullPath;
            return true;
        }

        public static void Postfix(GetProperty __instance)
        {
            try
            {
                if (__instance == null) return;
                if (!TryGetWhitelistedPath(__instance, out string fsmPath)) return;

                var tp = __instance.targetProperty;
                if (tp == null) return;

                var sp = tp.StringParameter;
                if (sp == null) return;
                string cur = sp.Value;
                if (string.IsNullOrEmpty(cur)) return;

                UnityEngine.Object targetObj = tp.TargetObject != null ? tp.TargetObject.Value : null;
                if (targetObj == null) targetObj = tp.targetObjectCached;
                if (targetObj == null) return;

                TMP_Text comp = targetObj.TryCast<TMP_Text>();
                if (comp == null) return;

                var swaps = Plugin.SwapsField.GetValue(null) as IDictionary;
                if (swaps == null) return;

                int compId = comp.GetInstanceID();
                if (!swaps.Contains(compId)) return;
                object swap = swaps[compId];
                if (swap == null) return;

                string ja = Plugin.FJa.GetValue(swap) as string;
                string orig = Plugin.FOrig.GetValue(swap) as string;
                if (string.IsNullOrEmpty(orig)) return;

                if (cur != ja) return;

                sp.Value = orig;
                if (LoggedFirstHits.Add(fsmPath))
                {
                    Plugin.L.LogInfo($"[LogicReadFix] first hit: path=\"{fsmPath}\" ja=\"{Trunc(cur)}\" -> orig=\"{Trunc(orig)}\"");
                }
            }
            catch (Exception ex)
            {
                if (ErrorLogCount < 5)
                {
                    ErrorLogCount++;
                    Plugin.L.LogError("[LogicReadFix] postfix error (ignored): " + ex.Message);
                }
            }
        }
    }
}
