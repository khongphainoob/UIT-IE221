"""Bộ nạp và cache mô hình ML thuần Python (`ModelRegistry` / `MLModelRegistry`).

File này KHÔNG import Django (`from django.conf import settings` đã được gỡ bỏ)
để tầng `apps/finance/engines/` độc lập hoàn toàn khỏi web framework và test được
không cần CSDL. Thư mục artifact mặc định suy ra tương đối từ cấu trúc repo hoặc
được truyền tường minh qua constructor `artifact_dir`.
"""
from __future__ import annotations

from pathlib import Path
from threading import Lock
from typing import Any, Final

import joblib

# engines/model_registry.py -> engines [0] -> finance [1] -> apps [2] -> gốc repo [3]
DEFAULT_ARTIFACT_DIR: Final[Path] = Path(__file__).resolve().parents[3] / "artifacts"


class ModelRegistry:
    """Bộ nạp artifact `.joblib` nhận `artifact_dir` qua constructor, có cache RAM.

    Vì sao tách lớp không-Singleton này:
        - Đọc đĩa và unpickle (`joblib.load`) tốn chi phí; các model chỉ đọc nên lưu đệm RAM
          giữa các lần gọi là an toàn.
        - Nhận `artifact_dir: Path` qua constructor (và thỏa `ModelProvider` Protocol) giúp
          unit test truyền thư mục `tmp_path` độc lập, hoàn toàn không đọc `django.conf.settings`.
    """

    def __init__(self, artifact_dir: Path | str = DEFAULT_ARTIFACT_DIR) -> None:
        self._artifact_dir: Path = Path(artifact_dir)
        self._models: dict[str, Any] = {}
        self._cache_lock: Lock = Lock()

    @property
    def artifact_dir(self) -> Path:
        """Thư mục chứa các file artifact `.joblib` (read-only)."""
        return self._artifact_dir

    def get_model(self, model_name: str) -> Any:
        """Lấy mô hình từ cache RAM; nếu chưa có thì nạp 1 lần từ `<artifact_dir>/<model_name>.joblib`."""
        if model_name in self._models:
            return self._models[model_name]

        with self._cache_lock:
            if model_name in self._models:
                return self._models[model_name]

            artifact_path = self._artifact_dir / f"{model_name}.joblib"
            if not artifact_path.exists():
                raise FileNotFoundError(
                    f"Không tìm thấy artifact '{model_name}.joblib' tại '{artifact_path}'."
                )

            model = joblib.load(artifact_path)
            self._models[model_name] = model
            return model

    def clear_cache(self) -> None:
        """Xóa cache mô hình trong RAM (chủ yếu dùng khi kiểm thử)."""
        with self._cache_lock:
            self._models.clear()


class MLModelRegistry(ModelRegistry):
    """Singleton dùng chung trong process để nạp artifact `risk_rf_berka.joblib` đúng 1 lần.

    Vì sao cần Singleton (quyết định D3, Pha 6):
        Model RandomForest train offline trên dữ liệu ngân hàng thật Berka được dùng lại ở
        mọi request `GET /api/v1/analytics/ml-risk/`; nạp 1 lần lên RAM thay vì
        `joblib.load` mỗi request (đọc đĩa + unpickle vài chục mili-giây).

    Vì sao có `_singleton_lock`:
        Khi nhiều request đến đồng thời lúc mới khởi động, khóa ngăn hai luồng cùng lúc
        tạo hai thực thể riêng hoặc đọc đĩa hai lần. Singleton chỉ duy nhất trong một
        Python process (nhiều worker process sẽ có các bản riêng).
    """

    _instance: "MLModelRegistry | None" = None
    _singleton_lock: Lock = Lock()

    def __new__(cls, artifact_dir: Path | str | None = None) -> "MLModelRegistry":
        if cls._instance is None:
            with cls._singleton_lock:
                if cls._instance is None:
                    instance = super().__new__(cls)
                    instance._initialized = False
                    cls._instance = instance
        return cls._instance

    def __init__(self, artifact_dir: Path | str | None = None) -> None:
        if getattr(self, "_initialized", False):
            return
        resolved_dir = Path(artifact_dir) if artifact_dir is not None else DEFAULT_ARTIFACT_DIR
        super().__init__(artifact_dir=resolved_dir)
        self._initialized = True

    @classmethod
    def get_instance(cls, artifact_dir: Path | str | None = None) -> "MLModelRegistry":
        """Trả về thực thể Singleton trong process hiện tại."""
        return cls(artifact_dir=artifact_dir)

    @classmethod
    def reset_instance(cls) -> None:
        """Đặt lại Singleton (chỉ phục vụ unit test cô lập)."""
        with cls._singleton_lock:
            cls._instance = None
