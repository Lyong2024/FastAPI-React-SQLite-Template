"""Deploy feature tests: Dockerfile & Dockerfile.dockerignore contract."""

from __future__ import annotations

from pathlib import Path


def test_dockerfile_stages_and_sources_exist(
    repo_root: Path, backend_dir: Path
) -> None:
    """Dockerfile 的每个 COPY 源都真实存在（以仓库根为构建上下文）。"""
    dockerfile = backend_dir / "Dockerfile"
    assert dockerfile.is_file()
    text = dockerfile.read_text(encoding="utf-8")

    # 关键阶段与指令
    assert "FROM oven/bun:1 AS frontend-build" in text
    assert "FROM python:3.14" in text
    assert 'CMD ["fastapi", "run"' in text
    # backend 作为独立 uv 项目安装（不再依赖根 workspace）
    assert "uv sync --frozen --no-install-project --extra all" in text
    assert "uv sync --frozen --extra all" in text
    assert "--package app" not in text

    # frontend 是独立的 Bun 项目：清单来自 frontend/ 而非仓库根
    assert "frontend/package.json frontend/bun.lock" in text
    assert "COPY package.json bun.lock" not in text

    # COPY 源路径（相对构建上下文 = 仓库根）
    copy_sources = (
        "frontend/package.json",
        "frontend/bun.lock",
        "frontend/packages",
        "frontend",
        "backend/scripts",
        "backend/alembic.ini",
        "backend/app",
    )
    for source in copy_sources:
        assert (repo_root / source).exists(), f"Dockerfile COPY source missing: {source}"

    # bind mount 的锁文件 / pyproject
    assert "source=backend/uv.lock" in text
    assert "source=backend/pyproject.toml" in text
    assert (backend_dir / "uv.lock").is_file()


def test_dockerfile_dockerignore_is_backend_owned(backend_dir: Path) -> None:
    """BuildKit 的 Dockerfile 专属忽略文件位于 backend/，覆盖运行期产物。"""
    ignore_file = backend_dir / "Dockerfile.dockerignore"
    assert ignore_file.is_file()
    text = ignore_file.read_text(encoding="utf-8")
    for entry in (
        "backend/.env",
        "backend/database",
        "backend/tests",
        "temp",
        "tests",
    ):
        assert entry in text.splitlines(), f"Dockerfile.dockerignore missing: {entry}"


def test_vite_build_output_matches_dockerfile_copy(frontend_dir: Path) -> None:
    """vite 构建产物目录（backend/app/frontend）与 Dockerfile 拷贝路径一致。"""
    vite = (frontend_dir / "vite.config.ts").read_text(encoding="utf-8")
    assert '"../backend/app/frontend"' in vite


def test_playwright_dockerfile_uses_standalone_frontend(
    repo_root: Path, frontend_dir: Path
) -> None:
    """Playwright 镜像同样以 frontend/ 为自包含 Bun 项目（不再引用根 package.json）。"""
    text = (frontend_dir / "Dockerfile.playwright").read_text(encoding="utf-8")
    assert "frontend/package.json frontend/bun.lock" in text
    assert "COPY package.json bun.lock" not in text
    assert (repo_root / "frontend" / "bun.lock").is_file()
