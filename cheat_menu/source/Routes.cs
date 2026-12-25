// 室外 / 自录路线：不直接跳到终点，而是带着玩家沿真实路线快速经过沿途的触发盒，
// 让游戏自己按顺序切换远近景（纸片树 -> 真树）、音乐和地名。
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using BepInEx;
using HutongGames.PlayMaker;
using Il2CppInterop.Runtime.Attributes;
using UnityEngine;
using FPC = UnityStandardAssets.Characters.FirstPerson.FirstPersonController;

namespace BluePrinceCheatMenu
{
    internal sealed class RouteNode
    {
        public string Id, Parent, Label, Needs;   // Label 为空 = 只是路过；Needs = 触发盒分组，没解锁时是关着的
        public string[] On, Off;                  // 到达后必须开着 / 关着的景物（用场景数据模拟走一遍得到）
        public Vector3 Pos;                       // 玩家站立时的坐标（脚底 + 1.08）
        public RouteNode(string id, string parent, float x, float y, float z, string label = null, string needs = null, string[] on = null, string[] off = null)
        { Id = id; Parent = parent; Pos = new Vector3(x, y, z); Label = label; Needs = needs; On = on; Off = off; }
    }

    internal static class RouteMap
    {
        private const string East = "TERRAIN/EAST SECTOR/", Camp = "TERRAIN/EAST SECTOR/_CAMPSITE/", Under = "UNDERGROUND/";
        private static readonly string[] CampOn = { East + "_APPLE ORCHARD/Back Orchard (cull)", Camp + "FAR CULL", Camp + "CAMPSITE SOUTH CULL" };
        private static readonly string[] CampOff = { Camp + "Camp South FAKE" };

        // 以门厅为根的一棵树。地面高度取自场景的地面模型；开/关触发盒按走路的顺序穿过。
        public static readonly List<RouteNode> All = Build();

