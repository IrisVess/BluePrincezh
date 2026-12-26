#!/usr/bin/env python3
"""Blue Prince ZH installer for Linux (run through apply.sh / restore.sh)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


GAME_DATA_NAME = "BLUE PRINCE_Data"
PROCESS_NAME = "BLUE PRINCE.exe"
STEAM_APP_ID = "1569580"
SHA_RE = re.compile(r"^[0-9a-fA-F]{64}$")
CHUNK_SIZE = 1024 * 1024
LINUX_DISABLED_FONTS = (Path("BepInEx/BluePrinceJP/ZenKurenaido-Regular.ttf"),)


class InstallError(Exception):
    pass


@dataclass(frozen=True)
class Segment:
    rel: Path
    display: str
    offset: int
    length: int


@dataclass(frozen=True)
class Entry:
    rel: Path
    display: str
    mode: str
    offset: int
    length: int
    orig_sha: str
    new_sha: str
    segments: tuple[Segment, ...]


@dataclass(frozen=True)
class Part:
    rel: Path
    display: str
    sha: str
    size: int | None


@dataclass(frozen=True)
class Manifest:
    entries: tuple[Entry, ...]
    parts: tuple[Part, ...]
    version: str


def say(message: str = "") -> None:
    print(message, flush=True)


def colored(message: str, color: str, *, err: bool = False) -> str:
    stream = sys.stderr if err else sys.stdout
    if not stream.isatty() or os.environ.get("NO_COLOR") is not None:
        return message
    code = {"red": "31", "green": "32", "yellow": "33"}[color]
    return f"\033[{code}m{message}\033[0m"


def warning(message: str) -> None:
    say(colored(message, "yellow"))


def error(message: str) -> None:
    print(colored(message, "red", err=True), file=sys.stderr, flush=True)


def _safe_rel(raw: object, what: str) -> Path:
    if not isinstance(raw, str) or not raw or "\x00" in raw:
        raise InstallError(f"{what} 的相对路径无效")
    # 清单由 Windows 脚本生成；在 Linux 上统一按 / 解释分隔符。
    value = raw.replace("\\", "/")
    if value.startswith("/") or re.match(r"^[A-Za-z]:", value):
        raise InstallError(f"{what} 不能使用绝对路径: {raw}")
    parts = [part for part in value.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        raise InstallError(f"{what} 包含越界路径: {raw}")
    return Path(*parts)


def _nonnegative_int(value: object, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise InstallError(f"{what} 不是有效的非负整数")
    return value


def _sha(value: object, what: str) -> str:
    if not isinstance(value, str) or not SHA_RE.fullmatch(value):
        raise InstallError(f"{what} 不是有效的 SHA-256")
    return value.lower()


def _read_json(path: Path) -> dict:
    try:
        with path.open("r", encoding="utf-8-sig") as stream:
            value = json.load(stream)
    except FileNotFoundError as exc:
        raise InstallError(f"找不到 {path.name}") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise InstallError(f"无法读取 {path.name}: {exc}") from exc
    if not isinstance(value, dict):
        raise InstallError(f"{path.name} 的顶层必须是 JSON 对象")
    return value


def _parse_entry(raw: object, index: int) -> Entry:
    what = f"manifest.json 第 {index} 项"
    if not isinstance(raw, dict):
        raise InstallError(f"{what} 不是对象")
    display = raw.get("file")
    rel = _safe_rel(display, f"{what} 的文件")
    mode = raw.get("mode", "range")
    if mode not in ("range", "file"):
        raise InstallError(f"{what} 的 mode 无效: {mode!r}")
    orig_sha = _sha(raw.get("origSha"), f"{what} 的 origSha")
    new_sha = _sha(raw.get("newSha"), f"{what} 的 newSha")
    offset = 0
    length = 0
    if mode == "range":
        offset = _nonnegative_int(raw.get("offset"), f"{what} 的 offset")
        length = _nonnegative_int(raw.get("length"), f"{what} 的 length")
        if length == 0:
            raise InstallError(f"{what} 的 length 必须大于 0")
    else:
        for key in ("origSize", "newSize"):
            if key in raw:
                _nonnegative_int(raw[key], f"{what} 的 {key}")

    raw_segments = raw.get("segments")
    if not isinstance(raw_segments, list) or not raw_segments:
        raise InstallError(f"{what} 缺少 segments")
    segments: list[Segment] = []
    for number, raw_segment in enumerate(raw_segments):
        if not isinstance(raw_segment, list) or len(raw_segment) != 3:
            raise InstallError(f"{what} 的第 {number} 个分片格式无效")
        name, part_offset, part_length = raw_segment
        part_rel = _safe_rel(name, f"{what} 的分片")
        part_offset = _nonnegative_int(part_offset, f"{what} 的分片偏移")
        part_length = _nonnegative_int(part_length, f"{what} 的分片长度")
        segments.append(Segment(part_rel, name, part_offset, part_length))
    if mode == "range" and sum(segment.length for segment in segments) != length:
        raise InstallError(f"{what} 的分片总长度与 length 不一致")
    return Entry(rel, display, mode, offset, length, orig_sha, new_sha, tuple(segments))


def _parse_manifest(path: Path, *, require_parts: bool) -> Manifest:
    raw = _read_json(path)
    raw_entries = raw.get("entries")
    if not isinstance(raw_entries, list):
        raise InstallError(f"{path.name} 缺少 entries 列表")
    entries = tuple(_parse_entry(item, index) for index, item in enumerate(raw_entries))
    parts: list[Part] = []
    raw_parts = raw.get("parts", [])
    if not isinstance(raw_parts, list):
        raise InstallError(f"{path.name} 的 parts 不是列表")
    for index, raw_part in enumerate(raw_parts):
        if not isinstance(raw_part, dict):
            raise InstallError(f"{path.name} 的第 {index} 个分片不是对象")
        display = raw_part.get("name")
        rel = _safe_rel(display, f"{path.name} 的分片路径")
        size = raw_part.get("size")
        if size is not None:
            size = _nonnegative_int(size, f"{path.name} 分片 {display} 的 size")
        parts.append(Part(rel, display, _sha(raw_part.get("sha"), f"{path.name} 分片 {display} 的 sha"), size))
    if require_parts and not parts and entries:
        raise InstallError(f"{path.name} 缺少 parts 列表")
    version = raw.get("version") if isinstance(raw.get("version"), str) else "未知版本"
    return Manifest(entries, tuple(parts), version)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            block = stream.read(CHUNK_SIZE)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def _read_range(path: Path, offset: int, length: int) -> bytes:
    with path.open("rb") as stream:
        stream.seek(offset)
        chunks: list[bytes] = []
        remaining = length
        while remaining:
            block = stream.read(min(CHUNK_SIZE, remaining))
            if not block:
                raise InstallError(f"文件太短: {path}")
            chunks.append(block)
            remaining -= len(block)
    return b"".join(chunks)


def _sha256_range(path: Path, offset: int, length: int) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        stream.seek(offset)
        remaining = length
        while remaining:
            block = stream.read(min(CHUNK_SIZE, remaining))
            if not block:
                raise InstallError(f"文件太短: {path}")
            digest.update(block)
            remaining -= len(block)
    return digest.hexdigest()


def _write_range(path: Path, offset: int, data: bytes) -> None:
    with path.open("r+b") as stream:
        stream.seek(offset)
        written = stream.write(data)
        if written != len(data):
            raise OSError(f"写入不完整: {path}")
        stream.flush()
        os.fsync(stream.fileno())


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=".bpzh-", suffix=".tmp", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        mode = (path.stat() if path.exists() else None)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if mode is not None:
            os.chmod(temporary, mode.st_mode & 0o7777)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _atomic_copy_file(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=".bpzh-", suffix=".tmp", dir=target.parent)
    temporary = Path(temporary_name)
    try:
        with source.open("rb") as source_stream, os.fdopen(descriptor, "wb") as target_stream:
            shutil.copyfileobj(source_stream, target_stream, CHUNK_SIZE)
            target_stream.flush()
            os.fsync(target_stream.fileno())
        original = target.stat() if target.exists() else source.stat()
        os.chmod(temporary, original.st_mode & 0o7777)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def _entry_bytes(root: Path, entry: Entry) -> bytes:
    result = bytearray()
    for segment in entry.segments:
        part_path = root / "data" / segment.rel
        if not part_path.is_file():
            raise InstallError(f"缺少 data/{segment.display}")
        result.extend(_read_range(part_path, segment.offset, segment.length))
    return bytes(result)


def _entry_state(data_dir: Path, entry: Entry) -> str:
    target = data_dir / entry.rel
    if not target.is_file():
        raise InstallError(f"找不到游戏文件 {entry.display}")
    if entry.mode == "file":
        current = sha256_file(target)
    else:
        current = _sha256_range(target, entry.offset, entry.length)
    if current == entry.new_sha:
        return "new"
    if current == entry.orig_sha:
        return "orig"
    return "other"


def _check_parts(root: Path, manifest: Manifest) -> None:
    for part in manifest.parts:
        path = root / "data" / part.rel
        if not path.is_file():
            raise InstallError(f"缺少 data/{part.display}，请重新下载完整的包。")
        if part.size is not None and path.stat().st_size != part.size:
            raise InstallError(f"data/{part.display} 已损坏，请重新下载。")
        if sha256_file(path) != part.sha:
            raise InstallError(f"data/{part.display} 已损坏，请重新下载。")


def _vdf_unescape(value: str) -> str:
    return value.replace("\\\\", "\\").replace('\\"', '"')


def _library_candidates(steam_root: Path) -> list[Path]:
    libraries = [steam_root]
    vdf = steam_root / "steamapps" / "libraryfolders.vdf"
    try:
        text = vdf.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return libraries
    pattern = re.compile(r'"path"\s+"((?:\\.|[^"\\])*)"')
    for match in pattern.finditer(text):
        library = Path(_vdf_unescape(match.group(1))).expanduser()
        if library.is_absolute():
            libraries.append(library)
    return libraries


def _steam_roots() -> list[Path]:
    home = Path.home()
    roots: list[Path] = []
    for variable in ("STEAM_COMPAT_CLIENT_INSTALL_PATH", "STEAM_ROOT"):
        value = os.environ.get(variable)
        if value:
            roots.append(Path(value).expanduser())
    xdg_data = os.environ.get("XDG_DATA_HOME")
    if xdg_data:
        roots.append(Path(xdg_data).expanduser() / "Steam")
    roots.extend(
        [
            home / ".steam" / "steam",
            home / ".steam" / "root",
            home / ".local" / "share" / "Steam",
            home / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam",
            home / ".var" / "app" / "com.valvesoftware.Steam" / "Steam",
            home / "snap" / "steam" / "common" / ".local" / "share" / "Steam",
            home / "snap" / "steam" / "common" / ".steam" / "steam",
        ]
    )
    return roots


def _is_game_dir(path: Path) -> bool:
    return (path / GAME_DATA_NAME).is_dir()


def _find_game(root: Path, explicit: str) -> Path:
    if explicit:
        candidate = Path(explicit).expanduser()
        if candidate.is_file() and candidate.name.casefold() == PROCESS_NAME.casefold():
            candidate = candidate.parent
        if not _is_game_dir(candidate):
            raise InstallError(f"指定的目录里没有 {GAME_DATA_NAME}: {candidate}")
        return candidate.resolve()

    candidates: list[Path] = []
    environment_game = os.environ.get("BLUE_PRINCE_GAME")
    if environment_game:
        candidates.append(Path(environment_game).expanduser())
    candidates.append(root.parent)

    seen_libraries: set[str] = set()
    for steam_root in _steam_roots():
        for library in _library_candidates(steam_root):
            key = os.path.normpath(str(library))
            if key in seen_libraries:
                continue
            seen_libraries.add(key)
            candidates.append(library / "steamapps" / "common" / "Blue Prince")

    for candidate in candidates:
        try:
            if _is_game_dir(candidate):
                return candidate.resolve()
        except OSError:
            continue

    if not sys.stdin.isatty():
        raise InstallError(f"找不到游戏目录（需包含 {GAME_DATA_NAME}）。请用 --game 指定，例如: ./apply.sh --game '/路径/Blue Prince'")
    while True:
        try:
            answer = input("请输入游戏目录（包含 BLUE PRINCE.exe 的文件夹）: ").strip().strip('"\'')
        except EOFError as exc:
            raise InstallError("未输入游戏目录") from exc
        if answer:
            candidate = Path(answer).expanduser()
            if _is_game_dir(candidate):
                return candidate.resolve()
        warning(f"这个目录里没有 {GAME_DATA_NAME}，请重新输入。")


def _game_running() -> bool:
    proc = Path("/proc")
    if not proc.is_dir():
        return False
    expected = PROCESS_NAME.casefold()
    try:
        processes = list(proc.iterdir())
    except OSError:
        return False
    for process in processes:
        if not process.name.isdigit():
            continue
        try:
            comm = (process / "comm").read_bytes().decode("utf-8", errors="replace").rstrip("\n")
        except OSError:
            comm = ""
        if comm.casefold() == expected:
            return True
        try:
            arguments = (process / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        for argument in arguments:
            name = argument.replace(b"\\", b"/").rsplit(b"/", 1)[-1]
            if name.decode("utf-8", errors="ignore").casefold() == expected:
                return True
    return False


def _ensure_game_closed() -> None:
    if _game_running():
        raise InstallError("游戏正在运行，请先关闭游戏再运行。")


def _game_steam_root(game_dir: Path) -> Path | None:
    """Return the Steam root when game_dir is in steamapps/common."""
    if game_dir.parent.name == "common" and game_dir.parent.parent.name == "steamapps":
        return game_dir.parents[2]
    return None


def _proton_prefix(game_dir: Path) -> Path | None:
    roots: list[Path] = []
    game_root = _game_steam_root(game_dir)
    if game_root is not None:
        roots.append(game_root)
    roots.extend(_steam_roots())
    seen: set[str] = set()
    for steam_root in roots:
        key = os.path.normpath(str(steam_root))
        if key in seen:
            continue
        seen.add(key)
        prefix = steam_root / "steamapps" / "compatdata" / STEAM_APP_ID / "pfx"
        if (prefix / "user.reg").is_file():
            return prefix
    return None


def _proton_wine_binary(game_dir: Path) -> Path | None:
    roots: list[Path] = []
    game_root = _game_steam_root(game_dir)
    if game_root is not None:
        roots.append(game_root)
    roots.extend(_steam_roots())
    seen: set[str] = set()
    for steam_root in roots:
        key = os.path.normpath(str(steam_root))
        if key in seen:
            continue
        seen.add(key)
        directories = [steam_root / "steamapps" / "common", steam_root / "compatibilitytools.d"]
        for directory in directories:
            try:
                entries = sorted(directory.iterdir(), key=lambda item: item.name.casefold())
            except OSError:
                continue
            for entry in entries:
                wine = entry / "files" / "bin" / "wine"
                if ("proton" in entry.name.casefold() or directory.name == "compatibilitytools.d") and wine.is_file():
                    return wine
    return None


def _proton_override_present(prefix: Path) -> bool:
    try:
        lines = (prefix / "user.reg").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return False
    # Wine's user.reg escapes each backslash in section names.
    section = r"[software\\wine\\appdefaults\\blue prince.exe\\dlloverrides]"
    in_section = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("["):
            closing = stripped.find("]")
            in_section = closing >= 0 and stripped[: closing + 1].casefold() == section
            continue
        if not in_section:
            continue
        match = re.fullmatch(r'"winhttp"\s*=\s*"([^"]*)"', stripped, flags=re.IGNORECASE)
        if match and match.group(1).casefold() in ("native,builtin", "native"):
            return True
    return False


def _configure_proton(game_dir: Path) -> None:
    """Make Wine load the local Doorstop winhttp proxy instead of builtin winhttp."""
    if _game_steam_root(game_dir) is None:
        return
    prefix = _proton_prefix(game_dir)
    if prefix is None:
        warning("      尚未找到 Blue Prince 的 Proton 前缀，无法自动配置 winhttp 加载。")
        warning('      首次安装时，请在 Steam 的启动选项里填写: WINEDLLOVERRIDES="winhttp=n,b" %command%')
        return
    if _proton_override_present(prefix):
        say("      Proton 已配置：BLUE PRINCE.exe 使用 Doorstop winhttp 加载器。")
        return
    wine = _proton_wine_binary(game_dir)
    if wine is None:
        warning("      已找到 Proton 前缀，但没有可用的 Proton Wine 程序来自动配置 winhttp。")
        warning('      请在 Steam 的启动选项里填写: WINEDLLOVERRIDES="winhttp=n,b" %command%')
        return
    environment = os.environ.copy()
    environment["WINEPREFIX"] = str(prefix)
    environment["WINEDEBUG"] = "-all"
    key = r"HKCU\Software\Wine\AppDefaults\BLUE PRINCE.exe\DllOverrides"
    try:
        result = subprocess.run(
            [str(wine), "reg", "add", key, "/v", "winhttp", "/t", "REG_SZ", "/d", "native,builtin", "/f"],
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        warning(f"      自动配置 Proton winhttp 失败: {exc}")
        warning('      请在 Steam 的启动选项里填写: WINEDLLOVERRIDES="winhttp=n,b" %command%')
        return
    if result.returncode != 0 or not _proton_override_present(prefix):
        warning("      自动配置 Proton winhttp 失败，BepInEx 可能不会被加载。")
        warning('      请在 Steam 的启动选项里填写: WINEDLLOVERRIDES="winhttp=n,b" %command%')
        return
    say("      Proton 已配置：BLUE PRINCE.exe 使用 Doorstop winhttp 加载器。")


def _backup_path(root: Path, index: int) -> Path:
    return root / "backup" / f"{index:03d}.bin"


def _restore_old_patch(root: Path, data_dir: Path) -> int:
    backup_dir = root / "backup"
    old_dir = root / "old_manifests"
    if not backup_dir.is_dir() or not old_dir.is_dir():
        return 0
    pool: dict[str, Path] = {}
    for backup in sorted(backup_dir.glob("*.bin")):
        if backup.is_file():
            try:
                pool[sha256_file(backup)] = backup
            except OSError:
                continue
    restored = 0
    for old_manifest in sorted(old_dir.glob("*.json")):
        try:
            manifest = _parse_manifest(old_manifest, require_parts=False)
        except (InstallError, OSError):
            continue
        for entry in manifest.entries:
            backup = pool.get(entry.orig_sha)
            if backup is None or not (data_dir / entry.rel).is_file():
                continue
            try:
                if _entry_state(data_dir, entry) != "new":
                    continue
                target = data_dir / entry.rel
                if entry.mode == "file":
                    _atomic_copy_file(backup, target)
                else:
                    data = _read_range(backup, 0, entry.length)
                    if hashlib.sha256(data).hexdigest() != entry.orig_sha:
                        continue
                    _write_range(target, entry.offset, data)
                restored += 1
            except (InstallError, OSError):
                continue
    return restored


def _source_files(game_files: Path) -> list[tuple[Path, Path]]:
    if not game_files.is_dir():
        raise InstallError("缺少 game_files 文件夹，请重新下载完整的包。")
    result: list[tuple[Path, Path]] = []
    for directory, _, names in os.walk(game_files, followlinks=False):
        base = Path(directory)
        for name in sorted(names):
            source = base / name
            if source.is_file():
                result.append((source, source.relative_to(game_files)))
    return result


def _check_required_plugins(game_files: Path) -> None:
    fixes = game_files / "BepInEx" / "plugins" / "BluePrinceZHFixes"
    if not fixes.is_dir():
        return
    for name in ("BluePrinceLogicReadFix.dll", "BluePrinceDisplayFix.dll"):
        if not (fixes / name).is_file():
            raise InstallError(f"缺少必装修复插件 {name}（DisplayFix 与翻译表存在强依赖，不可省略），请重新下载完整包。")


def _install_game_files(root: Path, game_dir: Path) -> int:
    game_files = root / "game_files"
    sources = _source_files(game_files)
    _check_required_plugins(game_files)
    if (game_files / "BepInEx" / "plugins" / "BluePrinceZHFixes").is_dir():
        say("      修复插件：LogicReadFix（逻辑读文本）+ DisplayFix（必装展示修正）+ ToggleFix（Ctrl 切换）")
    copied = 0
    for source, relative in sources:
        # Zen Kurenaido's TMP atlas pre-population blocks the Unity main thread under
        # Wine/Proton. BluePrinceJP automatically falls back to Noto when it is absent.
        if relative in LINUX_DISABLED_FONTS:
            continue
        _atomic_copy_file(source, game_dir / relative)
        copied += 1
    for relative in LINUX_DISABLED_FONTS:
        target = game_dir / relative
        disabled = Path(str(target) + ".linux-disabled")
        if target.is_file():
            os.replace(target, disabled)
        if disabled.is_file():
            say(f"      Linux 兼容处理：已禁用会卡死的 {relative.name}，手写体回退到 Noto Sans。")
    return copied


def _backup_entry(root: Path, data_dir: Path, entry: Entry, index: int) -> None:
    backup = _backup_path(root, index)
    if backup.is_file():
        try:
            if sha256_file(backup) == entry.orig_sha:
                return
        except OSError:
            pass
    target = data_dir / entry.rel
    if entry.mode == "file":
        _atomic_copy_file(target, backup)
    else:
        _atomic_write_bytes(backup, _read_range(target, entry.offset, entry.length))
    if sha256_file(backup) != entry.orig_sha:
        raise InstallError(f"原始数据备份校验失败: {backup}")


def _apply(root: Path, explicit_game: str) -> int:
    game_dir = _find_game(root, explicit_game)
    data_dir = game_dir / GAME_DATA_NAME
    say(f"游戏目录: {game_dir}")
    _ensure_game_closed()
    manifest = _parse_manifest(root / "manifest.json", require_parts=True)

    say("[1/5] 检查补丁数据...")
    _check_parts(root, manifest)

    say("[2/5] 检查游戏文件...")
    states = [_entry_state(data_dir, entry) for entry in manifest.entries]
    if "other" in states:
        restored = _restore_old_patch(root, data_dir)
        if restored > 0:
            say(f"      检测到旧版本汉化，已用 backup 还原 {restored} 项，继续安装新版本。")
        states = [_entry_state(data_dir, entry) for entry in manifest.entries]
    if "other" in states:
        bad = manifest.entries[states.index("other")]
        error(f"游戏文件 {bad.display} 和补丁对不上，已停止，没有写入新补丁。")
        warning("装过旧版本的话：把新版本解压到旧版本的文件夹里（重名文件全部替换），再运行 apply.sh；")
        warning("旧版本文件夹已经删了的话：先在 Steam 里「验证游戏文件完整性」，再运行 apply.sh。")
        return 1

    # 先验证待写入的每一项，避免数据与清单不一致时写了一半才发现。
    pending = [(index, entry) for index, entry in enumerate(manifest.entries) if states[index] == "orig"]
    for index, entry in pending:
        if hashlib.sha256(_entry_bytes(root, entry)).hexdigest() != entry.new_sha:
            raise InstallError(f"补丁数据校验失败（第 {index} 项）")
    _check_required_plugins(root / "game_files")
    _source_files(root / "game_files")

    say("[3/5] 安装文字汉化（BepInEx be.793、原版 BluePrinceJP、修复插件、翻译表、字体）...")
    copied = _install_game_files(root, game_dir)
    say(f"      已复制 {copied} 个文件。")

    if pending:
        say("[4/5] 备份原始数据...")
        for index, entry in pending:
            _backup_entry(root, data_dir, entry, index)
        say("[5/5] 写入贴图、场景和视频补丁...")
        for index, entry in pending:
            target = data_dir / entry.rel
            data = _entry_bytes(root, entry)
            if hashlib.sha256(data).hexdigest() != entry.new_sha:
                raise InstallError(f"补丁数据校验失败（第 {index} 项）")
            if entry.mode == "file":
                _atomic_write_bytes(target, data)
            else:
                _write_range(target, entry.offset, data)
        for entry in manifest.entries:
            if _entry_state(data_dir, entry) != "new":
                raise InstallError(f"写入后校验失败: {entry.display}，请运行 restore.sh")
    else:
        say("[4/5][5/5] 贴图、场景和视频已经是汉化版，跳过。")

    _configure_proton(game_dir)
    say(colored(f"\n全部完成！{manifest.version} 的文字、贴图、场景标题和过场视频字幕都已换成中文。", "green"))
    say("第一次启动游戏会比平时慢一两分钟（BepInEx 在生成文件），属正常现象。")
    say("原始数据备份在本文件夹的 backup 里，想恢复英文请运行 restore.sh，不要删 backup。")
    return 0


def _restore(root: Path, explicit_game: str) -> int:
    game_dir = _find_game(root, explicit_game)
    data_dir = game_dir / GAME_DATA_NAME
    say(f"游戏目录: {game_dir}")
    _ensure_game_closed()
    manifest = _parse_manifest(root / "manifest.json", require_parts=False)

    states = [_entry_state(data_dir, entry) for entry in manifest.entries]
    plans: list[tuple[int, Entry]] = []
    missing = 0
    for index, (entry, state) in enumerate(zip(manifest.entries, states)):
        if state == "orig":
            continue
        if state != "new":
            warning(f"第 {index} 项和补丁对不上，跳过（{entry.display}）")
            continue
        backup = _backup_path(root, index)
        if not backup.is_file():
            missing += 1
            continue
        try:
            valid = sha256_file(backup) == entry.orig_sha
        except OSError:
            valid = False
        if not valid:
            warning(f"备份 {backup} 已损坏，跳过")
            continue
        plans.append((index, entry))

    restored = 0
    for index, entry in plans:
        backup = _backup_path(root, index)
        target = data_dir / entry.rel
        if entry.mode == "file":
            _atomic_copy_file(backup, target)
        else:
            _write_range(target, entry.offset, _read_range(backup, 0, entry.length))
        if _entry_state(data_dir, entry) != "orig":
            raise InstallError(f"还原后校验失败: {entry.display}")
        restored += 1

    if missing > 0:
        warning(f"有 {missing} 项没有备份（不是用安装脚本装的），请在 Steam 里对游戏「验证文件完整性」来恢复原版。")
    say(colored(f"已还原 {restored} 项。", "green"))
    say("文字汉化仍保留；需要看英文原文时，可在游戏里按左 Ctrl。")
    return 0


def _parser(mode: str) -> argparse.ArgumentParser:
    action = "安装" if mode == "apply" else "还原"
    parser = argparse.ArgumentParser(
        prog=f"./{mode}.sh",
        description=f"Blue Prince 简体中文汉化 - Linux {action}脚本",
    )
    parser.add_argument("game_path", nargs="?", help="游戏目录（包含 BLUE PRINCE.exe）")
    parser.add_argument("--game", dest="game_option", metavar="目录", help="与位置参数相同，可明确指定游戏目录")
    return parser


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] not in ("apply", "restore"):
        error("用法: common.py {apply|restore} [游戏目录]")
        return 2
    mode = argv[1]
    parser = _parser(mode)
    args = parser.parse_args(argv[2:])
    if args.game_path and args.game_option:
        parser.error("位置参数与 --game 只能使用一个")
    game_path = args.game_option or args.game_path or ""
    root = Path(__file__).resolve().parent
    try:
        return _apply(root, game_path) if mode == "apply" else _restore(root, game_path)
    except InstallError as exc:
        error(f"出错了: {exc}")
        return 1
    except (OSError, UnicodeError, ValueError) as exc:
        error(f"出错了: {exc}")
        return 1
    except KeyboardInterrupt:
        error("\n已取消。")
        return 130


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
