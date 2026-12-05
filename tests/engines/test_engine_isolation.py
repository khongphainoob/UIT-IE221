"""Unit test chứng minh toàn bộ tầng `apps/finance/engines/` độc lập hoàn toàn với Django/DRF."""
from __future__ import annotations

import ast
from pathlib import Path

import joblib
import pytest

from apps.finance.engines.contracts import ModelProvider
from apps.finance.engines.model_registry import MLModelRegistry, ModelRegistry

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


def test_model_registry_loads_from_custom_artifact_dir_without_django(tmp_path: Path) -> None:
    """ModelRegistry nhận `artifact_dir` thuần Path, cache RAM và thỏa ModelProvider Protocol."""
    dummy_payload = {"threshold": 3.5, "weights": [0.5, 0.5]}
    joblib.dump(dummy_payload, tmp_path / "dummy_model.joblib")

    registry = ModelRegistry(artifact_dir=tmp_path)
    assert isinstance(registry, ModelProvider)
    assert registry.artifact_dir == tmp_path

    loaded_first = registry.get_model("dummy_model")
    loaded_second = registry.get_model("dummy_model")
    assert loaded_first == dummy_payload
    assert loaded_first is loaded_second

    with pytest.raises(FileNotFoundError):
        registry.get_model("missing_model")

    # Kiểm tra MLModelRegistry Singleton có thể reset và khởi tạo bằng artifact_dir tùy chọn.
    MLModelRegistry.reset_instance()
    try:
        singleton = MLModelRegistry.get_instance(artifact_dir=tmp_path)
        assert singleton.get_model("dummy_model") == dummy_payload
    finally:
        MLModelRegistry.reset_instance()