        private static List<RouteNode> Build()
        {
            var l = new List<RouteNode>
            {
                new RouteNode("hall", null, 35f, 1.1f, 17f),
                new RouteNode("steps", "hall", 35f, 0.7f, 2f),
                new RouteNode("yard", "steps", 36f, -1.0f, -9f),
                new RouteNode("fountain", "yard", 36.2f, -1.0f, -22.6f, "前院喷泉"),
                new RouteNode("w1", "yard", 21f, -1.0f, -12f),
                new RouteNode("westgate", "w1", 13.2f, -1.0f, -12f, "西门"),
                new RouteNode("w2", "westgate", 8f, -1.1f, -10f),
                new RouteNode("w3", "w2", -4f, -1.2f, -9.5f),
                new RouteNode("w4", "w3", -14.5f, -0.65f, -10.5f),
                new RouteNode("w5", "w4", -17f, -0.9f, -4f),
                new RouteNode("westpath", "w5", -27.5f, -0.3f, 5.8f, "西侧小径（室外房门口）", null, new[] { "Standalone Rooms/Standalone Culling" }),
                new RouteNode("e1", "yard", 48f, -1.06f, -11f),
                new RouteNode("maingate", "e1", 63f, -1.25f, -7f, "庄园大门"),
                new RouteNode("e3", "maingate", 67f, -1.26f, -5.2f),
                new RouteNode("e4", "e3", 71f, -1.28f, -4f),
                new RouteNode("e5", "e4", 80f, -1.35f, -2.5f),
                new RouteNode("drive", "e5", 92.5f, -1.7f, -1.5f),
                new RouteNode("grottodoor", "drive", 92.5f, -1.8f, 12f),
                new RouteNode("grotto", "grottodoor", 92.3f, -3.4f, 32.3f, "黑桥岩洞", "Cull - Grotto (once revealed)", new[] { East + "_GROTTO" }),
                new RouteNode("court1", "grotto", 92.5f, -2.6f, 45f),
                new RouteNode("court2", "court1", 92.5f, -1.6f, 64f),
                new RouteNode("ruins", "court2", 83.9f, 2.6f, 100.1f, "奥林迪亚遗迹", "Cull - Court Cliff (once revealed)", new[] { East + "_COURT CLIFF", East + "_COURT CLIFF/ORINDIAN RUINS" }),
                new RouteNode("e6", "drive", 104f, -2.6f, -3f),
                new RouteNode("e7", "e6", 112f, -3.5f, -1.5f),
                new RouteNode("e8", "e7", 118f, -4.0f, 3f),
                new RouteNode("e9", "e8", 128f, -4.9f, 7f),
                new RouteNode("campgate", "e9", 140f, -5.4f, 4f),
                new RouteNode("camp", "campgate", 140.2f, -6.87f, -18.5f, "营地帐篷", null, CampOn, CampOff),
                new RouteNode("orchardgate", "camp", 156.1f, -3.68f, -25.8f, "苹果园大门", null, CampOn, CampOff),
                new RouteNode("orchard1", "orchardgate", 168f, -3.68f, -32f),
                new RouteNode("shed", "orchard1", 189.1f, -3.56f, -36.2f, "苹果园小屋", null, CampOn, CampOff),
                new RouteNode("cave1", "campgate", 163f, -3.5f, 3.5f),
                new RouteNode("cave", "cave1", 178.4f, -2.9f, 1.4f, "宝石洞窟", "Cull - Gemstone Cavern (once revealed)", new[] { East + "_GEM CAVE", Camp + "FAR CULL", Camp + "CAMPSITE SOUTH CULL" }, CampOff),
            };
            // 下面几条由地面模型自动寻路得到
            string cliffTop = Chain(l, "e1", "cl", null, null, null, 49.5f, -1.07f, -14f, 49.5f, -1.1f, -16f, 56f, -1.13f, -22.5f, 57.5f, -1.71f, -24f, 57.5f, -2.83f, -26f, 58f, -3.15f, -26.5f, 58f, -3.93f, -27.5f);
            Chain(l, cliffTop, "cb", "悬崖楼梯下", null, null, 57.5f, -3.96f, -28f, 57.5f, -4.82f, -30f, 57.5f, -4.82f, -32f, 56.5f, -5.25f, -34f, 55.5f, -5.94f, -35f, 55.5f, -6.34f, -35.5f, 55.5f, -6.44f, -43.5f, 57f, -6.46f, -45f);
            string landing = Chain(l, cliffTop, "ld", null, null, null, 56.5f, -4.82f, -29f, 54f, -4.82f, -31f, 53.5f, -5.25f, -31f, 52.5f, -5.95f, -32f);
            Chain(l, landing, "tn", "悬崖隧道（蓝门前）", null, new[] { "TERRAIN/SOUTH SECTOR/_CLIFF AREA/_CLIFF TO CULL", "TERRAIN/SOUTH SECTOR/_CLIFF AREA/_CLIFF TO CULL/DRIVE TUNNEL" },
                52.5f, -6.25f, -31f, 56.5f, -6.24f, -27.5f, 60f, -6.22f, -27f, 64f, -6.27f, -23f, 66.5f, -6.4f, -21.5f, 67.5f, -7f, -19f, 67.5f, -7.99f, -16.5f, 69f, -7.82f, -13.5f, 69f, -8.54f, 49.5f, 68f, -8.57f, 52.5f, 66.5f, -8.57f, 54f);
            Chain(l, landing, "bs", "地下室", "Cull - cliff joint (once revealed)", new[] { Under + "Basement/_CULLABLE - basement", Under + "Ramp Joint (Cullable)", Under + "Below Foundation (Cullable)" },
                52f, -6.17f, -32f, 49f, -6.35f, -32f, 47.5f, -6.42f, -33.5f, 46f, -6.49f, -34f, 45f, -6.6f, -32.5f, 44f, -6.87f, -29.5f, 44f, -7.34f, -23.5f, 48.5f, -7.58f, -19f, 49.5f, -7.43f, -16.5f, 49.5f, -7.5f, -7f, 51.5f, -7.52f, -3f, 51.5f, -8.87f, 28.5f, 50f, -8.91f, 30f, 50f, -9.19f, 36.5f, 48.5f, -9.56f, 38f, 46f, -9.24f, 38.5f, 36.5f, -9.3f, 48f, 36f, -9.73f, 53f, 34.5f, -9.87f, 54.5f);
            string pit = Chain(l, "yard", "wl", null, "Cull - Well Topside (once revealed)", null, 36.5f, -1.1f, -16.5f, 34.5f, -2.14f, -17.5f, 34f, -3.33f, -19.5f, 35f, -3.9f, -20f, 36f, -4.97f, -18.5f, 35f, -5.83f, -17.5f, 34f, -6.62f, -18.5f, 34f, -7.25f, -19.5f, 35f, -7.86f, -20f, 36f, -8.97f, -18.5f, 35f, -9.86f, -17.5f, 33.5f, -10.37f, -18.5f, 31.5f, -9.99f, -19.5f, 23.5f, -10.04f, -19f, 21f, -11.43f, -18f, 19f, -13.13f, -16f, 15.5f, -13.01f, -12.5f, 10.5f, -11.94f, -12.5f, 7f, -12.15f, -11f, 1.5f, -12.11f, -11f, -4.5f, -12.05f, -5f);
            Chain(l, pit, "cd", "蜡烛室", "Cull - Well Topside (once revealed)", new[] { Under + "Candle Room/_CULLABLE - candle room" }, -6f, -12.05f, -2.5f, -10.5f, -12.06f, 2f, -15f, -12.23f, 2.5f);
            Chain(l, pit, "ct", "地下墓穴", "Cull - Well Topside (once revealed)", new[] { Under + "Catacomb/_CULLABLE - catacomb" }, -7f, -12.05f, -1f, -10.5f, -12.06f, 2.5f, -10.5f, -12.69f, 21f, -11.5f, -12.77f, 23.5f, -12f, -12.89f, 27.5f, -14.5f, -12.92f, 30.5f, -15.5f, -12.03f, 32f, -15.5f, -12.02f, 38.5f, -25f, -12.02f, 48f);
            return l;
        }

