"""Unit test chứng minh toàn bộ tầng `apps/finance/engines/` độc lập hoàn toàn với Django/DRF."""
from __future__ import annotations

import ast
from pathlib import Path

ENGINES_DIR = Path(__file__).resolve().parents[2] / "apps" / "finance" / "engines"
FORBIDDEN_ROOT_MODULES = ("django", "rest_framework")


def test_engines_do_not_import_django() -> None:
    """Duyệt AST mọi file `.py` trong `apps/finance/engines/` — không được có import django/DRF."""
    engine_files = sorted(ENGINES_DIR.rglob("*.py"))
    assert engine_files, f"Không tìm thấy file Python nào trong {ENGINES_DIR}"

    violations: list[str] = []
    for file_path in engine_files:
        tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".", 1)[0]
                    if root in FORBIDDEN_ROOT_MODULES:
                        violations.append(
                            f"{file_path.name}:{node.lineno} import {alias.name}"
                        )
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".", 1)[0]
                if root in FORBIDDEN_ROOT_MODULES:
                    violations.append(
                        f"{file_path.name}:{node.lineno} from {node.module} import ..."
                    )

    assert not violations, f"Phát hiện import bị cấm trong tầng Engine: {violations}"
