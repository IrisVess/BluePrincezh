// BluePrinceToggleFix — 修复 BluePrinceJP 按 Ctrl 中英切换时把游戏已清空/已改写的旧文字写回屏幕的问题。
// 做法：不改 BluePrinceJP.dll 的任何字节；用 Harmony 在 BluePrinceJP.Plugin.ApplySwaps() 执行前，
// 把缓存里已经失效的条目移除。失效的定义：
//   1. 组件已被销毁；
//   2. 组件当前文字为空（游戏清掉了提示）；
//   3. 组件当前文字既不是缓存的原文、也不是缓存的译文（游戏已经换成别的文字）。
// 安全阀：如果某次切换中“当前文字对不上”的条目超过存活条目的一半，说明比较规则可能不适用，
// 这一次只移除 1、2 两类，并在日志里写警告，避免把正常条目全部清掉。
// 任何异常都只记日志，不会抛给游戏；删除本 DLL 即完全恢复原状。
using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using BepInEx;
using BepInEx.Logging;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;

namespace BluePrinceToggleFix
{
    [BepInPlugin("com.blueprincezh.togglefix", "BluePrinceToggleFix", "1.0.0")]
    [BepInDependency("com.blueprincejp.plugin", BepInDependency.DependencyFlags.SoftDependency)]
    public class Plugin : BasePlugin
    {
        internal static ManualLogSource L;
        internal static Type PluginType, SwapType;
        internal static FieldInfo ContainerField, FComp, FOrig, FJa;
        internal static int LoggedSamples;

        public override void Load()
        {
            L = Log;
            try
            {
                PluginType = AccessTools.TypeByName("BluePrinceJP.Plugin");
                if (PluginType == null) { L.LogWarning("[ToggleFix] BluePrinceJP.Plugin not found; fix inactive"); return; }
                SwapType = PluginType.GetNestedType("TextSwap", BindingFlags.Public | BindingFlags.NonPublic);
                if (SwapType == null) { L.LogWarning("[ToggleFix] TextSwap not found; fix inactive"); return; }
                const BindingFlags F = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance;
                FComp = SwapType.GetField("comp", F); FOrig = SwapType.GetField("orig", F); FJa = SwapType.GetField("ja", F);
                if (FComp == null || FOrig == null || FJa == null) { L.LogWarning("[ToggleFix] TextSwap fields not found; fix inactive"); return; }

                // 找到存放 TextSwap 的容器字段（不依赖字段名）
                foreach (var f in PluginType.GetFields(BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static | BindingFlags.Instance))
                {
                    var t = f.FieldType;
                    bool holds = t.IsGenericType && Array.IndexOf(t.GetGenericArguments(), SwapType) >= 0;
                    if (holds && (typeof(IDictionary).IsAssignableFrom(t) || typeof(IList).IsAssignableFrom(t))) { ContainerField = f; break; }
                }
                if (ContainerField == null) { L.LogWarning("[ToggleFix] swap container not found; fix inactive"); return; }

                var target = AccessTools.Method(PluginType, "ApplySwaps");
                if (target == null) { L.LogWarning("[ToggleFix] ApplySwaps not found; fix inactive"); return; }
                var harmony = new Harmony("com.blueprincezh.togglefix");
                var prefix = target.IsStatic ? nameof(Patches.PrefixStatic) : nameof(Patches.PrefixInstance);
                harmony.Patch(target, prefix: new HarmonyMethod(typeof(Patches).GetMethod(prefix, BindingFlags.Static | BindingFlags.Public)));
                L.LogInfo($"[ToggleFix] loaded v1.0.0 (container={ContainerField.Name}:{ContainerField.FieldType.Name}, static={ContainerField.IsStatic}, ApplySwaps static={target.IsStatic})");
            }
            catch (Exception e) { L.LogError("[ToggleFix] init failed, fix inactive: " + e); }
        }
    }

    public static class Patches
    {
        public static void PrefixStatic() { Clean(null); }
        public static void PrefixInstance(object __instance) { Clean(__instance); }