        private static string Chain(List<RouteNode> l, string parent, string prefix, string label, string needs, string[] on, params float[] xyz)
        {
            for (int i = 0; i + 2 < xyz.Length; i += 3)
            {
                bool last = i + 3 >= xyz.Length;
                string id = prefix + (i / 3);
                l.Add(new RouteNode(id, parent, xyz[i], xyz[i + 1], xyz[i + 2], last ? label : null, last ? needs : null, last ? on : null));
                parent = id;
            }
            return parent;
        }

        public static RouteNode Get(string id)
        {
            foreach (var n in All) if (n.Id == id) return n;
            return null;
        }

        private static List<RouteNode> ToRoot(RouteNode n)
        {
            var l = new List<RouteNode>();
            while (n != null) { l.Add(n); n = n.Parent == null ? null : Get(n.Parent); }
            return l;
        }

        // 树上两点之间的路线（含两端）
        public static List<Vector3> Path(RouteNode from, RouteNode to)
        {
            var a = ToRoot(from); var b = ToRoot(to);
            int i = a.Count - 1, j = b.Count - 1;
            while (i > 0 && j > 0 && a[i - 1] == b[j - 1]) { i--; j--; }
            var r = new List<Vector3>();
            for (int k = 0; k <= i; k++) r.Add(a[k].Pos);
            for (int k = j - 1; k >= 0; k--) r.Add(b[k].Pos);
            return r;
        }

        public static RouteNode Nearest(Vector3 p, float max)
        {
            RouteNode best = null; float bd = max;
            foreach (var n in All)
            {
                float d = Vector3.Distance(n.Pos, p);
                if (d < bd) { bd = d; best = n; }
            }
            return best;
        }
    }

    internal sealed class SavedRoute { public string Name; public List<Vector3> Points = new List<Vector3>(); }

    public partial class CheatMenuBehaviour
    {
        private List<Vector3> _rtPath;
        private int _rtSeg;
        private bool _rtActive, _rtSettle, _rtReturning, _rtYCheck, _rtExact;
        private int _rtSettleFrames;
        private string _rtLabel;
        private RouteNode _rtDest;
        private Quaternion _rtRot;
        private Transform _rtPlayer; private FPC _rtFpc; private CharacterController _rtCC;
        private int _rtSteps = int.MinValue;
        private List<Vector3> _rtDone;            // 上一次走到的路线（从自录地点回来时倒着走）
        private Action _rtThen;                   // 走完后接着做的事
        private Action _afterLand;                // 室内传送落地后接着做的事
        private readonly List<Bounds> _rtThin = new List<Bounds>();
        private Texture2D _rtBlack;

        private bool _recOn; private readonly List<Vector3> _rec = new List<Vector3>();
        private string _recName = "";
        private List<SavedRoute> _saved;
        private Vector2 _routeScroll = Vector2.zero;
        private static string RouteFile => System.IO.Path.Combine(Paths.ConfigPath, "BluePrinceCheatMenu_routes.txt");

        private static bool InHouse(Vector3 p) => p.x > 10f && p.x < 60f && p.z > 10f && p.z < 100f && p.y > -3f;

        private static FsmInt StepsVar()
        {
            var go = GameObject.Find("__SYSTEM/HUD/Steps");
            if (go == null) return null;
            foreach (var f in go.GetComponents<PlayMakerFSM>())
                if (f != null && f.FsmName == "Steps Manager") return f.FsmVariables?.GetFsmInt("STEPS");
            return null;
        }

