"""Deploy feature tests: Docker Compose stack contract (backend/deploy)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from tests.conftest import DEPLOY_DIR, REPO_ROOT


def _load(deploy_dir: Path, name: str) -> dict[str, Any]:
    data = yaml.safe_load((deploy_dir / name).read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_compose_files_live_under_backend_deploy(
    repo_root: Path, deploy_dir: Path
) -> None:
    """部署文件位于 backend/deploy/，仓库根不再散落 compose 文件。"""
    for name in ("compose.yml", "compose.override.yml", "compose.deploy.yml"):
        assert (deploy_dir / name).is_file(), f"missing backend/deploy/{name}"
        assert not (repo_root / name).exists(), f"root {name} should be moved"


def test_base_compose_services_profiles_and_sqlite_path(deploy_dir: Path) -> None:
    data = _load(deploy_dir, "compose.yml")
    services = data["services"]

    assert {"proxy", "db", "adminer", "mailpit", "redis", "backend"} <= set(services)
    assert "postgres" in services["db"]["profiles"]
    assert "postgres" in services["adminer"]["profiles"]
    assert "redis" in services["redis"]["profiles"]
    assert "mailpit" in services["mailpit"]["profiles"]

    backend = services["backend"]
    assert "/app/backend/database/app.db" in backend["environment"]["DATABASE_URL"]
    assert "app-data:/app/backend/database" in backend["volumes"]
    assert "app-data" in data["volumes"]


def test_override_build_contexts_resolve_to_repo_root(deploy_dir: Path) -> None:
    data = _load(deploy_dir, "compose.override.yml")
    services = data["services"]

    for name in ("backend", "playwright"):
        build = services[name]["build"]
        context = (DEPLOY_DIR / build["context"]).resolve()
        assert context == REPO_ROOT.resolve(), f"{name} build context -> {context}"
        assert (context / build["dockerfile"]).is_file(), (
            f"{name} dockerfile missing: {build['dockerfile']}"
        )


def test_override_watch_and_volume_paths_stay_inside_repo(deploy_dir: Path) -> None:
    data = _load(deploy_dir, "compose.override.yml")
    backend = data["services"]["backend"]

    for volume in backend["volumes"]:
        host_path = volume.split(":", 1)[0]
        if host_path.startswith(".."):
            resolved = (DEPLOY_DIR / host_path).resolve()
            assert resolved == REPO_ROOT or REPO_ROOT.resolve() in resolved.parents

    for entry in backend.get("develop", {}).get("watch", []):
        assert (DEPLOY_DIR / entry["path"]).resolve().exists(), entry["path"]


def test_deploy_override_is_production_shape(deploy_dir: Path) -> None:
    data = _load(deploy_dir, "compose.deploy.yml")
    services = data["services"]

    assert services["backend"]["restart"] == "always"
    ports = services["proxy"]["ports"]
    assert "443:443" in ports
    assert "80:80" in ports


def test_docker_e2e_script_uses_backend_env_file(deploy_dir: Path) -> None:
    script = (deploy_dir / "scripts" / "docker-e2e.sh").read_text(encoding="utf-8")
    assert "--env-file" in script
    assert "prestart.sh" in script
    assert "tests-start.sh" in script
