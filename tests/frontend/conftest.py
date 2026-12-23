"""Frontend feature-test fixtures."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Generator
from pathlib import Path

import pytest

from tests.conftest import FRONTEND_DIR


@pytest.fixture(scope="session")
def frontend_build() -> Generator[None]:
    """Build the SPA once per session (`bun run build` → backend/app/frontend).

    Skips cleanly when Bun is not installed in the environment.
    """
    bun = shutil.which("bun")
    if bun is None:
        pytest.skip("bun is not installed: frontend build tests skipped")

    result = subprocess.run(
        [bun, "run", "build"],
        cwd=str(FRONTEND_DIR),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=600,
    )
    assert result.returncode == 0, (
        f"`bun run build` failed:\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    yield