        // 这个根物体的名字里本来就带「/」，不能按路径去找，只能逐个比对根物体的名字
        private static Transform CullRoot() => SceneRoot("CULL GRID - GROUNDS/UNDERGROUND");

        private static Transform SceneRoot(string name)
        {
            var roots = UnityEngine.SceneManagement.SceneManager.GetActiveScene().GetRootGameObjects();
            if (roots != null)
                for (int i = 0; i < roots.Count; i++)
                    if (roots[i] != null && roots[i].name == name) return roots[i].transform;
            var go = GameObject.Find("/" + name);
            return go != null ? go.transform : null;
        }

        // 到达后核对该有的景物；触发盒漏掉的在这里补上，并写进日志
        [HideFromIl2Cpp]
        private static void VerifyScenery(RouteNode n)
        {
            if (n == null) return;
            var fixedList = new List<string>();
            foreach (var on in new[] { true, false })
            {
                var list = on ? n.On : n.Off;
                if (list == null) continue;
                foreach (var p in list)
                {
                    var g = FindByScenePath(p);
                    if (g == null) { fixedList.Add("找不到 " + p); continue; }
                    if (g.activeSelf == on) continue;
                    g.SetActive(on); fixedList.Add((on ? "补开 " : "补关 ") + p.Substring(p.LastIndexOf('/') + 1));
                }
            }
            Plugin.AddLog($"景物核对 {n.Label}: " + (fixedList.Count == 0 ? "全部正常" : string.Join("，", fixedList)));
        }

        private void LockSteps()
        {
            try { var v = StepsVar(); if (v != null && _rtSteps == int.MinValue) { _rtSteps = v.Value; v.Value = 999; } } catch { }
        }

        private void RestoreSteps()
        {
            try
            {
                if (_rtSteps == int.MinValue) return;
                var v = StepsVar(); if (v != null) v.Value = _rtSteps;
                foreach (var f in GameObject.Find("__SYSTEM/HUD/Steps").GetComponents<PlayMakerFSM>())
                    if (f != null && f.FsmName == "Steps Manager") { try { f.SendEvent("Update"); } catch { } }
            }
            catch { }
            _rtSteps = int.MinValue;
        }

        // 从现在的位置回到门厅的路线；在屋里返回 null，由调用方直接用室内传送
        [HideFromIl2Cpp]
        private List<Vector3> PathToHall(Vector3 p)
        {
            if (InHouse(p)) return null;
            if (_rtDone != null && _rtDone.Count > 1 && InHouse(_rtDone[0]) && Vector3.Distance(_rtDone[_rtDone.Count - 1], p) < 25f && RouteMap.Nearest(p, 12f) == null)
            {
                var r = new List<Vector3>(_rtDone); r.Reverse(); return r;
            }
            var n = RouteMap.Nearest(p, p.y < -6f ? 12f : 40f);   // 地下只认路线附近，免得隔着地面选错
            return n == null ? null : RouteMap.Path(n, RouteMap.Get("hall"));
        }

        [HideFromIl2Cpp]
        private void GoOutdoor(RouteNode dest)
        {
            if (_rtActive) { Plugin.AddLog("正在路上，请稍等"); return; }
            if (dest.Needs != null)
            {
                var root = CullRoot();
                var g = root != null ? root.Find(dest.Needs) : null;
                if (g == null || !g.gameObject.activeInHierarchy) { Plugin.AddLog($"去不了{dest.Label}：这个存档里还没解锁"); return; }
            }
            var pl = ResolvePlayerRoot(out _, out _);
            if (pl == null) { Plugin.AddLog("传送失败: 找不到玩家（还没进入庄园？）"); return; }
            var here = pl.position;
            var near = InHouse(here) ? null : RouteMap.Nearest(here, here.y < -6f ? 12f : 40f);
            if (near != null) StartRoute(RouteMap.Path(near, dest), dest.Label, false, null, dest);
            else ViaHall(() => StartRoute(RouteMap.Path(RouteMap.Get("hall"), dest), dest.Label, false, null, dest));
        }

        [HideFromIl2Cpp]
        private void GoSaved(SavedRoute r)
        {
            if (_rtActive) { Plugin.AddLog("正在路上，请稍等"); return; }
            var pl = ResolvePlayerRoot(out _, out _);
            if (pl == null) { Plugin.AddLog("传送失败: 找不到玩家（还没进入庄园？）"); return; }
            Action go = () => StartRoute(new List<Vector3>(r.Points), r.Name, true, null);
            var back = PathToHall(pl.position);
            if (back != null) StartRoute(back, "门厅", true, () => ViaHall(go)); else ViaHall(go);
        }

