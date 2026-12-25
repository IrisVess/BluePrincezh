// BluePrinceCheatMenu — 蓝途王子（Blue Prince）单机辅助菜单
// 作者：IrisVess    https://github.com/IrisVess/BluePrincezh
//   F9  : 步数 / 钥匙 / 宝石 / 金币 设为 999
//   F10 : 打开 / 关闭菜单：[1] 指定抽选房间  [2] 传送  [3] 给道具  [4] 书本/文档直达
// 只改游戏运行时的内存，不改任何游戏文件；删掉 DLL 即恢复。注意：带着 999 过夜会随游戏正常存进存档。
using System;
using System.Collections.Generic;
using System.Reflection;
using System.Runtime.InteropServices;
using BepInEx;
using BepInEx.Logging;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;
using HutongGames.PlayMaker;
using Il2CppInterop.Runtime.Attributes;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace BluePrinceCheatMenu
{
    [BepInPlugin("com.irisvess.blueprince.cheatmenu", "BluePrinceCheatMenu", "1.0.0")]
    public class Plugin : BasePlugin
    {
        internal static ManualLogSource L;
        internal static RoomEntry ArmedRoom;
        internal static bool OneShot = true;
        internal static int OuterSlotsLeft;

        private static readonly List<string> _uiLogs = new List<string>(32);
        private static readonly object _logLock = new object();

        internal static void AddLog(string msg)
        {
            string line = "[" + DateTime.Now.ToString("HH:mm:ss") + "] " + msg;
            try { L?.LogInfo("[CheatMenu] " + msg); } catch { }
            lock (_logLock)
            {
                _uiLogs.Add(line);
                if (_uiLogs.Count > 24) _uiLogs.RemoveAt(0);
            }
        }

        internal static string[] SnapshotLogs()
        {
            lock (_logLock) { return _uiLogs.ToArray(); }
        }

        internal static GameObject ResolveRoomEngine(RoomEntry entry)
        {
            if (entry == null) return null;
            var enginesRoot = GameObject.Find("__SYSTEM/The Room Engines");
            if (enginesRoot == null) return null;
            var t = enginesRoot.transform.Find(entry.EnginePath);
            return t != null ? t.gameObject : null;
        }

        public override void Load()
        {
            L = Log;
            try
            {
                AddComponent<CheatMenuBehaviour>();
                var h = new Harmony("com.irisvess.blueprince.cheatmenu");

                var mVal = typeof(RoomDraftHelper).GetMethod(
                    "PerformValidation",
                    BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                if (mVal != null)
                {
                    h.Patch(mVal, postfix: new HarmonyMethod(typeof(DraftPatches), nameof(DraftPatches.PerformValidation_Postfix)));
                    AddLog("已挂钩室内抽选: RoomDraftHelper.PerformValidation");
                }
                else
                {
                    L.LogWarning("[CheatMenu] RoomDraftHelper.PerformValidation not found");
                }

                var mOuter = typeof(OuterDraftManager).GetMethod(
                    "PickCurrentRoom",
                    BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                if (mOuter != null)
                {
                    h.Patch(mOuter, postfix: new HarmonyMethod(typeof(DraftPatches), nameof(DraftPatches.OuterPick_Postfix)));
                    AddLog("已挂钩室外抽选: OuterDraftManager.PickCurrentRoom");
                }
                else
                {
                    L.LogWarning("[CheatMenu] OuterDraftManager.PickCurrentRoom not found");
                }

                AddLog("v1.0.0 已加载，作者 IrisVess（F9 = 资源 999，F10 = 菜单）");
            }
            catch (Exception e)
            {
                L.LogError("[CheatMenu] Load failed: " + e);
            }
        }
    }

    internal static class DraftPatches
    {
        public static void PerformValidation_Postfix(RoomDraftHelper __instance)
        {
            try
            {
                var target = Plugin.ArmedRoom;
                if (target == null || __instance == null) return;

                var mp = __instance.MasterPicker;
                if (mp == null || mp.FsmVariables == null)
                {
                    Plugin.AddLog("警告: MasterPicker 为空，无法覆盖抽选");
                    return;
                }

                var targetGo = Plugin.ResolveRoomEngine(target);
                if (targetGo == null)
                {
                    Plugin.AddLog("警告: 找不到引擎物体 __SYSTEM/The Room Engines/" + target.EnginePath);
                    return;
                }

                int setCount = 0;
                foreach (var varName in new[] { "RoomEngine1", "RoomEngine2", "RoomEngine" })
                {
                    var v = mp.FsmVariables.GetFsmGameObject(varName);
                    if (v != null)
                    {
                        v.Value = targetGo;
                        setCount++;
                    }
                }

                Plugin.AddLog($"室内抽选已覆盖 {setCount}/3 槽 -> {target.ChineseName} ({target.EnglishName})");
                if (target.IsOuter)
                    Plugin.AddLog("提示: 室外房在室内强出可能光照异常，建议在西门抽选");

                if (Plugin.OneShot)
                {
                    Plugin.ArmedRoom = null;
                    Plugin.OuterSlotsLeft = 0;
                    Plugin.AddLog("单次模式已自动解除锁定");
                }
            }
            catch (Exception e)
            {
                Plugin.AddLog("室内覆盖异常: " + e.Message);
            }
        }

        public static void OuterPick_Postfix(ref GameObject __result)
        {
            try
            {
                var target = Plugin.ArmedRoom;
                if (target == null) return;

                var targetGo = Plugin.ResolveRoomEngine(target);
                if (targetGo == null)
                {
                    Plugin.AddLog("警告: 室外抽选找不到引擎 " + target.EnginePath);
                    return;
                }

                __result = targetGo;
                if (Plugin.OneShot)
                {
                    if (Plugin.OuterSlotsLeft <= 0) Plugin.OuterSlotsLeft = 3;
                    Plugin.OuterSlotsLeft--;
                    Plugin.AddLog($"室外抽选槽覆盖 ({3 - Plugin.OuterSlotsLeft}/3) -> {target.ChineseName}");
                    if (Plugin.OuterSlotsLeft <= 0)
                    {
                        Plugin.ArmedRoom = null;
                        Plugin.AddLog("室外单次抽选(3槽)完成，已自动解除锁定");
                    }
                }
                else
                {
                    Plugin.AddLog($"室外抽选持续覆盖 -> {target.ChineseName}");
                }
            }
            catch (Exception e)
            {
                Plugin.AddLog("室外覆盖异常: " + e.Message);
            }
        }
    }

    internal sealed class PlacedRoomInfo
    {
        public string DisplayName;
        public string RawName;
        public Vector3 Position;
        public string GridTag;
        public Room RoomRef;
        public int SortKey;
    }

    internal sealed class DocEntryInfo
    {
        public string RawName;
        public string DisplayName;
        public int Category; // 1=书本/日记, 2=红信/信件, 3=实验室/备忘录, 4=试卷/其他
        public string SearchKey;
    }

    public partial class CheatMenuBehaviour : MonoBehaviour
    {
        public CheatMenuBehaviour(IntPtr ptr) : base(ptr) { }

        [DllImport("user32.dll")] private static extern short GetAsyncKeyState(int vKey);
        [DllImport("user32.dll")] private static extern bool ClipCursor(IntPtr lpRect);
        private const int VK_F9 = 0x78;
        private const int VK_F10 = 0x79;
        private const int VK_LEFT = 0x25;
        private const int VK_RIGHT = 0x27;

        private bool _f9WasDown;
        private bool _f10WasDown;
        private bool _leftWasDown;
        private bool _rightWasDown;
        private bool _arrowDocNav;
        private bool _docSearchFocused;
        private float _nextDocNavTime;
        private GameObject _docsRootCache;
        private bool _showWindow;
        private CursorLockMode _savedLock = CursorLockMode.Locked;
        private bool _savedVisible;
        private UnityStandardAssets.Characters.FirstPerson.FirstPersonController _pausedFpc;
        private bool _savedFpcEnabled;
        private bool _savedCustomLock;
        private bool _savedDisplayOS;
        private readonly List<(CustomCursorRenderer comp, bool enabled)> _pausedCursors = new List<(CustomCursorRenderer, bool)>();
        private readonly List<(CursorSetter comp, bool enabled)> _pausedSetters = new List<(CursorSetter, bool)>();

        // 传送落地保护：在目标房间的网格与地面碰撞体真正加载完成前，托住玩家避免掉入地底或卡进家具/墙体
        private static int _tpHoldFrames;
        private static int _tpElapsedFrames;
        private static Vector3 _tpHoldPos;
        private static Vector3 _tpTargetCenter;
        private static float _tpBaseY;
        private static Transform _tpHoldPlayer;
        private static CharacterController _tpHoldCC;
        private static UnityStandardAssets.Characters.FirstPerson.FirstPersonController _tpHoldFpc;
        private static Room _tpHoldRoom;
        private static TeleportMode _tpHoldMode;
        private static string _tpHoldLabel;
        private static bool _tpCrossEnabledAfterLoad;
        private static string _tpToastText;
        private static float _tpToastUntil;
        // 起点快照：落点找不到地面或中途出错时，把玩家送回这里，而不是在半空松手掉进地底
        private static bool _tpHasOrigin;
        private static Vector3 _tpOriginPos;
        private static bool _tpOriginYCheck;
        private static GridState _tpOriginGrid;
        private bool _tpOutdoor;
        private int _lastSceneHandle = int.MinValue;

        private Rect _winRect = new Rect(28f, 28f, 680f, 700f);
        private bool _dragging;
        private Vector2 _dragOffset;

        private int _tab; // 0 = 强制抽选, 1 = 传送, 2 = 给道具, 3 = 书本/文档直达
        private int _filter; // 抽选筛选: 0 = 全部, 1 = 基础, 2 = 升级, 3 = 室外
        private int _itemFilter; // 道具筛选: 0 = 全部, 1 = 常用工具, 2 = 钥匙&芯片, 3 = 合成&特殊
        private int _docFilter = 1; // 文档筛选: 0 = 全部, 1 = 书本/日记, 2 = 红信/信件, 3 = 实验室/备忘录, 4 = 试卷/其他
        private string _search = "";
        private string _itemSearch = "";
        private string _docSearch = "";
        private Vector2 _roomScroll = Vector2.zero;
        private Vector2 _tpScroll = Vector2.zero;
        private Vector2 _itemScroll = Vector2.zero;
        private Vector2 _docScroll = Vector2.zero;
        private Vector2 _logScroll = Vector2.zero;

        private readonly List<PlacedRoomInfo> _placedRooms = new List<PlacedRoomInfo>();
        private readonly List<DocEntryInfo> _docs = new List<DocEntryInfo>();
        private readonly List<DocEntryInfo> _filteredDocsCache = new List<DocEntryInfo>();
        private int _lastOpenedDocIdx = -1;
        private string _pendingOpenDoc;
        private int _pendingDocPhase; // 1=先干净关闭旧文档, 2=打开新文档, 3=自动开启放大镜
        private bool _autoMag = true;
        private static GameObject _docProxy;
        private static readonly Dictionary<string, string> _enToZh = BuildNameMap();

        private Font _cnFont;
        private bool _fontInited;
        private GUIStyle _boxStyle;
        private GUIStyle _titleStyle;
        private GUIStyle _labelStyle;
        private GUIStyle _btnStyle;
        private GUIStyle _btnActiveStyle;
        private GUIStyle _tfStyle;
        private GUIStyle _logStyle;
        private GUIStyle _hudStyle;
        private Texture2D _bgTex;
        private Texture2D _titleTex;
        private Texture2D _btnTex;
        private Texture2D _btnActTex;

        private static readonly (string path, string fsm, string varName)[] ResourceTargets =
        {
            ("__SYSTEM/HUD/Steps", "Steps Manager", "STEPS"),
            ("__SYSTEM/HUD/Keys",  "Key Manager",   "KEYS"),
            ("__SYSTEM/HUD/Gems",  "Gem Manager",   "GEMS"),
            ("__SYSTEM/HUD/Gold",  "Gold Manager",  "GOLD"),
        };

        private static Dictionary<string, string> BuildNameMap()
        {
            var d = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            foreach (var r in RoomCatalog.All)
            {
                if (!d.ContainsKey(r.EnglishName)) d[r.EnglishName] = r.ChineseName;
                if (!d.ContainsKey(r.EnginePath)) d[r.EnginePath] = r.ChineseName;
                int slash = r.EnginePath.LastIndexOf('/');
                if (slash >= 0)
                {
                    string leaf = r.EnginePath.Substring(slash + 1);
                    if (!d.ContainsKey(leaf)) d[leaf] = r.ChineseName;
                }
            }
            return d;
        }

        private void ResetSceneCaches()
        {
            _placedRooms.Clear();
            _docs.Clear();
            _filteredDocsCache.Clear();
            _docsRootCache = null;
            _lastOpenedDocIdx = -1;
            _pendingOpenDoc = null;
            _pendingDocPhase = 0;
            // 窗口开着时切场景：先还原鼠标相关的全局状态，否则新场景里光标会一直留在屏幕上
            if (_showWindow)
            {
                try
                {
                    CustomCursorRenderer.LockCursor = _savedCustomLock;
                    CustomCursorRenderer.DisplayOSCursor = _savedDisplayOS;
                    Cursor.lockState = _savedLock;
                    Cursor.visible = _savedVisible;
                }
                catch { }
            }

            _tpHoldFrames = 0;
            _tpElapsedFrames = 0;
            _tpHoldPlayer = null;
            _tpHoldCC = null;
            _tpHoldFpc = null;
            _tpHoldRoom = null;
            _tpCrossEnabledAfterLoad = false;
            _tpHasOrigin = false;
            ResetRoutes();

            _pausedFpc = null;
            _pausedCursors.Clear();
            _pausedSetters.Clear();
            _showWindow = false;
            _dragging = false;
        }

        private void Update()
        {
            try
            {
                int curScene = SceneManager.GetActiveScene().handle;
                if (_lastSceneHandle != curScene)
                {
                    if (_lastSceneHandle != int.MinValue)
                        ResetSceneCaches();
                    _lastSceneHandle = curScene;
                }

                bool f9 = (GetAsyncKeyState(VK_F9) & 0x8000) != 0;
                bool f10 = (GetAsyncKeyState(VK_F10) & 0x8000) != 0;
                bool left = (GetAsyncKeyState(VK_LEFT) & 0x8000) != 0;
                bool right = (GetAsyncKeyState(VK_RIGHT) & 0x8000) != 0;

                if (f9 && !_f9WasDown && Application.isFocused)
                    ApplyCheat999();
                if (f10 && !_f10WasDown && Application.isFocused)
                    ToggleWindow();

                if (_arrowDocNav && Application.isFocused && _pendingDocPhase == 0 && Time.unscaledTime >= _nextDocNavTime)
                {
                    int delta = 0;
                    if (left && !_leftWasDown) delta = -1;
                    else if (right && !_rightWasDown) delta = 1;

                    if (delta != 0)
                    {
                        bool canNav = false;
                        string activeDoc = null;
                        if (!_showWindow)
                        {
                            canNav = IsAnyDocumentOpen(out activeDoc);
                        }
                        else if (_tab == 3 && !_docSearchFocused)
                        {
                            canNav = true;
                        }

                        if (canNav)
                        {
                            _nextDocNavTime = Time.unscaledTime + 0.18f;
                            NavigateDocument(delta, activeDoc);
                        }
                    }
                }

                _f9WasDown = f9;
                _f10WasDown = f10;
                _leftWasDown = left;
                _rightWasDown = right;

                if (_pendingDocPhase > 0 && !_showWindow)
                {
                    if (_pendingDocPhase == 1)
                    {
                        // 阶段 1：先彻底关闭可能残留的旧文档并重置翻页页码，杜绝两页重叠
                        ResetAllOpenDocuments(_pendingOpenDoc);
                        _pendingDocPhase = 2;
                    }
                    else if (_pendingDocPhase == 2)
                    {
                        // 阶段 2：等待 1 帧让 deactivate 完成清理
                        _pendingDocPhase = 3;
                    }
                    else if (_pendingDocPhase == 3)
                    {
                        // 阶段 3：按游戏原生流程打开目标文档
                        string docName = _pendingOpenDoc;
                        _pendingOpenDoc = null;
                        if (!string.IsNullOrEmpty(docName))
                            OpenDocumentNow(docName);
                        _pendingDocPhase = _autoMag ? 4 : 0;
                    }
                    else if (_pendingDocPhase == 4)
                    {
                        // 阶段 4：等文档进入 Wait 状态后自动启用原生放大镜（Cosimo Mag）
                        EnableDocumentMagnifier();
                        _pendingDocPhase = 0;
                    }
                }

                if (_showWindow)
                {
                    Cursor.lockState = CursorLockMode.None;
                    Cursor.visible = true;
                }
            }
            catch (Exception e)
            {
                Plugin.L?.LogError("[CheatMenu] Update error: " + e.Message);
            }
        }

        private static void ZeroFpcVelocity(UnityStandardAssets.Characters.FirstPerson.FirstPersonController fpc)
        {
            if (fpc == null) return;
            try { fpc.m_MoveDir = Vector3.zero; } catch { }
            try { fpc.m_Jumping = false; } catch { }
        }

        private static bool IsCapsuleClear(Vector3 footPos, Transform player)
        {
            try
            {
                Vector3 p0 = new Vector3(footPos.x, footPos.y + 0.35f, footPos.z);
                Vector3 p1 = new Vector3(footPos.x, footPos.y + 1.82f, footPos.z);
                var cols = Physics.OverlapCapsule(p0, p1, 0.24f, ~0, QueryTriggerInteraction.Ignore);
                if (cols == null) return true;
                for (int i = 0; i < cols.Count; i++)
                {
                    var c = cols[i];
                    if (c == null || c.isTrigger) continue;
                    if (player != null && c.transform != null && c.transform.IsChildOf(player)) continue;
                    return false;
                }
                return true;
            }
            catch
            {
                return true;
            }
        }

        private static bool TryProbeFloor(
            float x,
            float z,
            float baseY,
            float minY,
            float maxY,
            float rayTopOffset,
            float rayDist,
            bool pickLowest,
            float minNormalY,
            Transform player,
            bool requireClear,
            out Vector3 landPos)
        {
            landPos = Vector3.zero;
            try
            {
                var hits = Physics.RaycastAll(
                    new Vector3(x, baseY + rayTopOffset, z),
                    Vector3.down,
                    rayDist,
                    ~0,
                    QueryTriggerInteraction.Ignore);
                if (hits == null || hits.Count == 0) return false;

                float bestScore = float.PositiveInfinity;
                float bestY = float.NaN;
                bool found = false;

                for (int i = 0; i < hits.Count; i++)
                {
                    var h = hits[i];
                    if (h.collider == null || h.collider.isTrigger) continue;
                    if (player != null && h.transform != null && h.transform.IsChildOf(player)) continue;
                    if (h.normal.y < minNormalY) continue;
                    float hy = h.point.y;
                    if (hy < minY || hy > maxY) continue;

                    if (requireClear && !IsCapsuleClear(new Vector3(x, hy, z), player))
                        continue;

                    // 室内优先取最低真地板（避开桌面/雕像/王座），室外/地下优先取最接近基准高度的地面
                    float score = pickLowest ? hy : Mathf.Abs(hy - baseY);
                    if (!found || score < bestScore)
                    {
                        bestScore = score;
                        bestY = hy;
                        found = true;
                    }
                }

                if (found)
                {
                    landPos = new Vector3(x, bestY + 1.08f, z);
                    return true;
                }
            }
            catch { }
            return false;
        }

        [HideFromIl2Cpp]
        private static bool TryFindSafeLandingPos(
            Vector3 targetCenter,
            float baseY,
            Room room,
            TeleportMode mode,
            Transform player,
            out Vector3 landPos,
            out bool clearedObstacle)
        {
            landPos = Vector3.zero;
            clearedObstacle = true;

            if (mode == TeleportMode.IndoorRoom)
            {
                var candidates = new List<Vector2>(24);
                bool centerAvoid = false;
                string rname = room != null && room.gameObject != null ? room.gameObject.name.ToUpperInvariant() : "";
                if (rname.Contains("CLOISTER") || rname.Contains("POOL") || rname.Contains("AQUARIUM") || rname.Contains("COURTYARD") || rname.Contains("ENTRANCE"))
                    centerAvoid = true;

                // 1. 优先尝试房间的敞开门内侧走道（对回廊/泳池/水族馆/门厅/王座厅 100% 避开中央障碍物与封闭庭院）
                if (room != null)
                {
                    Direction[] dirs = { Direction.BOTTOM, Direction.TOP, Direction.LEFT, Direction.RIGHT };
                    foreach (var d in dirs)
                    {
                        try
                        {
                            if (!room.IsOpen(d)) continue;
                            var dv = Room.GetDirection(d);
                            candidates.Add(new Vector2(dv.x * 3.2f, dv.y * 3.2f));
                            candidates.Add(new Vector2(dv.x * 2.4f, dv.y * 2.4f));
                        }
                        catch { }
                    }
                }

                // 2. 非中央封闭房其次尝试中心，再尝试四向与四角走道环
                if (!centerAvoid) candidates.Add(Vector2.zero);
                candidates.Add(new Vector2(0f, -3.1f));
                candidates.Add(new Vector2(0f, 3.1f));
                candidates.Add(new Vector2(-3.1f, 0f));
                candidates.Add(new Vector2(3.1f, 0f));
                candidates.Add(new Vector2(0f, -2.2f));
                candidates.Add(new Vector2(0f, 2.2f));
                candidates.Add(new Vector2(-2.2f, 0f));
                candidates.Add(new Vector2(2.2f, 0f));
                candidates.Add(new Vector2(-2.4f, -2.4f));
                candidates.Add(new Vector2(2.4f, -2.4f));
                candidates.Add(new Vector2(-2.4f, 2.4f));
                candidates.Add(new Vector2(2.4f, 2.4f));
                if (centerAvoid) candidates.Add(Vector2.zero);

                // 第一轮：严格在房间基准地板附近 [-0.65, +0.55] 且头身无碰撞体阻挡
                for (int i = 0; i < candidates.Count; i++)
                {
                    var off = candidates[i];
                    if (TryProbeFloor(targetCenter.x + off.x, targetCenter.z + off.y, baseY,
                        baseY - 0.65f, baseY + 0.55f, 2.4f, 4.0f, true, 0.70f, player, true, out landPos))
                        return true;
                }
                // 第二轮：适配带楼梯/高台的房间 [-2.5, +2.5]，仍要求无阻挡
                for (int i = 0; i < candidates.Count; i++)
                {
                    var off = candidates[i];
                    if (TryProbeFloor(targetCenter.x + off.x, targetCenter.z + off.y, baseY,
                        baseY - 2.5f, baseY + 2.5f, 3.2f, 6.5f, false, 0.65f, player, true, out landPos))
                        return true;
                }
                // 第三轮兜底：只找地板（忽略胶囊体严格校验）
                clearedObstacle = false;
                for (int i = 0; i < candidates.Count; i++)
                {
                    var off = candidates[i];
                    if (TryProbeFloor(targetCenter.x + off.x, targetCenter.z + off.y, baseY,
                        baseY - 1.0f, baseY + 1.5f, 2.5f, 4.5f, true, 0.60f, player, false, out landPos))
                        return true;
                }
                return false;
            }
            else
            {
                // 室外 / 地下 / 46号房：先探测目标点，若被物体挡住则做小半径螺旋寻地
                float[] radii = { 0f, 1.0f, 1.8f, 2.6f };
                for (int ri = 0; ri < radii.Length; ri++)
                {
                    float r = radii[ri];
                    int steps = r == 0f ? 1 : 8;
                    for (int si = 0; si < steps; si++)
                    {
                        float ang = si * (Mathf.PI * 2f / steps);
                        float px = targetCenter.x + Mathf.Cos(ang) * r;
                        float pz = targetCenter.z + Mathf.Sin(ang) * r;
                        if (TryProbeFloor(px, pz, baseY,
                            baseY - 5.5f, baseY + 2.2f, 3.5f, 9.5f, false, 0.65f, player, true, out landPos))
                            return true;
                    }
                }
                clearedObstacle = false;
                return TryProbeFloor(targetCenter.x, targetCenter.z, baseY,
                    baseY - 5.5f, baseY + 2.5f, 3.5f, 9.5f, false, 0.55f, player, false, out landPos);
            }
        }

        // 传送前检查：上一次还没落地、正在看文档、或游戏正锁着玩家（过场等）时不传送；通过后记下起点
        private bool BeginTeleport()
        {
            if (_tpHoldFrames > 0 || _rtActive) { Plugin.AddLog("上一次传送还没落地，请稍等"); return false; }
            Transform player = ResolvePlayerRoot(out var fpc, out _);
            if (player == null || fpc == null) { Plugin.AddLog("传送失败: 找不到玩家（还没进入庄园？）"); return false; }
            bool controllable = _showWindow ? _savedFpcEnabled : fpc.enabled;
            if (!controllable) { Plugin.AddLog("现在不能传送：游戏正锁定玩家操作（过场、终端等）"); return false; }
            if (IsAnyDocumentOpen(out _)) { Plugin.AddLog("现在不能传送：请先关掉正在看的文档"); return false; }
            _tpOriginPos = player.position;
            _tpOriginYCheck = fpc.EnableYCheck;
            var gm = GridManager.Instance;
            if (gm != null) _tpOriginGrid = gm.CurrentState;
            _tpHasOrigin = true;
            return true;
        }

        // 启动阶段出错：回起点并把控制权还给玩家
        private void AbortTeleport()
        {
            try
            {
                Transform player = ResolvePlayerRoot(out var fpc, out var cc);
                ReturnToOrigin(player, fpc);
                if (cc != null) cc.enabled = true;
                if (fpc != null && !_showWindow) fpc.enabled = true;
            }
            catch { }
            _tpHoldFrames = 0;
            _tpElapsedFrames = 0;
            _tpHoldPlayer = null;
            _tpHoldCC = null;
            _tpHoldFpc = null;
            _tpHoldRoom = null;
            _tpHasOrigin = false;
        }

        // 送回起点并恢复传送前的网格状态
        private static void ReturnToOrigin(Transform player, UnityStandardAssets.Characters.FirstPerson.FirstPersonController fpc)
        {
            if (!_tpHasOrigin || player == null) return;
            try
            {
                var gm = GridManager.Instance;
                if (gm != null)
                {
                    gm.CurrentState = _tpOriginGrid;
                    if (_tpOriginGrid == GridState.ALL_OFF) gm.DisableRoomColliders();
                    else gm.EnableRoomColliders();
                }
            }
            catch { }
            player.position = _tpOriginPos;
            try { Physics.SyncTransforms(); } catch { }
            if (fpc != null)
            {
                ZeroFpcVelocity(fpc);
                try { fpc.EnableYCheck = _tpOriginYCheck; } catch { }
            }
        }

        private void LateUpdate()
        {
            RecordTick();
            RouteSettle();
            if (_tpHoldFrames > 0)
            {
                try
                {
                    if (_tpHoldPlayer != null)
                    {
                        var gm = GridManager.Instance;
                        if (_tpHoldCC != null && _tpHoldCC.enabled) _tpHoldCC.enabled = false;
                        if (_tpHoldFpc != null)
                        {
                            if (_tpHoldFpc.enabled) _tpHoldFpc.enabled = false;
                            _tpHoldFpc.EnableYCheck = false;
                            ZeroFpcVelocity(_tpHoldFpc);
                        }

                        _tpHoldPlayer.position = _tpHoldPos;
                        try { Physics.SyncTransforms(); } catch { }

                        bool roomLoading = false;
                        if (_tpHoldRoom != null)
                        {
                            try { roomLoading = _tpHoldRoom.IsRoomLoading; } catch { }
                        }

                        _tpElapsedFrames++;
                        // 房间还在加载时不倒计时（高帧率下 90 帧不到 1 秒），最多等 900 帧
                        if (!roomLoading || _tpElapsedFrames >= 900) _tpHoldFrames--;

                        // 等 GridManager.Update() 处理完 CurrentState 切换后（第 2 帧起）再确保目标房与邻房就绪
                        if (_tpElapsedFrames >= 2 && !roomLoading && !_tpCrossEnabledAfterLoad)
                        {
                            _tpCrossEnabledAfterLoad = true;
                            try
                            {
                                if (_tpHoldRoom != null)
                                {
                                    _tpHoldRoom.EnableRoom(true);
                                    _tpHoldRoom.EnableColliders(true);
                                    if (!_tpHoldRoom.IsRoomSet && !_tpHoldRoom.IsRoomLoading)
                                    {
                                        _tpHoldRoom.SetRoomMeshes();
                                        roomLoading = _tpHoldRoom.IsRoomLoading;
                                    }
                                }
                                if (_tpHoldMode != TeleportMode.Underground && gm != null)
                                {
                                    gm.EnableRoomColliders();
                                    Transform cullTarget = gm.TargetPlayer != null ? gm.TargetPlayer : _tpHoldPlayer;
                                    gm.CrossEnable(cullTarget);
                                }
                            }
                            catch { }
                        }

                        bool grounded = false;
                        bool clearObs = true;
                        Vector3 foundPos = _tpHoldPos;
                        if (!roomLoading && _tpElapsedFrames >= 3)
                        {
                            grounded = TryFindSafeLandingPos(_tpTargetCenter, _tpBaseY, _tpHoldRoom, _tpHoldMode, _tpHoldPlayer, out foundPos, out clearObs);
                            if (grounded)
                            {
                                _tpHoldPos = foundPos;
                                _tpHoldPlayer.position = _tpHoldPos;
                                try { Physics.SyncTransforms(); } catch { }
                            }
                        }

                        if ((!roomLoading && grounded && _tpElapsedFrames >= 4) || _tpHoldFrames <= 0)
                        {
                            var finalPlayer = _tpHoldPlayer;
                            var finalCC = _tpHoldCC;
                            var finalFpc = _tpHoldFpc;
                            var finalMode = _tpHoldMode;
                            string finalLabel = _tpHoldLabel;
                            Vector3 finalPos = _tpHoldPos;
                            bool goBack = !grounded && _tpHasOrigin;   // 超时仍没有地面：不在半空松手
                            if (goBack) finalPos = _tpOriginPos;

                            _tpHoldFrames = 0;
                            _tpElapsedFrames = 0;
                            _tpHoldPlayer = null;
                            _tpHoldCC = null;
                            _tpHoldFpc = null;
                            _tpHoldRoom = null;
                            _tpCrossEnabledAfterLoad = false;

                            if (finalPlayer != null)
                            {
                                finalPlayer.position = finalPos;
                                try { Physics.SyncTransforms(); } catch { }
                            }
                            if (finalCC != null)
                            {
                                finalCC.enabled = true;
                                try { finalCC.detectCollisions = true; } catch { }
                                try { finalCC.enableOverlapRecovery = true; } catch { }
                            }
                            if (finalFpc != null)
                            {
                                try { finalFpc.EnableCollider(); } catch { }
                                ZeroFpcVelocity(finalFpc);
                                // 仅在室内楼层恢复垂直跌落检测；室外/地下 y<0 保持关闭防止被 RoomVerticalCheck 强行拉走
                                try { finalFpc.EnableYCheck = (finalMode == TeleportMode.IndoorRoom || finalMode == TeleportMode.Room46); } catch { }
                                if (goBack) ReturnToOrigin(finalPlayer, finalFpc);
                                if (!_showWindow)
                                {
                                    finalFpc.enabled = true;
                                }
                                else
                                {
                                    _pausedFpc = finalFpc;
                                    _savedFpcEnabled = true;
                                }
                            }
                            if ((goBack ? _tpOriginGrid != GridState.ALL_OFF : finalMode != TeleportMode.Underground) && gm != null && finalPlayer != null)
                            {
                                try
                                {
                                    Transform cullTarget = gm.TargetPlayer != null ? gm.TargetPlayer : finalPlayer;
                                    gm.CrossEnable(cullTarget);
                                }
                                catch { }
                            }

                            string stateStr = goBack ? "找不到地面，已送回原地" : (clearObs ? "安全落地" : "落点有遮挡，卡住就按 F10 回门厅");
                            Plugin.AddLog($"传送结束: {finalLabel} ({stateStr}) @ ({finalPos.x:F1}, {finalPos.y:F1}, {finalPos.z:F1})");
                            _tpToastText = goBack ? $"{finalLabel}：{stateStr}" : $"已传送至 {finalLabel}（{stateStr}）";
                            _tpHasOrigin = false;
                            _tpToastUntil = Time.unscaledTime + 3.0f;
                            var next = _afterLand; _afterLand = null;
                            if (!goBack && next != null) next();
                        }
                    }
                    else
                    {
                        _tpHoldFrames = 0;
                    }
                }
                catch (Exception e)
                {
                    Plugin.L?.LogWarning("[CheatMenu] LateUpdate teleport error: " + e.Message);
                    try { ReturnToOrigin(_tpHoldPlayer, _tpHoldFpc); } catch { }
                    try { if (_tpHoldCC != null) _tpHoldCC.enabled = true; } catch { }
                    try
                    {
                        if (_tpHoldFpc != null && !_showWindow) _tpHoldFpc.enabled = true;
                        else if (_tpHoldFpc != null) { _pausedFpc = _tpHoldFpc; _savedFpcEnabled = true; }
                    }
                    catch { }
                    _tpElapsedFrames = 0;
                    _tpCrossEnabledAfterLoad = false;
                    _tpHasOrigin = false;
                    _tpHoldFrames = 0;
                    _tpHoldPlayer = null;
                    _tpHoldCC = null;
                    _tpHoldFpc = null;
                    _tpHoldRoom = null;
                }
            }

            if (!_showWindow) return;
            try
            {
                if (Cursor.lockState != CursorLockMode.None) Cursor.lockState = CursorLockMode.None;
                if (!Cursor.visible) Cursor.visible = true;
            }
            catch { }
        }

        private void ToggleWindow()
        {
            if (_rtActive && !_showWindow) return;
            _showWindow = !_showWindow;
            if (_showWindow)
            {
                _savedLock = Cursor.lockState;
                _savedVisible = Cursor.visible;

                // 1. 暂停第一人称控制（同时停止 MouseLook 锁鼠标与转视角、WASD 移动）
                try
                {
                    var fpc = UnityStandardAssets.Characters.FirstPerson.FirstPersonController.Active ?? _tpHoldFpc;
                    if (fpc != null)
                    {
                        _pausedFpc = fpc;
                        // 若此时正在传送托底中，fpc.enabled 是暂时被传送关掉的，关闭窗口后仍应恢复为 true
                        _savedFpcEnabled = (_tpHoldFrames > 0) ? true : fpc.enabled;
                        fpc.enabled = false;
                    }
                }
                catch { }

                // 2. 暂停 CustomCursorRenderer（避免它在 LateUpdate 把光标重锁回中心）
                _pausedCursors.Clear();
                try
                {
                    _savedCustomLock = CustomCursorRenderer.LockCursor;
                    _savedDisplayOS = CustomCursorRenderer.DisplayOSCursor;
                    CustomCursorRenderer.LockCursor = false;
                    CustomCursorRenderer.DisplayOSCursor = true;
                    var all = UnityEngine.Object.FindObjectsOfType<CustomCursorRenderer>();
                    if (all != null)
                    {
                        for (int i = 0; i < all.Count; i++)
                        {
                            var c = all[i];
                            if (c == null) continue;
                            _pausedCursors.Add((c, c.enabled));
                            c.enabled = false;
                        }
                    }
                }
                catch { }

                // 3. 暂停 CursorSetter（避免每帧 Update 重锁光标）
                _pausedSetters.Clear();
                try
                {
                    var all = UnityEngine.Object.FindObjectsOfType<CursorSetter>();
                    if (all != null)
                    {
                        for (int i = 0; i < all.Count; i++)
                        {
                            var cs = all[i];
                            if (cs == null) continue;
                            _pausedSetters.Add((cs, cs.enabled));
                            cs.enabled = false;
                        }
                    }
                }
                catch { }

                try { ClipCursor(IntPtr.Zero); } catch { }
                Cursor.lockState = CursorLockMode.None;
                Cursor.visible = true;
                if (_tab == 1) RefreshPlacedRooms();
                if (_tab == 3 && _docs.Count == 0) RefreshDocuments();
            }
            else
            {
                try
                {
                    if (_pausedFpc != null)
                    {
                        // 传送托底期间不要抢先恢复 FPC（由 LateUpdate 落地完成并重开 CharacterController 后统一恢复）
                        if (_tpHoldFrames <= 0)
                            _pausedFpc.enabled = _savedFpcEnabled;
                        _pausedFpc = null;
                    }
                }
                catch { }

                try
                {
                    CustomCursorRenderer.LockCursor = _savedCustomLock;
                    CustomCursorRenderer.DisplayOSCursor = _savedDisplayOS;
                    foreach (var item in _pausedCursors)
                    {
                        if (item.comp == null) continue;
                        item.comp.enabled = item.enabled;
                    }
                }
                catch { }
                _pausedCursors.Clear();

                try
                {
                    foreach (var item in _pausedSetters)
                    {
                        if (item.comp == null) continue;
                        item.comp.enabled = item.enabled;
                    }
                }
                catch { }
                _pausedSetters.Clear();

                Cursor.lockState = _savedLock;
                Cursor.visible = _savedVisible;
                _dragging = false;
            }
        }

        private static void ApplyCheat999()
        {
            int ok = 0;
            foreach (var t in ResourceTargets)
            {
                try
                {
                    var go = GameObject.Find(t.path);
                    if (go == null) continue;
                    foreach (var fsm in go.GetComponents<PlayMakerFSM>())
                    {
                        if (fsm == null || fsm.FsmName != t.fsm) continue;
                        var v = fsm.FsmVariables?.GetFsmInt(t.varName);
                        if (v == null) break;
                        v.Value = 999;
                        try { fsm.SendEvent("Update"); } catch { }
                        ok++;
                        break;
                    }
                }
                catch (Exception e)
                {
                    Plugin.AddLog($"F9 {t.varName} 失败: {e.Message}");
                }
            }
            Plugin.AddLog(ok > 0 ? $"F9 资源已设 999 ({ok}/4)" : "F9 未找到 HUD（尚未进入庄园？）");
        }

        private void RefreshPlacedRooms()
        {
            _placedRooms.Clear();
            try
            {
                // 1. 先从 __SYSTEM/THE GRID/Tile 1..45 读每个格子的正式房间名
                var tileNames = new Dictionary<(int, int), string>();
                var gridGo = GameObject.Find("__SYSTEM/THE GRID");
                if (gridGo != null)
                {
                    for (int i = 1; i <= 45; i++)
                    {
                        var tt = gridGo.transform.Find("Tile " + i);
                        if (tt == null) continue;
                        foreach (var fsm in tt.GetComponents<PlayMakerFSM>())
                        {
                            if (fsm == null || fsm.FsmVariables == null) continue;
                            var sv = fsm.FsmVariables.GetFsmString("TILE ROOM NAME");
                            if (sv != null && !string.IsNullOrWhiteSpace(sv.Value))
                            {
                                int col = ((i - 1) % 5) + 1;
                                int row = ((i - 1) / 5) + 1;
                                tileNames[(col, row)] = sv.Value.Trim();
                                break;
                            }
                        }
                    }
                }

                // 2. 枚举 GridManager.Instance.InstantiatedRoomList
                var gm = GridManager.Instance;
                if (gm == null)
                {
                    Plugin.AddLog("传送列表: GridManager.Instance 为空（尚未进入庄园？）");
                    return;
                }

                var list = gm.InstantiatedRoomList;
                var seen = new HashSet<string>();
                if (list != null)
                {
                    for (int i = 0; i < list.Count; i++)
                    {
                        var r = list[i];
                        if (r == null || r.gameObject == null) continue;
                        var pos = r.transform.position;
                        var cell = gm.CalculateCell(pos);
                        int cx = Mathf.RoundToInt(cell.x) + 1;
                        int cy = Mathf.RoundToInt(cell.y) + 1;

                        string raw = r.gameObject.name.Replace("(Clone)", "").Trim();
                        if (tileNames.TryGetValue((cx, cy), out string tname) && !string.IsNullOrEmpty(tname))
                            raw = tname;

                        string zh = _enToZh.TryGetValue(raw, out string mapped) ? mapped : raw;
                        string gTag = (cx >= 1 && cx <= 5 && cy >= 1 && cy <= 9)
                            ? $"第{cy}排·列{cx}"
                            : $"坐标({pos.x:0},{pos.z:0})";
                        string dedup = gTag + "|" + raw;
                        if (!seen.Add(dedup)) continue;

                        // 只列庄园 5×9 网格内的房间：室外和地下靠触发盒逐段加载，直接传过去会缺景、卡住
                        if (cx < 1 || cx > 5 || cy < 1 || cy > 9) continue;
                        int sortKey = (cx >= 1 && cx <= 5 && cy >= 1 && cy <= 9) ? (cy * 10 + cx) : 999;
                        _placedRooms.Add(new PlacedRoomInfo
                        {
                            DisplayName = zh == raw ? raw : $"{zh} ({raw})",
                            RawName = raw,
                            Position = pos,
                            GridTag = gTag,
                            RoomRef = r,
                            SortKey = sortKey,
                        });
                    }
                }

                // 若 InstantiatedRoomList 没收录 Tile 里的格位，补充 Tile 坐标与 Room 引用
                if (gridGo != null)
                {
                    for (int i = 1; i <= 45; i++)
                    {
                        int col = ((i - 1) % 5) + 1;
                        int row = ((i - 1) / 5) + 1;
                        if (!tileNames.TryGetValue((col, row), out string tname)) continue;
                        string gTag = $"第{row}排·列{col}";
                        if (seen.Contains(gTag + "|" + tname)) continue;
                        var tt = gridGo.transform.Find("Tile " + i);
                        if (tt == null) continue;
                        Room rRef = null;
                        try { rRef = gm.GetRoom(col - 1, row - 1); } catch { }
                        string zh = _enToZh.TryGetValue(tname, out string mapped) ? mapped : tname;
                        _placedRooms.Add(new PlacedRoomInfo
                        {
                            DisplayName = zh == tname ? tname : $"{zh} ({tname})",
                            RawName = tname,
                            Position = rRef != null ? rRef.transform.position : tt.position,
                            GridTag = gTag,
                            RoomRef = rRef,
                            SortKey = row * 10 + col,
                        });
                    }
                }

                _placedRooms.Sort((a, b) => a.SortKey.CompareTo(b.SortKey));
                Plugin.AddLog($"已刷新放置房间列表: 共 {_placedRooms.Count} 间");
            }
            catch (Exception e)
            {
                Plugin.AddLog("刷新放置房间失败: " + e.Message);
            }
        }

        private static void SetActiveIfFound(string path, bool active)
        {
            var go = FindByScenePath(path);
            if (go != null && go.activeSelf != active)
                go.SetActive(active);
        }

        private static void SetCullerState(string path, CullingState state, bool forceEnableNow = false)
        {
            var go = FindByScenePath(path);
            if (go == null) return;
            if (state == CullingState.Forced_on && !go.activeSelf)
                go.SetActive(true);
            try
            {
                var c = go.GetComponent<Culler>();
                if (c != null)
                {
                    c.CullingType = state;
                    if (forceEnableNow && state == CullingState.Forced_on)
                    {
                        try { c.TurnOn(); } catch { }
                        try { c.EnableRoom(true); } catch { }
                        try { c.EnableColliders(true); } catch { }
                    }
                }
            }
            catch { }
        }

        private static void ActivateAllAncestors(Transform t)
        {
            var chain = new List<GameObject>();
            while (t != null)
            {
                chain.Add(t.gameObject);
                t = t.parent;
            }
            // 自顶向下逐层激活，确保父容器先于子对象就绪
            for (int i = chain.Count - 1; i >= 0; i--)
            {
                if (chain[i] != null && !chain[i].activeSelf)
                    chain[i].SetActive(true);
            }
        }

        [HideFromIl2Cpp]
        private static void PrepareWorldCullingForMode(TeleportMode mode, Room targetRoom, Vector3 targetPos)
        {
            var gm = GridManager.Instance;
            bool isOuterRoom = (mode == TeleportMode.IndoorRoom && targetPos.x < 5f);

            if (mode == TeleportMode.Underground)
            {
                // 与游戏原生 Cull - reservoir / Below Foundation / catacomb ON Box 保持完全一致：
                // 关闭上方 5x9 庄园网格与房间碰撞体，防止地下坐标被误判为上方室内房导致 RoomVerticalCheck 强行拉飞
                try
                {
                    if (gm != null)
                    {
                        gm.CurrentState = GridState.ALL_OFF;
                        gm.DisableRoomColliders();
                    }
                }
                catch { }
                SetActiveIfFound("UNDERGROUND", true);
                return;
            }

            // 室内 / 室外 / 46号房：恢复 GridManager.NORMAL、主地形碰撞体、室外灯光、门遮挡与各扇区 Culler
            try
            {
                if (gm != null)
                {
                    gm.CurrentState = GridState.NORMAL;
                    gm.EnableRoomColliders();
                }
            }
            catch { }

            SetCullerState("ROOMS/Door Faders", CullingState.Forced_on, false);
            SetActiveIfFound("TERRAIN", true);
            SetCullerState("TERRAIN", CullingState.Forced_on, mode == TeleportMode.Outdoor || isOuterRoom);
            SetActiveIfFound("TERRAIN/_COLLIDERS", true);
            SetActiveIfFound("TERRAIN/_COLLIDERS/THE Terrain Main COLLIDER", true);
            SetActiveIfFound("DAY/Outdoor Lights", true);

            // 清除此前进入地下/悬崖时被触发器强制设为 Forced_off 的室外扇区状态
            SetCullerState("TERRAIN/SOUTH SECTOR", CullingState.Auto, false);
            SetCullerState("TERRAIN/WEST SECTOR", CullingState.Auto, false);
            SetCullerState("TERRAIN/EAST SECTOR", CullingState.Auto, false);
            SetCullerState("TERRAIN/_NORTH EAST SECTOR", CullingState.Auto, false);
            SetCullerState("TERRAIN/DRIVE SECTOR", CullingState.Auto, false);

            if (mode == TeleportMode.Outdoor || isOuterRoom)
            {
                SetActiveIfFound("THE MANSION", true);
                SetActiveIfFound("THE MANSION/_STATIC - mansion", true);
                SetActiveIfFound("TERRAIN/SOUTH SECTOR/mansion Entrance", true);
                SetActiveIfFound("Standalone Rooms/Door Blocker when in house", false);
                if (isOuterRoom)
                {
                    SetActiveIfFound("Standalone Rooms", true);
                    SetActiveIfFound("Standalone Rooms/Standalone Culling", true);
                }
            }

            if (targetRoom != null)
            {
                try
                {
                    if (!targetRoom.gameObject.activeSelf) targetRoom.gameObject.SetActive(true);
                    targetRoom.CullingType = CullingState.Auto;
                    targetRoom.EnableRoom(true);
                    targetRoom.EnableColliders(true);
                    if (!targetRoom.IsRoomSet && !targetRoom.IsRoomLoading)
                        targetRoom.SetRoomMeshes();
                }
                catch { }
            }
        }

        [HideFromIl2Cpp]
        private static Transform ResolvePlayerRoot(
            out UnityStandardAssets.Characters.FirstPerson.FirstPersonController fpc,
            out CharacterController cc)
        {
            fpc = null;
            cc = null;
            Transform root = null;

            // 1. 注意：GridManager.TargetPlayer 实际指向子相机 FirstPersonCharacter，绝不能直接移动子相机！
            //    必须沿父级链回溯到拥有 FirstPersonController / CharacterController 的真正玩家根节点 FPSController - Prince。
            var gm = GridManager.Instance;
            if (gm != null && gm.TargetPlayer != null)
            {
                try
                {
                    var pfpc = gm.TargetPlayer.GetComponentInParent<UnityStandardAssets.Characters.FirstPerson.FirstPersonController>();
                    if (pfpc != null && pfpc.gameObject != null && pfpc.gameObject.activeInHierarchy)
                    {
                        fpc = pfpc;
                        root = pfpc.transform;
                    }
                    else
                    {
                        var pcc = gm.TargetPlayer.GetComponentInParent<CharacterController>();
                        if (pcc != null && pcc.gameObject != null && pcc.gameObject.activeInHierarchy)
                        {
                            cc = pcc;
                            root = pcc.transform;
                        }
                    }
                }
                catch { }
            }

            // 2. 兜底：使用 FirstPersonController.Active（同样是 FPSController - Prince）
            if (root == null)
            {
                try
                {
                    var activeFpc = UnityStandardAssets.Characters.FirstPerson.FirstPersonController.Active;
                    if (activeFpc != null && activeFpc.gameObject != null && activeFpc.gameObject.activeInHierarchy)
                    {
                        fpc = activeFpc;
                        root = activeFpc.transform;
                    }
                }
                catch { }
            }

            // 3. 兜底：按精确场景路径查找玩家本体
            if (root == null)
            {
                var pgo = FindByScenePath("__SYSTEM/FPS Home/FPSController - Prince");
                if (pgo != null) root = pgo.transform;
            }

            if (root != null)
            {
                if (fpc == null) fpc = root.GetComponent<UnityStandardAssets.Characters.FirstPerson.FirstPersonController>();
                if (cc == null) cc = root.GetComponent<CharacterController>();
            }
            return root;
        }

        [HideFromIl2Cpp]
        private void TeleportTo(Vector3 targetCenter, string label, TeleportMode mode = TeleportMode.IndoorRoom, Room targetRoom = null)
        {
            if (_tpHoldFrames > 0) { Plugin.AddLog("上一次传送还没落地，请稍等"); return; }
            if (!_tpHasOrigin && !BeginTeleport()) return;
            try
            {
                var gm = GridManager.Instance;
                Transform player = ResolvePlayerRoot(out var fpc, out var cc);
                if (player == null)
                {
                    Plugin.AddLog("传送失败: 找不到玩家控制器 (FPSController - Prince)");
                    _tpHasOrigin = false;
                    return;
                }

                // 防御自愈：若子相机 FirstPersonCharacter 曾被异常拉偏，归位到父节点局部原点
                if (gm != null && gm.TargetPlayer != null && gm.TargetPlayer.parent == player &&
                    gm.TargetPlayer.localPosition.sqrMagnitude > 4f)
                {
                    gm.TargetPlayer.localPosition = Vector3.zero;
                    Plugin.AddLog("已自动校正偏离的子相机局部坐标");
                }

                // 若未显式传入 Room，室内传送尝试按坐标反查所在格位的 Room 组件
                if (targetRoom == null && mode == TeleportMode.IndoorRoom && gm != null)
                {
                    try
                    {
                        var cell = gm.CalculateCell(targetCenter);
                        int gx = Mathf.RoundToInt(cell.x);
                        int gy = Mathf.RoundToInt(cell.y);
                        if (gm.IsInGrid(gx, gy))
                            targetRoom = gm.GetRoom(gx, gy);
                    }
                    catch { }
                }

                // 1. 按目标区域模式精确同步 GridManager.CurrentState、TERRAIN、UNDERGROUND 与目标房间网格/碰撞体
                PrepareWorldCullingForMode(mode, targetRoom, targetCenter);

                if (fpc != null)
                {
                    fpc.enabled = false;
                    fpc.EnableYCheck = false;
                    ZeroFpcVelocity(fpc);
                    // 脱离可能正在引导的楼梯/斜坡 Pathway，避免传送后 PathwayFollower 继续接管并关掉 CharacterController
                    try
                    {
                        if (fpc.Pather != null)
                        {
                            fpc.Pather.TargetPath = null;
                            fpc.Pather.State = BluePrince.Pathways.PathwayFollowerState.NONE;
                        }
                    }
                    catch { }
                }
                if (cc != null) cc.enabled = false;

                // 2. 先放至目标安全初始高度（随后在 LateUpdate 等待网格/碰撞体就绪并完成无障碍精准落地）
                Vector3 dest = new Vector3(targetCenter.x, targetCenter.y + 1.25f, targetCenter.z);
                player.position = dest;
                try { Physics.SyncTransforms(); } catch { }

                // 仅在进入室内/室外时触发一次 CrossEnable（传入 GridManager 追踪的相机变换，其已随玩家根物体同步移动）
                if (mode != TeleportMode.Underground && gm != null)
                {
                    try
                    {
                        Transform cullTarget = gm.TargetPlayer != null ? gm.TargetPlayer : player;
                        gm.CrossEnable(cullTarget);
                    }
                    catch { }
                }

                // 3. 启动落地保护状态机，并自动关闭 F10 遮挡窗口（FPC 将在安全踩实地面后自动恢复）
                _tpHoldPlayer = player;
                _tpHoldCC = cc;
                _tpHoldFpc = fpc;
                _tpHoldRoom = targetRoom;
                _tpHoldMode = mode;
                _tpTargetCenter = targetCenter;
                _tpHoldPos = dest;
                _tpBaseY = targetCenter.y;
                _tpHoldLabel = label;
                _tpElapsedFrames = 0;
                _tpCrossEnabledAfterLoad = false;
                _tpHoldFrames = 90;

                if (_showWindow)
                    ToggleWindow();

                Plugin.AddLog($"正在传送至 {label} [{mode}] ({player.name}, cc={(cc != null ? "OK" : "NULL")}) -> ({dest.x:F1}, {dest.y:F1}, {dest.z:F1})，等待地面碰撞就绪...");
            }
            catch (Exception e)
            {
                Plugin.AddLog("传送异常，已送回原地: " + e.Message);
                AbortTeleport();
            }
        }

        private static GameObject FindByScenePath(string path)
        {
            if (string.IsNullOrEmpty(path)) return null;
            var direct = GameObject.Find(path);
            if (direct != null) return direct;

            string[] parts = path.Split('/');
            var roots = SceneManager.GetActiveScene().GetRootGameObjects();
            if (roots == null) return null;
            for (int i = 0; i < roots.Count; i++)
            {
                var r = roots[i];
                if (r == null || r.name != parts[0]) continue;
                Transform cur = r.transform;
                for (int p = 1; p < parts.Length && cur != null; p++)
                    cur = cur.Find(parts[p]);
                if (cur != null) return cur.gameObject;
            }
            return null;
        }

        private static PlayMakerFSM FindGlobalManagerFsm()
        {
            var gmGo = FindByScenePath("Global Manager");
            if (gmGo == null) return null;
            var fsms = gmGo.GetComponents<PlayMakerFSM>();
            if (fsms == null) return null;
            for (int i = 0; i < fsms.Count; i++)
            {
                var f = fsms[i];
                if (f != null && f.FsmName == "FSM") return f;
            }
            return fsms.Count > 0 ? fsms[0] : null;
        }

        [HideFromIl2Cpp]
        private static void GiveItem(ItemEntry item)
        {
            try
            {
                var fsm = FindGlobalManagerFsm();
                if (fsm != null)
                {
                    fsm.SendEvent(item.PickupEvent);
                    Plugin.AddLog($"已发放道具: {item.ChineseName} ({item.EnglishName}) [{item.PickupEvent}]");
                }
                else
                {
                    PlayMakerFSM.BroadcastEvent(item.PickupEvent);
                    Plugin.AddLog($"已广播发放道具: {item.ChineseName} [{item.PickupEvent}]");
                }
            }
            catch (Exception e)
            {
                Plugin.AddLog($"发放道具失败 ({item.ChineseName}): {e.Message}");
            }
        }

        private static void GiveStarterPack()
        {
            string[] events =
            {
                "Magnifying Glass Pickup",
                "Shovel Pickup",
                "Sledge Hammer Pickup",
                "Lock Pick Pickup",
                "Keycard Pickup",
                "Ivory Dice Pickup",
            };
            var fsm = FindGlobalManagerFsm();
            int ok = 0;
            foreach (var ev in events)
            {
                try
                {
                    if (fsm != null) fsm.SendEvent(ev);
                    else PlayMakerFSM.BroadcastEvent(ev);
                    ok++;
                }
                catch { }
            }
            Plugin.AddLog($"已发放常用道具包 ({ok}/{events.Length}: 放大镜/铲子/大锤/开锁工具/门禁卡/骰子)");
        }

        private void RefreshDocuments()
        {
            _docs.Clear();
            try
            {
                var docsRoot = FindByScenePath("UI OVERLAY CAM/UI Documents/DOCUMENTS");
                if (docsRoot == null)
                {
                    Plugin.AddLog("文档列表: 未找到 UI OVERLAY CAM/UI Documents/DOCUMENTS（请先进入庄园）");
                    return;
                }
                Transform rootTr = docsRoot.transform;
                int cnt = rootTr.childCount;
                for (int i = 0; i < cnt; i++)
                {
                    var ch = rootTr.GetChild(i);
                    if (ch == null) continue;
                    string raw = ch.name;
                    if (string.IsNullOrEmpty(raw)) continue;
                    // 跳过纯光源占位节点
                    if (raw == "RED MEMO SPAWN") continue;

                    bool hasPageTurn = ch.Find("PAGE TURN") != null || ch.Find("LEFT TURN") != null || ch.Find("Open Book - Middle") != null;
                    int cat = DocLabelCatalog.Classify(raw, hasPageTurn);
                    string display = DocLabelCatalog.KnownLabels.TryGetValue(raw, out string zh)
                        ? $"{zh}  ({raw})"
                        : raw;
                    _docs.Add(new DocEntryInfo
                    {
                        RawName = raw,
                        DisplayName = display,
                        Category = cat,
                        SearchKey = (display + " " + raw).ToLowerInvariant(),
                    });
                }
                _docs.Sort((a, b) =>
                {
                    int c = a.Category.CompareTo(b.Category);
                    if (c != 0) return c;
                    return string.Compare(a.DisplayName, b.DisplayName, StringComparison.OrdinalIgnoreCase);
                });
                Plugin.AddLog($"已载入游戏内全部文档/书本: 共 {_docs.Count} 份");
            }
            catch (Exception e)
            {
                Plugin.AddLog("读取文档列表失败: " + e.Message);
            }
        }

        private static PlayMakerFSM FindUiDocumentsFsm(out GameObject uiDocsGo)
        {
            uiDocsGo = FindByScenePath("UI OVERLAY CAM/UI Documents");
            if (uiDocsGo == null)
            {
                var gmFsm = FindGlobalManagerFsm();
                var v = gmFsm?.FsmVariables?.GetFsmGameObject("UI Documents");
                if (v != null) uiDocsGo = v.Value;
            }
            if (uiDocsGo == null) return null;
            var fsms = uiDocsGo.GetComponents<PlayMakerFSM>();
            if (fsms == null) return null;
            for (int i = 0; i < fsms.Count; i++)
            {
                if (fsms[i] != null && fsms[i].FsmName == "FSM") return fsms[i];
            }
            return fsms.Count > 0 ? fsms[0] : null;
        }

        private GameObject GetDocsRoot()
        {
            if (_docsRootCache == null)
                _docsRootCache = FindByScenePath("UI OVERLAY CAM/UI Documents/DOCUMENTS");
            return _docsRootCache;
        }

        private bool IsAnyDocumentOpen(out string activeRawName)
        {
            activeRawName = null;
            try
            {
                var docsRoot = GetDocsRoot();
                if (docsRoot == null) return false;
                Transform rt = docsRoot.transform;
                int cnt = rt.childCount;
                for (int i = 0; i < cnt; i++)
                {
                    var ch = rt.GetChild(i);
                    if (ch == null || !ch.gameObject.activeSelf) continue;
                    string nm = ch.name;
                    if (string.IsNullOrEmpty(nm) || nm == "RED MEMO SPAWN") continue;
                    activeRawName = nm;
                    return true;
                }
            }
            catch { }
            return false;
        }

        private void RebuildFilteredDocs()
        {
            if (_docs.Count == 0) RefreshDocuments();
            _filteredDocsCache.Clear();
            string q = (_docSearch ?? "").Trim().ToLowerInvariant();
            foreach (var d in _docs)
            {
                if (_docFilter != 0 && d.Category != _docFilter) continue;
                if (q.Length > 0 && !d.SearchKey.Contains(q)) continue;
                _filteredDocsCache.Add(d);
            }
        }

        private void NavigateDocument(int delta, string activeRawName)
        {
            RebuildFilteredDocs();
            if (_filteredDocsCache.Count == 0)
            {
                Plugin.AddLog("方向键切文档: 当前筛选列表为空");
                return;
            }

            int curIdx = _lastOpenedDocIdx;
            if (curIdx < 0 || curIdx >= _filteredDocsCache.Count ||
                (!string.IsNullOrEmpty(activeRawName) && _filteredDocsCache[curIdx].RawName != activeRawName))
            {
                if (!string.IsNullOrEmpty(activeRawName))
                {
                    int found = -1;
                    for (int i = 0; i < _filteredDocsCache.Count; i++)
                    {
                        if (_filteredDocsCache[i].RawName == activeRawName)
                        {
                            found = i;
                            break;
                        }
                    }
                    if (found >= 0) curIdx = found;
                }
            }

            int nextIdx;
            if (curIdx < 0 || curIdx >= _filteredDocsCache.Count)
                nextIdx = delta > 0 ? 0 : _filteredDocsCache.Count - 1;
            else
                nextIdx = (curIdx + delta + _filteredDocsCache.Count) % _filteredDocsCache.Count;

            var target = _filteredDocsCache[nextIdx];
            Plugin.AddLog($"方向键切文档 ({(delta > 0 ? "→ 下一份" : "← 上一份")}): [{nextIdx + 1}/{_filteredDocsCache.Count}] {target.DisplayName}");
            RequestOpenDocument(target.RawName, nextIdx);
        }

        private void RequestOpenDocument(string rawName, int filteredIdx)
        {
            if (_tpHoldFrames > 0) { Plugin.AddLog("正在传送，落地后再打开文档"); return; }
            _lastOpenedDocIdx = filteredIdx;
            _pendingOpenDoc = rawName;
            _pendingDocPhase = 1;
            if (_showWindow) ToggleWindow();
        }

        private static void ResetAllOpenDocuments(string targetRawName)
        {
            try
            {
                // 1. 若当前已有文档打开，先通知 UI Documents 正常 deactivate
                var docsRoot = FindByScenePath("UI OVERLAY CAM/UI Documents/DOCUMENTS");
                bool anyActive = false;
                if (docsRoot != null)
                {
                    Transform rt = docsRoot.transform;
                    for (int i = 0; i < rt.childCount; i++)
                    {
                        var ch = rt.GetChild(i);
                        if (ch != null && ch.gameObject.activeSelf)
                        {
                            anyActive = true;
                            ch.gameObject.SetActive(false);
                        }
                    }
                }
                if (anyActive)
                {
                    var fsm = FindUiDocumentsFsm(out _);
                    try { fsm?.SendEvent("deactivate"); } catch { }
                }

                // 2. 重置目标书本的 PAGE TURN 子页（防止上次翻到第 3 页残留与第 1 页重叠）
                if (docsRoot != null && !string.IsNullOrEmpty(targetRawName))
                {
                    var target = docsRoot.transform.Find(targetRawName);
                    var pt = target != null ? target.Find("PAGE TURN") : null;
                    if (pt != null)
                    {
                        for (int i = 0; i < pt.childCount; i++)
                        {
                            var pg = pt.GetChild(i);
                            if (pg == null) continue;
                            if (int.TryParse(pg.name.Trim(), out _) || pg.name == "Big Card")
                                pg.gameObject.SetActive(false);
                        }
                    }
                }
            }
            catch { }
        }

        private static void EnableDocumentMagnifier()
        {
            try
            {
                var mag = FindByScenePath("UI OVERLAY CAM/UI Documents/MAG - ANchor/Cosimo Mag");
                if (mag == null)
                {
                    Plugin.AddLog("自动放大镜: 未找到 Cosimo Mag");
                    return;
                }
                if (mag.transform.parent != null && !mag.transform.parent.gameObject.activeSelf)
                    mag.transform.parent.gameObject.SetActive(true);
                if (!mag.activeSelf)
                    mag.SetActive(true);
            }
            catch (Exception e)
            {
                Plugin.AddLog("自动放大镜异常: " + e.Message);
            }
        }

        private static void OpenDocumentNow(string rawName)
        {
            try
            {
                var fsm = FindUiDocumentsFsm(out var uiDocsGo);
                if (fsm == null || uiDocsGo == null)
                {
                    Plugin.AddLog("打开文档失败: 找不到 UI Documents FSM");
                    return;
                }
                if (!uiDocsGo.activeSelf) uiDocsGo.SetActive(true);

                // 使用隐藏代理对象传递精确名称，防止关闭时激活原场景内物体
                if (_docProxy == null)
                {
                    _docProxy = new GameObject(rawName);
                    _docProxy.SetActive(false);
                    UnityEngine.Object.DontDestroyOnLoad(_docProxy);
                }
                else
                {
                    _docProxy.name = rawName;
                    _docProxy.SetActive(false);
                }

                var clickedVar = fsm.FsmVariables?.GetFsmGameObject("Clicked Document");
                if (clickedVar != null) clickedVar.Value = _docProxy;
                fsm.SendEvent("Ui Doc");
                Plugin.AddLog($"已直达打开文档: {rawName}（右键/ESC 退出后按 F10 看下一份）");
            }
            catch (Exception e)
            {
                Plugin.AddLog($"打开文档异常 ({rawName}): {e.Message}");
            }
        }

        private static void CloseCurrentDocument()
        {
            try
            {
                var fsm = FindUiDocumentsFsm(out _);
                if (fsm != null)
                {
                    fsm.SendEvent("deactivate");
                    Plugin.AddLog("已发送关闭当前文档指令 (deactivate)");
                }
            }
            catch (Exception e)
            {
                Plugin.AddLog("关闭文档失败: " + e.Message);
            }
        }

        // 从室外回来：先沿路线走回门厅，再做室内传送
        private void TeleportEntranceHall()
        {
            if (_rtActive) return;
            var pl = ResolvePlayerRoot(out _, out _);
            var back = pl != null ? PathToHall(pl.position) : null;
            if (back != null) StartRoute(back, "门厅", true, TeleportEntranceHallDirect);
            else TeleportEntranceHallDirect();
        }

        [HideFromIl2Cpp]
        private void TeleportToPlaced(PlacedRoomInfo pr)
        {
            if (_rtActive) return;
            Action go = () => TeleportTo(pr.Position, $"{pr.DisplayName} [{pr.GridTag}]", TeleportMode.IndoorRoom, pr.RoomRef);
            var pl = ResolvePlayerRoot(out _, out _);
            var back = pl != null ? PathToHall(pl.position) : null;
            if (back != null) StartRoute(back, "门厅", true, () => ViaHall(go));
            else go();
        }

        private void TeleportEntranceHallDirect()
        {
            try
            {
                var eh = FindByScenePath("ROOMS/Entrance Hall");
                if (eh != null)
                {
                    var room = eh.GetComponent<Room>();
                    TeleportTo(eh.transform.position, "门厅 (Entrance Hall)", TeleportMode.IndoorRoom, room);
                    return;
                }
                var tile3 = FindByScenePath("__SYSTEM/THE GRID/Tile 3");
                Vector3 pos = tile3 != null ? tile3.transform.position : new Vector3(35f, 0f, 15f);
                TeleportTo(pos, "门厅 (Tile 3)", TeleportMode.IndoorRoom, null);
            }
            catch (Exception e)
            {
                Plugin.AddLog("回门厅失败: " + e.Message);
            }
        }

        private static Texture2D MakeTex(Color c)
        {
            var tex = new Texture2D(1, 1);
            tex.SetPixel(0, 0, c);
            tex.Apply();
            UnityEngine.Object.DontDestroyOnLoad(tex);
            return tex;
        }

        private void EnsureStyles()
        {
            if (!_fontInited)
            {
                _fontInited = true;
                try
                {
                    _cnFont = Font.CreateDynamicFontFromOSFont("Microsoft YaHei", 14);
                    if (_cnFont == null) _cnFont = Font.CreateDynamicFontFromOSFont("SimHei", 14);
                    if (_cnFont != null) UnityEngine.Object.DontDestroyOnLoad(_cnFont);
                }
                catch { }
            }

            if (_boxStyle != null) return;

            _bgTex = MakeTex(new Color(0.09f, 0.11f, 0.15f, 0.94f));
            _titleTex = MakeTex(new Color(0.14f, 0.24f, 0.36f, 0.98f));
            _btnTex = MakeTex(new Color(0.18f, 0.22f, 0.29f, 0.95f));
            _btnActTex = MakeTex(new Color(0.18f, 0.45f, 0.68f, 0.98f));

            _boxStyle = new GUIStyle(GUI.skin.box);
            _boxStyle.normal.background = _bgTex;
            _boxStyle.normal.textColor = Color.white;
            if (_cnFont != null) _boxStyle.font = _cnFont;

            _titleStyle = new GUIStyle(GUI.skin.box);
            _titleStyle.normal.background = _titleTex;
            _titleStyle.normal.textColor = Color.white;
            _titleStyle.alignment = TextAnchor.MiddleLeft;
            _titleStyle.fontSize = 15;
            _titleStyle.padding = new RectOffset(10, 10, 4, 4);
            if (_cnFont != null) _titleStyle.font = _cnFont;

            _labelStyle = new GUIStyle(GUI.skin.label);
            _labelStyle.normal.textColor = new Color(0.92f, 0.94f, 0.98f, 1f);
            _labelStyle.fontSize = 13;
            _labelStyle.wordWrap = true;
            if (_cnFont != null) _labelStyle.font = _cnFont;

            _btnStyle = new GUIStyle(GUI.skin.button);
            _btnStyle.normal.background = _btnTex;
            _btnStyle.hover.background = _btnActTex;
            _btnStyle.normal.textColor = Color.white;
            _btnStyle.hover.textColor = Color.white;
            _btnStyle.alignment = TextAnchor.MiddleLeft;
            _btnStyle.fontSize = 13;
            _btnStyle.padding = new RectOffset(8, 8, 4, 4);
            if (_cnFont != null) _btnStyle.font = _cnFont;

            _btnActiveStyle = new GUIStyle(_btnStyle);
            _btnActiveStyle.normal.background = _btnActTex;

            _tfStyle = new GUIStyle(GUI.skin.textField);
            _tfStyle.fontSize = 14;
            if (_cnFont != null) _tfStyle.font = _cnFont;

            _logStyle = new GUIStyle(GUI.skin.label);
            _logStyle.normal.textColor = new Color(0.76f, 0.90f, 0.78f, 1f);
            _logStyle.fontSize = 12;
            _logStyle.wordWrap = true;
            if (_cnFont != null) _logStyle.font = _cnFont;

            _hudStyle = new GUIStyle(GUI.skin.box);
            _hudStyle.normal.background = _bgTex;
            _hudStyle.normal.textColor = new Color(0.95f, 0.97f, 1f, 1f);
            _hudStyle.alignment = TextAnchor.MiddleCenter;
            _hudStyle.fontSize = 13;
            _hudStyle.padding = new RectOffset(12, 12, 4, 4);
            if (_cnFont != null) _hudStyle.font = _cnFont;
        }

        private void HandleDrag(Rect titleRect)
        {
            var e = Event.current;
            if (e == null) return;
            if (e.type == EventType.MouseDown && e.button == 0 && titleRect.Contains(e.mousePosition))
            {
                _dragging = true;
                _dragOffset = e.mousePosition - new Vector2(_winRect.x, _winRect.y);
                e.Use();
            }
            else if (e.type == EventType.MouseUp && e.button == 0)
            {
                _dragging = false;
            }
            else if (_dragging && e.type == EventType.MouseDrag)
            {
                _winRect.x = Mathf.Clamp(e.mousePosition.x - _dragOffset.x, 0f, Screen.width - 120f);
                _winRect.y = Mathf.Clamp(e.mousePosition.y - _dragOffset.y, 0f, Screen.height - 60f);
                e.Use();
            }
        }

        private void OnGUI()
        {
            if (DrawRouteCurtain()) return;
            if (!_showWindow)
            {
                _docSearchFocused = false;
                if (_arrowDocNav && IsAnyDocumentOpen(out string activeDoc))
                {
                    try
                    {
                        EnsureStyles();
                        string label = DocLabelCatalog.KnownLabels.TryGetValue(activeDoc, out string zh)
                            ? $"{zh} ({activeDoc})"
                            : activeDoc;
                        string posTag = "";
                        if (_filteredDocsCache.Count > 0)
                        {
                            int showIdx = _lastOpenedDocIdx;
                            if (showIdx < 0 || showIdx >= _filteredDocsCache.Count || _filteredDocsCache[showIdx].RawName != activeDoc)
                            {
                                showIdx = -1;
                                for (int i = 0; i < _filteredDocsCache.Count; i++)
                                {
                                    if (_filteredDocsCache[i].RawName == activeDoc) { showIdx = i; break; }
                                }
                            }
                            if (showIdx >= 0) posTag = $"[{showIdx + 1}/{_filteredDocsCache.Count}] ";
                        }
                        string hudText = $"{posTag}{label}   |   ← 上一份   → 下一份   |   F10 列表";
                        float w = Mathf.Min(Screen.width - 40f, Mathf.Max(420f, hudText.Length * 9.5f));
                        GUI.Box(new Rect((Screen.width - w) * 0.5f, 8f, w, 28f), hudText, _hudStyle);
                    }
                    catch { }
                }
                if (!string.IsNullOrEmpty(_tpToastText) && Time.unscaledTime < _tpToastUntil)
                {
                    try
                    {
                        EnsureStyles();
                        float tw = Mathf.Min(Screen.width - 40f, Mathf.Max(340f, _tpToastText.Length * 11f));
                        GUI.Box(new Rect((Screen.width - tw) * 0.5f, 42f, tw, 28f), _tpToastText, _hudStyle);
                    }
                    catch { }
                }
                return;
            }
            try
            {
                EnsureStyles();

                // 防止窗口超出屏幕
                _winRect.x = Mathf.Clamp(_winRect.x, 0f, Mathf.Max(0f, Screen.width - _winRect.width));
                _winRect.y = Mathf.Clamp(_winRect.y, 0f, Mathf.Max(0f, Screen.height - _winRect.height));

                Rect titleRect = new Rect(_winRect.x, _winRect.y, _winRect.width - 70f, 32f);
                HandleDrag(titleRect);

                GUI.Box(_winRect, "", _boxStyle);
                GUI.Box(new Rect(_winRect.x, _winRect.y, _winRect.width, 32f), "  蓝途王子辅助菜单  by IrisVess   [F10 开关 | F9 = 999]", _titleStyle);
                if (GUI.Button(new Rect(_winRect.x + _winRect.width - 66f, _winRect.y + 4f, 60f, 24f), "关闭", _btnStyle))
                {
                    ToggleWindow();
                    return;
                }

                GUILayout.BeginArea(new Rect(_winRect.x + 10f, _winRect.y + 38f, _winRect.width - 20f, _winRect.height - 46f));

                // 顶部标签页 + 快捷按钮
                GUILayout.BeginHorizontal(Array.Empty<GUILayoutOption>());
                if (GUILayout.Button("1. 抽选(169)", _tab == 0 ? _btnActiveStyle : _btnStyle, new[] { GUILayout.Height(28f) }))
                    _tab = 0;
                if (GUILayout.Button("2. 传送", _tab == 1 ? _btnActiveStyle : _btnStyle, new[] { GUILayout.Height(28f) }))
                {
                    _tab = 1;
                    RefreshPlacedRooms();
                }
                if (GUILayout.Button("3. 给道具", _tab == 2 ? _btnActiveStyle : _btnStyle, new[] { GUILayout.Height(28f) }))
                    _tab = 2;
                if (GUILayout.Button("4. 书本/文档", _tab == 3 ? _btnActiveStyle : _btnStyle, new[] { GUILayout.Height(28f) }))
                {
                    _tab = 3;
                    if (_docs.Count == 0) RefreshDocuments();
                }
                if (GUILayout.Button("F9 999", _btnStyle, new[] { GUILayout.Width(74f), GUILayout.Height(28f) }))
                    ApplyCheat999();
                GUILayout.EndHorizontal();

                GUILayout.Space(6f);

                if (_tab == 0) DrawDraftTab();
                else if (_tab == 1) DrawTeleportTab();
                else if (_tab == 2) DrawItemsTab();
                else DrawDocsTab();

                // 底部运行日志区
                GUILayout.Space(6f);
                GUILayout.Label("运行日志：", _labelStyle, Array.Empty<GUILayoutOption>());
                _logScroll = GUILayout.BeginScrollView(_logScroll, _boxStyle, new[] { GUILayout.Height(112f) });
                var logs = Plugin.SnapshotLogs();
                for (int i = logs.Length - 1; i >= 0; i--)
                    GUILayout.Label(logs[i], _logStyle, Array.Empty<GUILayoutOption>());
                GUILayout.EndScrollView();

                GUILayout.EndArea();
            }
            catch (Exception e)
            {
                Plugin.L?.LogError("[CheatMenu] OnGUI error: " + e.Message);
            }
        }

        private void DrawDraftTab()
        {
            // 当前锁定状态栏
            string status = Plugin.ArmedRoom == null
                ? "当前状态：未锁定（正常随机抽选）"
                : $"已锁定下一次抽选(3张全出)：{Plugin.ArmedRoom.ChineseName} ({Plugin.ArmedRoom.EnglishName}) [{Plugin.ArmedRoom.DoorShape} | 宝石:{Plugin.ArmedRoom.GemCost}]";
            GUILayout.Label(status, _labelStyle, Array.Empty<GUILayoutOption>());

            GUILayout.BeginHorizontal(Array.Empty<GUILayoutOption>());
            if (GUILayout.Button(Plugin.OneShot ? "[●] 仅下次生效一次" : "[ ] 仅下次生效一次", Plugin.OneShot ? _btnActiveStyle : _btnStyle, new[] { GUILayout.Height(24f) }))
                Plugin.OneShot = true;
            if (GUILayout.Button(!Plugin.OneShot ? "[●] 持续锁定" : "[ ] 持续锁定", !Plugin.OneShot ? _btnActiveStyle : _btnStyle, new[] { GUILayout.Height(24f) }))
                Plugin.OneShot = false;
            if (GUILayout.Button("取消锁定", _btnStyle, new[] { GUILayout.Width(90f), GUILayout.Height(24f) }))
            {
                Plugin.ArmedRoom = null;
                Plugin.OuterSlotsLeft = 0;
                Plugin.AddLog("已手动取消抽选锁定");
            }
            GUILayout.EndHorizontal();

            GUILayout.Space(4f);

            // 搜索框
            GUILayout.BeginHorizontal(Array.Empty<GUILayoutOption>());
            GUILayout.Label("搜索：", _labelStyle, new[] { GUILayout.Width(48f) });
            _search = GUILayout.TextField(_search ?? "", _tfStyle, Array.Empty<GUILayoutOption>());
            if (GUILayout.Button("清空", _btnStyle, new[] { GUILayout.Width(54f) }))
                _search = "";
            GUILayout.EndHorizontal();

            // 分类筛选
            GUILayout.BeginHorizontal(Array.Empty<GUILayoutOption>());
            if (GUILayout.Button("全部(169)", _filter == 0 ? _btnActiveStyle : _btnStyle, Array.Empty<GUILayoutOption>())) _filter = 0;
            if (GUILayout.Button("基础(110)", _filter == 1 ? _btnActiveStyle : _btnStyle, Array.Empty<GUILayoutOption>())) _filter = 1;
            if (GUILayout.Button("升级(59)", _filter == 2 ? _btnActiveStyle : _btnStyle, Array.Empty<GUILayoutOption>())) _filter = 2;
            if (GUILayout.Button("室外(8)", _filter == 3 ? _btnActiveStyle : _btnStyle, Array.Empty<GUILayoutOption>())) _filter = 3;
            GUILayout.EndHorizontal();

            GUILayout.Space(4f);

            // 房间列表
            string q = (_search ?? "").Trim().ToLowerInvariant();
            _roomScroll = GUILayout.BeginScrollView(_roomScroll, _boxStyle, new[] { GUILayout.Height(335f) });
            int shown = 0;
            foreach (var r in RoomCatalog.All)
            {
                if (_filter == 1 && r.IsUpgrade) continue;
                if (_filter == 2 && !r.IsUpgrade) continue;
                if (_filter == 3 && !r.IsOuter) continue;
                if (q.Length > 0 && !r.SearchKey.Contains(q)) continue;

                shown++;
                string tag = r.IsOuter ? "[室外] " : (r.IsSpecial ? "[特殊] " : (r.IsUpgrade ? "[升级] " : ""));
                string caption = $"{tag}{r.ChineseName}  ({r.EnglishName})   [{r.DoorShape} | 宝石:{r.GemCost}]";
                bool isSel = ReferenceEquals(Plugin.ArmedRoom, r);
                if (GUILayout.Button(caption, isSel ? _btnActiveStyle : _btnStyle, new[] { GUILayout.Height(25f) }))
                {
                    Plugin.ArmedRoom = r;
                    Plugin.OuterSlotsLeft = 3;
                    var go = Plugin.ResolveRoomEngine(r);
                    Plugin.AddLog($"已锁定: {r.ChineseName} ({r.EnglishName}) | 引擎={(go != null ? "就绪" : "待进入庄园")} | {r.DoorShape} | 宝石:{r.GemCost}");
                    if (r.GemCost > 0) Plugin.AddLog("提示: 该房需宝石，可按 F9 一键 999 宝石");
                    if (r.IsOuter) Plugin.AddLog("提示: 该房为室外房，建议去西门(Rustic Door)抽选");
                    if (r.IsSpecial) Plugin.AddLog("警告: 特殊常驻房重复抽选可能导致场景冲突，请慎用");
                }
            }
            if (shown == 0)
                GUILayout.Label("没有匹配的房间（支持搜中文名、英文名或 室外/升级）", _labelStyle, Array.Empty<GUILayoutOption>());
            GUILayout.EndScrollView();
        }

        private void DrawTeleportTab()
        {
            GUILayout.BeginHorizontal(Array.Empty<GUILayoutOption>());
            if (GUILayout.Button($"已放置房间 ({_placedRooms.Count})", _tpOutdoor ? _btnStyle : _btnActiveStyle, new[] { GUILayout.Height(28f) }))
            {
                _tpOutdoor = false;
                RefreshPlacedRooms();
            }
            if (GUILayout.Button("室外 / 自录路线", _tpOutdoor ? _btnActiveStyle : _btnStyle, new[] { GUILayout.Height(28f) }))
                _tpOutdoor = true;
            if (GUILayout.Button("回门厅", _btnStyle, new[] { GUILayout.Width(86f), GUILayout.Height(28f) }))
                TeleportEntranceHall();
            GUILayout.EndHorizontal();

            GUILayout.Space(4f);

            if (_tpOutdoor) { DrawRoutesPage(); return; }

            GUILayout.BeginHorizontal(Array.Empty<GUILayoutOption>());
            GUILayout.Label($"当前庄园已放置房间 ({_placedRooms.Count} 间)：点击安全传送", _labelStyle, Array.Empty<GUILayoutOption>());
            if (GUILayout.Button("刷新", _btnStyle, new[] { GUILayout.Width(64f), GUILayout.Height(24f) }))
                RefreshPlacedRooms();
            GUILayout.EndHorizontal();

            _tpScroll = GUILayout.BeginScrollView(_tpScroll, _boxStyle, new[] { GUILayout.Height(400f) });
            if (_placedRooms.Count == 0)
            {
                GUILayout.Label("暂无记录，请进入庄园后点击上方「刷新」。", _labelStyle, Array.Empty<GUILayoutOption>());
            }
            else
            {
                foreach (var pr in _placedRooms)
                {
                    if (GUILayout.Button($"[{pr.GridTag}]  {pr.DisplayName}", _btnStyle, new[] { GUILayout.Height(26f) }))
                        TeleportToPlaced(pr);
                }
            }
            GUILayout.EndScrollView();
        }

        private void DrawItemsTab()
        {
            GUILayout.BeginHorizontal(Array.Empty<GUILayoutOption>());
            if (GUILayout.Button("一键常用道具包（放大镜+铲子+大锤+开锁工具+门禁卡+骰子）", _btnActiveStyle, new[] { GUILayout.Height(28f) }))
                GiveStarterPack();
            GUILayout.EndHorizontal();

            GUILayout.Space(4f);
            GUILayout.BeginHorizontal(Array.Empty<GUILayoutOption>());
            GUILayout.Label("搜索：", _labelStyle, new[] { GUILayout.Width(48f) });
            _itemSearch = GUILayout.TextField(_itemSearch ?? "", _tfStyle, Array.Empty<GUILayoutOption>());
            if (GUILayout.Button("清空", _btnStyle, new[] { GUILayout.Width(54f) }))
                _itemSearch = "";
            GUILayout.EndHorizontal();

            GUILayout.BeginHorizontal(Array.Empty<GUILayoutOption>());
            if (GUILayout.Button($"全部({ItemCatalog.All.Length})", _itemFilter == 0 ? _btnActiveStyle : _btnStyle, Array.Empty<GUILayoutOption>())) _itemFilter = 0;
            if (GUILayout.Button("常用工具", _itemFilter == 1 ? _btnActiveStyle : _btnStyle, Array.Empty<GUILayoutOption>())) _itemFilter = 1;
            if (GUILayout.Button("钥匙&芯片", _itemFilter == 2 ? _btnActiveStyle : _btnStyle, Array.Empty<GUILayoutOption>())) _itemFilter = 2;
            if (GUILayout.Button("合成&特殊", _itemFilter == 3 ? _btnActiveStyle : _btnStyle, Array.Empty<GUILayoutOption>())) _itemFilter = 3;
            GUILayout.EndHorizontal();

            GUILayout.Space(4f);
            string q = (_itemSearch ?? "").Trim().ToLowerInvariant();
            _itemScroll = GUILayout.BeginScrollView(_itemScroll, _boxStyle, new[] { GUILayout.Height(365f) });
            int shown = 0;
            foreach (var it in ItemCatalog.All)
            {
                if (_itemFilter != 0 && it.Category != _itemFilter) continue;
                if (q.Length > 0 && !it.SearchKey.Contains(q)) continue;
                shown++;
                string tag = it.Category == 1 ? "[工具] " : (it.Category == 2 ? "[钥匙] " : "[合成/特殊] ");
                if (GUILayout.Button($"{tag}{it.ChineseName}  ({it.EnglishName})", _btnStyle, new[] { GUILayout.Height(26f) }))
                    GiveItem(it);
            }
            if (shown == 0)
                GUILayout.Label("没有匹配的道具（支持中/英文搜索，如：放大镜 / shovel / key）", _labelStyle, Array.Empty<GUILayoutOption>());
            GUILayout.EndScrollView();
        }

        private void DrawDocsTab()
        {
            // 构建当前筛选后的文档列表以支持「上一份 / 下一份」及方向键 ←/→
            RebuildFilteredDocs();

            string clickDoc = null;
            int clickIdx = -1;

            GUILayout.BeginHorizontal(Array.Empty<GUILayoutOption>());
            if (GUILayout.Button("◀ 上一份", _btnStyle, new[] { GUILayout.Height(26f) }) && _filteredDocsCache.Count > 0)
            {
                clickIdx = _lastOpenedDocIdx <= 0 ? _filteredDocsCache.Count - 1 : _lastOpenedDocIdx - 1;
                clickDoc = _filteredDocsCache[clickIdx].RawName;
            }
            if (GUILayout.Button("下一份 ▶", _btnActiveStyle, new[] { GUILayout.Height(26f) }) && _filteredDocsCache.Count > 0)
            {
                clickIdx = (_lastOpenedDocIdx + 1) % _filteredDocsCache.Count;
                clickDoc = _filteredDocsCache[clickIdx].RawName;
            }
            if (GUILayout.Button(_arrowDocNav ? "[●] ←/→切文档" : "[ ] ←/→切文档", _arrowDocNav ? _btnActiveStyle : _btnStyle, new[] { GUILayout.Width(110f), GUILayout.Height(26f) }))
                _arrowDocNav = !_arrowDocNav;
            if (GUILayout.Button(_autoMag ? "[●] 放大镜" : "[ ] 放大镜", _autoMag ? _btnActiveStyle : _btnStyle, new[] { GUILayout.Width(86f), GUILayout.Height(26f) }))
                _autoMag = !_autoMag;
            if (GUILayout.Button("刷新", _btnStyle, new[] { GUILayout.Width(48f), GUILayout.Height(26f) }))
                RefreshDocuments();
            if (GUILayout.Button("强关", _btnStyle, new[] { GUILayout.Width(48f), GUILayout.Height(26f) }))
                CloseCurrentDocument();
            GUILayout.EndHorizontal();

            GUILayout.Space(4f);
            GUILayout.BeginHorizontal(Array.Empty<GUILayoutOption>());
            GUILayout.Label("搜索：", _labelStyle, new[] { GUILayout.Width(48f) });
            GUI.SetNextControlName("CHEAT_DOC_SEARCH");
            _docSearch = GUILayout.TextField(_docSearch ?? "", _tfStyle, Array.Empty<GUILayoutOption>());
            _docSearchFocused = (GUI.GetNameOfFocusedControl() == "CHEAT_DOC_SEARCH");
            if (GUILayout.Button("清空", _btnStyle, new[] { GUILayout.Width(54f) }))
                _docSearch = "";
            GUILayout.EndHorizontal();

            GUILayout.BeginHorizontal(Array.Empty<GUILayoutOption>());
            if (GUILayout.Button($"全部({_docs.Count})", _docFilter == 0 ? _btnActiveStyle : _btnStyle, Array.Empty<GUILayoutOption>())) { _docFilter = 0; _lastOpenedDocIdx = -1; }
            if (GUILayout.Button("书本/日记", _docFilter == 1 ? _btnActiveStyle : _btnStyle, Array.Empty<GUILayoutOption>())) { _docFilter = 1; _lastOpenedDocIdx = -1; }
            if (GUILayout.Button("红信/信件", _docFilter == 2 ? _btnActiveStyle : _btnStyle, Array.Empty<GUILayoutOption>())) { _docFilter = 2; _lastOpenedDocIdx = -1; }
            if (GUILayout.Button("实验室/纸条", _docFilter == 3 ? _btnActiveStyle : _btnStyle, Array.Empty<GUILayoutOption>())) { _docFilter = 3; _lastOpenedDocIdx = -1; }
            if (GUILayout.Button("试卷/其他", _docFilter == 4 ? _btnActiveStyle : _btnStyle, Array.Empty<GUILayoutOption>())) { _docFilter = 4; _lastOpenedDocIdx = -1; }
            GUILayout.EndHorizontal();

            GUILayout.Label($"匹配 {_filteredDocsCache.Count} 份：打开「←/→切文档」后，看文档时按方向键可直接换上一份 / 下一份（右键/ESC 退出）", _labelStyle, Array.Empty<GUILayoutOption>());

            _docScroll = GUILayout.BeginScrollView(_docScroll, _boxStyle, new[] { GUILayout.Height(335f) });
            if (_docs.Count == 0)
            {
                GUILayout.Label("请先进入庄园游戏画面，再点击上方「刷新列表」。", _labelStyle, Array.Empty<GUILayoutOption>());
            }
            else if (_filteredDocsCache.Count == 0)
            {
                GUILayout.Label("没有匹配的文档/书本。", _labelStyle, Array.Empty<GUILayoutOption>());
            }
            else
            {
                for (int i = 0; i < _filteredDocsCache.Count; i++)
                {
                    var d = _filteredDocsCache[i];
                    bool isLast = (i == _lastOpenedDocIdx);
                    if (GUILayout.Button($"[{i + 1}]  {d.DisplayName}", isLast ? _btnActiveStyle : _btnStyle, new[] { GUILayout.Height(25f) }))
                    {
                        clickDoc = d.RawName;
                        clickIdx = i;
                    }
                }
            }
            GUILayout.EndScrollView();

            if (clickDoc != null)
                RequestOpenDocument(clickDoc, clickIdx);
        }
    }
}