        enum State { Ok, Destroyed, Empty, Mismatch }

        static State Inspect(object swap, out string cur)
        {
            cur = null;
            object comp = Plugin.FComp.GetValue(swap);
            if (comp == null) return State.Destroyed;
            try
            {
                var uo = comp as UnityEngine.Object;
                if (!ReferenceEquals(uo, null) && uo == null) return State.Destroyed;   // Unity 重载的 ==：已销毁时为 true
                var tmp = comp as TMPro.TMP_Text;
                if (tmp != null) cur = tmp.text;
                else
                {
                    var p = comp.GetType().GetProperty("text");
                    if (p == null) return State.Ok;                      // 不认识的组件类型：不动
                    cur = p.GetValue(comp) as string;
                }
            }
            catch { return State.Destroyed; }                           // 代理对象已回收
            if (string.IsNullOrEmpty(cur)) return State.Empty;
            var orig = Plugin.FOrig.GetValue(swap) as string;
            var ja = Plugin.FJa.GetValue(swap) as string;
            if (cur == orig || cur == ja) return State.Ok;
            return State.Mismatch;
        }

        static void Clean(object instance)
        {
            try
            {
                var container = Plugin.ContainerField.GetValue(Plugin.ContainerField.IsStatic ? null : instance);
                if (container == null) return;

                // 先统计，再决定删除哪些（安全阀需要总数）
                var entries = new List<(object key, int index, State st, string cur)>();
                if (container is IDictionary dict)
                {
                    foreach (DictionaryEntry de in dict)
                    {
                        if (de.Value == null) continue;
                        var st = Inspect(de.Value, out var cur);
                        entries.Add((de.Key, -1, st, cur));
                    }
                }
                else if (container is IList list)
                {
                    for (int i = 0; i < list.Count; i++)
                    {
                        if (list[i] == null) continue;
                        var st = Inspect(list[i], out var cur);
                        entries.Add((null, i, st, cur));
                    }
                }
                else return;

                int destroyed = 0, empty = 0, mismatch = 0, live = 0;
                foreach (var e in entries)
                {
                    if (e.st == State.Destroyed) destroyed++;
                    else { live++; if (e.st == State.Empty) empty++; else if (e.st == State.Mismatch) mismatch++; }
                }
                bool trustMismatch = mismatch * 2 <= live;
                if (!trustMismatch)
                    Plugin.L.LogWarning($"[ToggleFix] mismatch {mismatch}/{live} > 50%: this time only removing destroyed/empty entries");

                // 删除：字典按键删；列表从后往前删，下标不会错位
                var toRemove = new List<(object key, int index)>();
                foreach (var e in entries)
                {
                    bool kill = e.st == State.Destroyed || e.st == State.Empty || (e.st == State.Mismatch && trustMismatch);
                    if (!kill) continue;
                    toRemove.Add((e.key, e.index));
                    if (e.st == State.Mismatch && Plugin.LoggedSamples < 10)
                    {
                        Plugin.LoggedSamples++;
                        var c = e.cur ?? "";
                        Plugin.L.LogInfo("[ToggleFix] drop changed text: " + (c.Length > 40 ? c.Substring(0, 40) + "…" : c).Replace("\n", "\\n"));
                    }
                }
                if (container is IDictionary d2) foreach (var r in toRemove) d2.Remove(r.key);
                else if (container is IList l2)
                {
                    toRemove.Sort((a, b) => b.index.CompareTo(a.index));
                    foreach (var r in toRemove) l2.RemoveAt(r.index);
                }
                Plugin.L.LogInfo($"[ToggleFix] before toggle: total={entries.Count} removed={toRemove.Count} (destroyed={destroyed}, empty={empty}, changed={(trustMismatch ? mismatch : 0)})");
            }
            catch (Exception ex)
            {
                Plugin.L.LogError("[ToggleFix] clean failed (toggle continues unchanged): " + ex.Message);
            }
        }
    }
}