        // 先用室内传送落到门厅，再继续
        [HideFromIl2Cpp]
        private void ViaHall(Action then)
        {
            _afterLand = then;
            TeleportEntranceHallDirect();
            if (_tpHoldFrames <= 0) _afterLand = null;   // 没能出发
        }

        [HideFromIl2Cpp]
        private void StartRoute(List<Vector3> path, string label, bool exact, Action then, RouteNode dest = null)
        {
            if (_recOn) { _recOn = false; Plugin.AddLog("传送前已停止录制"); }
            if (!BeginTeleport()) return;
            _tpHasOrigin = false;
            _rtPlayer = ResolvePlayerRoot(out _rtFpc, out _rtCC);
            if (_rtPlayer == null || path == null || path.Count < 1) return;
            _rtPath = path; _rtSeg = 0; _rtLabel = label; _rtExact = exact; _rtThen = then; _rtDest = dest; _rtRot = _rtPlayer.rotation;
            _rtSettle = false; _rtReturning = false; _rtYCheck = _rtFpc != null && _rtFpc.EnableYCheck;
            _rtThin.Clear();
            foreach (var root in new[] { CullRoot(), SceneRoot("GRID GROUNDS") })
            {
                if (root == null) continue;
                foreach (var b in root.GetComponentsInChildren<BoxCollider>(true))
                {
                    if (b == null || !b.isTrigger) continue;
                    var bd = b.bounds;
                    if (Mathf.Min(bd.extents.x, bd.extents.z) < 1.6f) _rtThin.Add(bd);
                }
            }
            if (_rtThin.Count < 30) { Plugin.AddLog($"传送取消：触发盒只找到 {_rtThin.Count} 个，路线会加载不全"); return; }
            LockSteps();
            if (_showWindow) ToggleWindow();
            _rtActive = true;
            Plugin.AddLog($"出发: {label}（{path.Count} 个路点，薄触发盒 {_rtThin.Count}）");
        }

        private void FixedUpdate()
        {
            if (!_rtActive || _rtSettle) return;
            try
            {
                if (_rtPlayer == null) { EndRoute(false); return; }
                HoldPlayer();
                var pos = _rtPlayer.position; var target = _rtPath[_rtSeg];
                // 靠近薄触发盒时一步 0.35 米，保证每个都踩到；其余地方走快些
                float step = 1.5f;
                foreach (var b in _rtThin) if (b.SqrDistance(pos) < 6.25f) { step = 0.35f; break; }
                pos = Vector3.MoveTowards(pos, target, step);
                _rtPlayer.position = pos;
                // 面朝前进方向，让沿途的画面是往前看的；到达后还原原来的朝向
                var dir = target - pos; dir.y = 0f;
                if (dir.sqrMagnitude > 4f) _rtPlayer.rotation = Quaternion.Slerp(_rtPlayer.rotation, Quaternion.LookRotation(dir), 0.15f);
                try { Physics.SyncTransforms(); } catch { }
                if ((pos - target).sqrMagnitude < 0.0004f && ++_rtSeg >= _rtPath.Count) { _rtSettle = true; _rtSettleFrames = 0; }
            }
            catch (Exception e) { Plugin.AddLog("路线中断: " + e.Message); EndRoute(false); }
        }

        private void HoldPlayer()
        {
            if (_rtFpc != null)
            {
                if (_rtFpc.enabled) _rtFpc.enabled = false;
                _rtFpc.EnableYCheck = false;
                ZeroFpcVelocity(_rtFpc);
                try { if (_rtFpc.Pather != null) { _rtFpc.Pather.TargetPath = null; _rtFpc.Pather.State = BluePrince.Pathways.PathwayFollowerState.NONE; } } catch { }
            }
            // 触发盒靠 CharacterController 感应，必须开着
            if (_rtCC != null && !_rtCC.enabled) _rtCC.enabled = true;
        }

