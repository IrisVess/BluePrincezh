#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
if ! command -v python3 >/dev/null 2>&1; then
    printf '%s\n' '缺少 python3，请先通过发行版的软件包管理器安装 Python 3。' >&2
    exit 1
fi
export PYTHONUTF8=1
exec python3 "$script_dir/common.py" restore "$@"
