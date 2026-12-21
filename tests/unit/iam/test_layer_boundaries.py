from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Final

REPOSITORY_ROOT: Final[Path] = Path(__file__).resolve().parents[3]
SOURCE_DIRECTORY: Final[Path] = REPOSITORY_ROOT / "src"
SUBPROCESS_SUCCESS_EXIT_CODE: Final[int] = 0
IAM_PURE_MODULES: Final[tuple[str, ...]] = (
    "nexoflow.iam.domain.models",
    "nexoflow.iam.domain.exceptions",
    "nexoflow.iam.domain.security",
    "nexoflow.iam.application.ports",
    "nexoflow.iam.application.services",
)
FORBIDDEN_FRAMEWORK_MODULES: Final[tuple[str, ...]] = (
    "fastapi",
    "sqlalchemy",
)


def _build_purity_probe() -> str:
    return (
        "import importlib\n"
        "import sys\n"
        f"for module_name in {IAM_PURE_MODULES!r}:\n"
        "    importlib.import_module(module_name)\n"
        f"forbidden_modules = {FORBIDDEN_FRAMEWORK_MODULES!r}\n"
        "leaked_modules = [\n"
        "    module_name for module_name in sys.modules\n"
        "    if module_name.split('.')[0] in forbidden_modules\n"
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


def test_iam_domain_and_application_layers_exclude_framework_imports() -> None:
    completed_process = subprocess.run(
        [sys.executable, "-c", _build_purity_probe()],
        env=_build_probe_environment(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed_process.returncode == SUBPROCESS_SUCCESS_EXIT_CODE, (
        completed_process.stderr
    )