        // 到终点后等地面加载好再松手（由 LateUpdate 调用）
        private void RouteSettle()
        {
            if (!_rtActive || !_rtSettle) return;
            try
            {
                HoldPlayer();
                var end = _rtPath[_rtPath.Count - 1];
                _rtPlayer.position = end;
                try { Physics.SyncTransforms(); } catch { }
                _rtSettleFrames++;
                if (_rtSettleFrames == 3 && !_rtReturning) VerifyScenery(_rtDest);
                if (_rtSettleFrames < 6) return;
                if (InHouse(end)) { bool back = _rtReturning; EndRoute(true); if (back) TeleportEntranceHallDirect(); return; }   // 门厅由室内传送负责落地
                var foot = new Vector3(end.x, end.y - 1.08f, end.z);
                bool ok; Vector3 land;
                if (_rtExact) ok = TryProbeFloor(end.x, end.z, foot.y, foot.y - 1.2f, foot.y + 0.6f, 1.6f, 3.5f, false, 0.55f, _rtPlayer, false, out land);
                else
                {
                    ok = TryFindSafeLandingPos(foot, foot.y, null, TeleportMode.Outdoor, _rtPlayer, out land, out bool clear);
                    ok = ok && Mathf.Abs(land.y - end.y) < 1.5f;   // 高度差太大说明踩到了别的东西（水底、屋顶）
                }
                if (ok) { _rtPlayer.position = land; try { Physics.SyncTransforms(); } catch { } EndRoute(true); return; }
                if (_rtSettleFrames < 120) return;
                if (!_rtReturning)
                {
                    Plugin.AddLog($"{_rtLabel}：终点没有合适的地面，原路返回门厅");
                    _rtPath = PathToHall(end) ?? RouteMap.Path(RouteMap.Get("hall"), RouteMap.Get("hall")); _rtSeg = 0; _rtSettle = false; _rtReturning = true; _rtThen = null;
                    return;
                }
                EndRoute(false);
            }
            catch (Exception e) { Plugin.AddLog("落地中断: " + e.Message); EndRoute(false); }
        }

        private void EndRoute(bool ok)
        {
            _rtActive = false; _rtSettle = false;
            RestoreSteps();
            try { if (_rtPlayer != null) _rtPlayer.rotation = _rtRot; } catch { }
            try { if (_rtCC != null) _rtCC.enabled = true; } catch { }
            try { if (_rtFpc != null) { ZeroFpcVelocity(_rtFpc); _rtFpc.EnableYCheck = _rtYCheck; if (!_showWindow) _rtFpc.enabled = true; else { _pausedFpc = _rtFpc; _savedFpcEnabled = true; } } } catch { }
            var then = _rtThen; _rtThen = null;
            if (ok)
            {
                _rtDone = _rtReturning ? null : _rtPath;
                var p = _rtPlayer != null ? _rtPlayer.position : Vector3.zero;
                Plugin.AddLog($"到达: {(_rtReturning ? "门厅" : _rtLabel)} @ ({p.x:F1}, {p.y:F1}, {p.z:F1})");
                _tpToastText = _rtReturning ? $"去不了{_rtLabel}，已回到门厅" : $"已到达 {_rtLabel}";
                _tpToastUntil = Time.unscaledTime + 3f;
                if (then != null) then();
            }
            else
            {
                _rtDone = null;
                Plugin.AddLog("路线没走完，直接送回门厅");
                TeleportEntranceHallDirect();
            }
        }

        private void ResetRoutes()
        {
            _rtActive = false; _rtSettle = false; _rtThen = null; _afterLand = null; _rtDone = null; _recOn = false; _rtSteps = int.MinValue;
            DropPics();
            _rtPlayer = null; _rtFpc = null; _rtCC = null;
        }

        // ---- 途中画面：几张静止的沿途照片慢慢淡入淡出，不播放高速移动，避免头晕 ----
        private Texture2D _picOld, _picNew;
        private bool _veilOn;
        private float _picTime, _veilStart, _veilEnd = -1f;
        private const float PicEvery = 1.1f, PicFade = 0.7f, VeilOut = 0.8f, VeilDim = 0.28f;

        // 在画遮罩之前调用：这时屏幕缓冲里还是游戏本帧的画面
        private static Texture2D GrabScreen(Texture2D reuse)
        {
            int w = Screen.width, h = Screen.height;
            if (reuse == null || reuse.width != w || reuse.height != h)
            {
                if (reuse != null) UnityEngine.Object.Destroy(reuse);
                reuse = new Texture2D(w, h, TextureFormat.RGB24, false);
            }
            reuse.ReadPixels(new Rect(0f, 0f, w, h), 0, 0);
            reuse.Apply();
            return reuse;
        }

        private void DropPics()
        {
            if (_picOld != null) UnityEngine.Object.Destroy(_picOld);
            if (_picNew != null) UnityEngine.Object.Destroy(_picNew);
            _picOld = null; _picNew = null; _veilOn = false; _veilEnd = -1f;
        }

