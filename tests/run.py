#!/usr/bin/env python3
"""特性化功能测试运行器（仓库根 ``tests/``）。

用法（在仓库根目录执行）::

    python tests/run.py                  # 运行全部特性（backend + frontend + deploy）
    python tests/run.py backend          # 只跑后端功能测试
    python tests/run.py frontend deploy  # 运行指定多个特性
    python tests/run.py --list           # 列出可用特性
    python tests/run.py backend -- -k rbac -x   # `--` 之后的参数透传给 pytest

实现说明：使用 `uv run --project backend pytest ...` 复用 backend 的测试依赖
（pytest / httpx / pyyaml 等），不额外维护一套 Python 环境。
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
TESTS_DIR = REPO_ROOT / "tests"

FEATURES: dict[str, str] = {
    "backend": "后端功能测试：认证、RBAC（角色/权限/部门/用户角色）、数据范围、兼容性契约",
    "frontend": "前端功能测试：构建产物、SPA 深链托管、生成客户端与同源 bundle 契约",
    "deploy": "部署功能测试：环境变量样例、Compose、Dockerfile、脚本与仓库布局",
}


def _print_list() -> None:
    print("可用特性（features）:")
    for name, description in FEATURES.items():
        print(f"  {name:<10} {description}")
    print("  all        运行全部特性")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="tests/run.py",
        description="按特性运行项目级功能测试；默认运行全部特性。",
    )
    parser.add_argument(
        "features",
        nargs="*",
        help="要运行的特性：backend / frontend / deploy / all（省略 = all）",
    )
    parser.add_argument("--list", action="store_true", help="列出可用特性")
    args, pytest_args = parser.parse_known_args(argv)

    if args.list:
        _print_list()
        return 0

    # 透传参数中可能残留单独的 "--"，去掉
    if pytest_args and pytest_args[0] == "--":
        pytest_args = pytest_args[1:]

    selected = args.features or ["all"]
    if "all" in selected:
        selected = list(FEATURES)

    unknown = [name for name in selected if name not in FEATURES]
    if unknown:
        print(f"未知特性: {', '.join(unknown)}；可用: {', '.join(FEATURES)} 或 all", file=sys.stderr)
        return 2

    uv = shutil.which("uv")
    if uv is None:
        print("未找到 uv 可执行文件：请先安装 uv（https://docs.astral.sh/uv/）", file=sys.stderr)
        return 2

    failures: list[str] = []
    for feature in selected:
        print(f"\n=== [{feature}] {FEATURES[feature]} ===", flush=True)
        command = [
            uv,
            "run",
            "--project",
            str(BACKEND_DIR),
            "pytest",
            "-c",
            str(TESTS_DIR / "pytest.ini"),
            str(TESTS_DIR / feature),
            "-q",
            *pytest_args,
        ]
        completed = subprocess.run(command, cwd=str(REPO_ROOT), check=False)
        if completed.returncode != 0:
            failures.append(feature)

    print("\n================ 功能测试汇总 ================")
    for feature in selected:
        status = "FAILED" if feature in failures else "PASSED"
        print(f"  {feature:<10} {status}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
