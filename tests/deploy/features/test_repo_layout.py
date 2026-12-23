"""Deploy feature tests: backend-centric repository layout, OSS files, markdown links."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path


def test_backend_centric_root_layout(repo_root: Path) -> None:
    """根目录保持精简：部署与 Python 工程配置全部在 backend/ 下。"""
    for name in ("backend", "frontend", "tests"):
        assert (repo_root / name).is_dir(), f"missing directory: {name}"

    # 后端拥有的部署/工程文件 + 前端拥有的 JS 工程文件都不应出现在仓库根
    not_in_root = (
        "compose.yml",
        "compose.override.yml",
        "compose.deploy.yml",
        ".env",
        ".env.example",
        "pyproject.toml",
        "uv.lock",
        ".dockerignore",
        ".python-version",
        "scripts",
        "package.json",
        "bun.lock",
        "node_modules",
        "packages",
        "docs",
        "CHANGELOG.md",
    )
    leftover = [name for name in not_in_root if (repo_root / name).exists()]
    assert not leftover, f"root still contains owned artefacts: {leftover}"


def test_frontend_is_a_standalone_bun_project(frontend_dir: Path) -> None:
    """frontend/ 自包含 Bun 工程：package.json、bun.lock、workspace 邮件模板。"""
    assert (frontend_dir / "package.json").is_file()
    assert (frontend_dir / "bun.lock").is_file()
    assert (frontend_dir / "packages" / "react-email" / "package.json").is_file()
    import json

    manifest = json.loads((frontend_dir / "package.json").read_text(encoding="utf-8"))
    assert manifest.get("workspaces") == ["packages/*"]
    for script in ("dev", "build", "lint", "generate-client", "test"):
        assert script in manifest["scripts"]


def test_backend_owns_deploy_and_environment_files(
    backend_dir: Path, deploy_dir: Path
) -> None:
    for name in (
        "compose.yml",
        "compose.override.yml",
        "compose.deploy.yml",
    ):
        assert (deploy_dir / name).is_file(), f"missing backend/deploy/{name}"
    assert (deploy_dir / "scripts" / "docker-e2e.sh").is_file()

    for name in (
        "Dockerfile",
        "Dockerfile.dockerignore",
        ".env.example",
        ".python-version",
        "pyproject.toml",
        "uv.lock",
        "alembic.ini",
    ):
        assert (backend_dir / name).is_file(), f"missing backend/{name}"

    assert (backend_dir / ".python-version").read_text(encoding="utf-8").strip() == "3.14"
    assert (backend_dir / "database").is_dir()
    assert (backend_dir / "database" / ".gitkeep").is_file()


def test_backend_scripts_are_present(backend_dir: Path) -> None:
    for name in (
        "prestart.sh",
        "test.sh",
        "lint.sh",
        "format.sh",
        "tests-start.sh",
        "generate-client.sh",
    ):
        assert (backend_dir / "scripts" / name).is_file(), f"missing scripts/{name}"


def test_feature_test_suite_lives_at_root(tests_dir: Path, repo_root: Path) -> None:
    """仓库根 tests/ 按特性组织：backend / frontend / deploy + 运行器。"""
    for feature in ("backend", "frontend", "deploy"):
        feature_dir = tests_dir / feature / "features"
        assert feature_dir.is_dir(), f"missing tests/{feature}/features"
        assert list(feature_dir.glob("test_*.py")), f"no feature tests in {feature_dir}"
    assert (tests_dir / "run.py").is_file()
    assert (tests_dir / "conftest.py").is_file()
    assert (tests_dir / "README.md").is_file()

    # 运行器可列出特性
    result = subprocess.run(
        [sys.executable, str(tests_dir / "run.py"), "--list"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    for feature in ("backend", "frontend", "deploy"):
        assert feature in result.stdout


def test_oss_metadata_files_exist(repo_root: Path) -> None:
    for name in (
        "README.md",
        "README.zh-CN.md",
        "LICENSE",
        "CONTRIBUTING.md",
        "SECURITY.md",
        "CLAUDE.md",
        "AGENTS.md",
        ".gitignore",
    ):
        assert (repo_root / name).is_file(), f"missing {name}"
    assert (repo_root / "LICENSE").read_text(encoding="utf-8").startswith("MIT License")


def test_bilingual_readmes_and_relative_links(repo_root: Path) -> None:
    """双语 README 互链；根级 Markdown 的相对链接全部可解析。"""
    en = (repo_root / "README.md").read_text(encoding="utf-8")
    zh = (repo_root / "README.zh-CN.md").read_text(encoding="utf-8")
    assert "README.zh-CN.md" in en
    assert "README.md" in zh

    link_pattern = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
    for name in ("README.md", "README.zh-CN.md", "CLAUDE.md", "AGENTS.md", "CONTRIBUTING.md", "SECURITY.md"):
        text = (repo_root / name).read_text(encoding="utf-8")
        for target in link_pattern.findall(text):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            relative = target.split("#", 1)[0]
            if not relative:
                continue
            assert (repo_root / relative).exists(), f"{name}: broken link -> {target}"


def test_frontend_e2e_reads_backend_env(frontend_dir: Path) -> None:
    config = (frontend_dir / "tests" / "config.ts").read_text(encoding="utf-8")
    assert "backend/.env" in config