        // 返回 true 表示途中，其他界面不用画
        private bool DrawRouteCurtain()
        {
            bool busy = _rtActive || (_afterLand != null && _tpHoldFrames > 0);
            if (!busy && !_veilOn) return false;
            if (Event.current == null || Event.current.type != EventType.Repaint) return busy;
            float now = Time.unscaledTime;
            var full = new Rect(0f, 0f, Screen.width, Screen.height);
            var keep = GUI.color;
            try
            {
                if (_rtBlack == null) _rtBlack = MakeTex(Color.black);
                if (busy)
                {
                    _veilEnd = -1f;
                    if (!_veilOn)
                    {
                        _picNew = GrabScreen(_picNew);
                        _veilOn = true; _veilStart = now; _picTime = now;
                    }
                    else if (_rtActive && !_rtSettle && now - _picTime > PicEvery && _rtPlayer != null)
                    {
                        // 镜头卡在墙里、水里时不拍，等下一个空旷的位置
                        var p = _rtPlayer.position;
                        if (IsCapsuleClear(new Vector3(p.x, p.y - 1.08f, p.z), _rtPlayer))
                        {
                            var t = _picOld; _picOld = _picNew; _picNew = GrabScreen(t);
                            _picTime = now;
                        }
                    }
                }
                else if (_veilEnd < 0f) _veilEnd = now + VeilOut;

                float veil = busy ? 1f : Mathf.Clamp01((_veilEnd - now) / VeilOut);
                veil = veil * veil * (3f - 2f * veil);
                if (!busy && veil <= 0f) { DropPics(); return false; }

                float k = Mathf.Clamp01((now - _picTime) / PicFade); k = k * k * (3f - 2f * k);
                if (_picOld != null && k < 1f)
                {
                    GUI.color = new Color(1f, 1f, 1f, veil); GUI.DrawTexture(full, _picOld);
                    GUI.color = new Color(1f, 1f, 1f, veil * k); GUI.DrawTexture(full, _picNew);
                }
                else { GUI.color = new Color(1f, 1f, 1f, veil); GUI.DrawTexture(full, _picNew); }
                GUI.color = new Color(1f, 1f, 1f, veil * VeilDim * Mathf.Clamp01((now - _veilStart) / 0.6f));
                GUI.DrawTexture(full, _rtBlack);
                GUI.color = keep;
                if (busy)
                {
                    EnsureStyles();
                    GUI.Box(new Rect(Screen.width * 0.5f - 180f, Screen.height - 90f, 360f, 32f), $"正在前往 {_rtLabel ?? "目的地"} …", _hudStyle);
                }
            }
            catch (Exception e)
            {
                // 截图不可用时退回纯黑，不影响传送
                Plugin.L?.LogWarning("[CheatMenu] 途中画面: " + e.Message);
                GUI.color = keep;
                if (busy && _rtBlack != null) GUI.DrawTexture(full, _rtBlack);
                if (!busy) DropPics();
            }
            finally { GUI.color = keep; }
            return busy;
        }

        // ---- 录路线 ----
        private void RecordTick()
        {
            if (!_recOn || _rtActive || _tpHoldFrames > 0) return;
            var gm = GridManager.Instance; if (gm == null || gm.TargetPlayer == null) return;
            var pl = ResolvePlayerRoot(out _, out _); if (pl == null) return;
            var p = pl.position;
            if (_rec.Count > 0 && Vector3.Distance(_rec[_rec.Count - 1], p) > 12f) { _recOn = false; Plugin.AddLog("录制停止：位置突然跳变（电梯、过场或传送）。请改录能一路走到的地方"); return; }
            if (_rec.Count == 0 || Vector3.Distance(_rec[_rec.Count - 1], p) > 0.6f) _rec.Add(p);
        }

        private void RecordStart()
        {
            var pl = ResolvePlayerRoot(out _, out _);
            if (pl == null) { Plugin.AddLog("还没进入庄园"); return; }
            var p = pl.position;
            if (!(p.x > 30f && p.x < 40f && p.z > 7f && p.z < 20f && p.y > -1f)) { Plugin.AddLog("请先站在门厅里再开始录（可以点「回门厅」）"); return; }
            _rec.Clear(); _recOn = true;
            Plugin.AddLog("开始录制：正常走到目的地，再按 F10 点「录完保存」");
        }

