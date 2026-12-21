from __future__ import annotations

import importlib
import os
import subprocess
import sys
from pathlib import Path
from typing import Final

import pytest
from fastapi import FastAPI

from nexoflow.main import app

REPOSITORY_ROOT: Final[Path] = Path(__file__).resolve().parents[2]
SOURCE_DIRECTORY: Final[Path] = REPOSITORY_ROOT / "src"
SUBPROCESS_SUCCESS_EXIT_CODE: Final[int] = 0
EXPECTED_MODULE_NAMES: Final[tuple[str, ...]] = (
    "nexoflow",
    "nexoflow.main",
    "nexoflow.config",
    "nexoflow.domain",
    "nexoflow.engine",
    "nexoflow.mcp",
    "nexoflow.agents",
)
FORBIDDEN_DOMAIN_MODULES: Final[tuple[str, ...]] = (
    "fastapi",
    "sqlalchemy",
    "httpx",
    "requests",
    "aiohttp",
    "urllib3",
)


def _build_domain_purity_probe() -> str:
    return (
        "import importlib\n"
        "import sys\n"
        "importlib.import_module('nexoflow.domain')\n"
        f"forbidden_modules = {FORBIDDEN_DOMAIN_MODULES!r}\n"
        "leaked_modules = [\n"
        "    name for name in sys.modules\n"
        "    if name.split('.')[0] in forbidden_modules\n"
        "]\n"
        "if leaked_modules:\n"
        "    raise SystemExit('leaked: ' + ', '.join(leaked_modules))\n"
    )


def _build_probe_environment() -> dict[str, str]:
    environment = dict(os.environ)
    pythonpath_entries = [str(SOURCE_DIRECTORY)]
    existing_pythonpath = environment.get("PYTHONPATH")
    if existing_pythonpath:
        pythonpath_entries.append(existing_pythonpath)
    environment["PYTHONPATH"] = os.pathsep.join(pythonpath_entries)
    return environment


@pytest.mark.parametrize("module_name", EXPECTED_MODULE_NAMES)
def test_package_module_imports_successfully(module_name: str) -> None:
    imported_module = importlib.import_module(module_name)
    assert imported_module is not None


def test_main_exposes_fastapi_app() -> None:
    assert isinstance(app, FastAPI)


def test_domain_package_excludes_infrastructure_imports() -> None:
    completed_process = subprocess.run(
        [sys.executable, "-c", _build_domain_purity_probe()],
        env=_build_probe_environment(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed_process.returncode == SUBPROCESS_SUCCESS_EXIT_CODE, (
        completed_process.stderr
    )