        private void RecordSave()
        {
            _recOn = false;
            if (_rec.Count < 5) { Plugin.AddLog("路线太短，没有保存"); return; }
            LoadRoutes();
            string name = (_recName ?? "").Replace("\t", " ").Replace("\n", " ").Trim();
            if (name.Length == 0) name = "地点 " + (_saved.Count + 1);
            _saved.RemoveAll(x => x.Name == name);
            _saved.Add(new SavedRoute { Name = name, Points = new List<Vector3>(_rec) });
            SaveRoutes(); _rec.Clear(); _recName = "";
            Plugin.AddLog("已保存路线: " + name);
        }

        private void LoadRoutes()
        {
            if (_saved != null) return;
            _saved = new List<SavedRoute>();
            try
            {
                if (!File.Exists(RouteFile)) return;
                foreach (var line in File.ReadAllLines(RouteFile, Encoding.UTF8))
                {
                    int t = line.IndexOf('\t'); if (t <= 0) continue;
                    var r = new SavedRoute { Name = line.Substring(0, t) };
                    foreach (var s in line.Substring(t + 1).Split(';'))
                    {
                        var c = s.Split(','); if (c.Length != 3) continue;
                        r.Points.Add(new Vector3(float.Parse(c[0], CultureInfo.InvariantCulture), float.Parse(c[1], CultureInfo.InvariantCulture), float.Parse(c[2], CultureInfo.InvariantCulture)));
                    }
                    if (r.Points.Count > 1) _saved.Add(r);
                }
            }
            catch (Exception e) { Plugin.AddLog("读取路线失败: " + e.Message); }
        }

        private void SaveRoutes()
        {
            try
            {
                var sb = new StringBuilder();
                foreach (var r in _saved)
                {
                    sb.Append(r.Name).Append('\t');
                    for (int i = 0; i < r.Points.Count; i++)
                    {
                        var p = r.Points[i]; if (i > 0) sb.Append(';');
                        sb.Append(p.x.ToString("0.00", CultureInfo.InvariantCulture)).Append(',').Append(p.y.ToString("0.00", CultureInfo.InvariantCulture)).Append(',').Append(p.z.ToString("0.00", CultureInfo.InvariantCulture));
                    }
                    sb.Append('\n');
                }
                File.WriteAllText(RouteFile, sb.ToString(), new UTF8Encoding(false));
            }
            catch (Exception e) { Plugin.AddLog("保存路线失败: " + e.Message); }
        }

        private void DrawRoutesPage()
        {
            LoadRoutes();
            GUILayout.Label("沿真实路线过去，几秒就到，不扣步数。没解锁的入口去不了。", _labelStyle, Array.Empty<GUILayoutOption>());
            GUILayout.BeginHorizontal(Array.Empty<GUILayoutOption>());
            if (!_recOn)
            {
                if (GUILayout.Button("从门厅开始录路线", _btnStyle, new[] { GUILayout.Height(26f) })) RecordStart();
            }
            else
            {
                GUILayout.Label($"录制中 {_rec.Count} 点，名字：", _labelStyle, new[] { GUILayout.Width(150f) });
                _recName = GUILayout.TextField(_recName ?? "", _tfStyle, Array.Empty<GUILayoutOption>());
                if (GUILayout.Button("录完保存", _btnActiveStyle, new[] { GUILayout.Width(90f), GUILayout.Height(26f) })) RecordSave();
                if (GUILayout.Button("放弃", _btnStyle, new[] { GUILayout.Width(60f), GUILayout.Height(26f) })) { _recOn = false; _rec.Clear(); }
            }
            GUILayout.EndHorizontal();
            _routeScroll = GUILayout.BeginScrollView(_routeScroll, _boxStyle, new[] { GUILayout.Height(370f) });
            foreach (var n in RouteMap.All)
                if (n.Label != null && GUILayout.Button("[" + (n.Pos.y < -9f ? "地下" : "室外") + "]  " + n.Label, _btnStyle, new[] { GUILayout.Height(27f) })) GoOutdoor(n);
            SavedRoute del = null;
            foreach (var r in _saved)
            {
                GUILayout.BeginHorizontal(Array.Empty<GUILayoutOption>());
                if (GUILayout.Button("[自录]  " + r.Name, _btnStyle, new[] { GUILayout.Height(27f) })) GoSaved(r);
                if (GUILayout.Button("删", _btnStyle, new[] { GUILayout.Width(40f), GUILayout.Height(27f) })) del = r;
                GUILayout.EndHorizontal();
            }
            GUILayout.EndScrollView();
            if (del != null) { _saved.Remove(del); SaveRoutes(); }
        }
    }
}
