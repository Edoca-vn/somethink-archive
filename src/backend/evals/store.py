"""Đường dẫn + đọc/ghi file của làn eval. Tách riêng để `embed.py` và `run.py` không lệch nhau.

Từ 14/08/2026 module này giữ luôn `DatasetError` + hai hàm đọc manifest. Lý do là một vòng import:
`generation.py` cần chỉ số của `citations.py`, mà `citations.py` cần đúng ba thứ đó của
`generation.py`. Chúng thuần I/O và không biết gì về golden case, nên chỗ đúng của chúng vốn là đây;
`generation.py` re-export lại nên mọi `from .generation import DatasetError` cũ vẫn chạy.
"""

import json
from pathlib import Path
from typing import Any, Mapping

EVAL_DIR = Path(__file__).parent
VECTORS_PATH = EVAL_DIR / "vectors.json"      # commit: xem docstring evals/embed.py
BASELINE_PATH = EVAL_DIR / "baseline.json"    # commit: mốc để so lần chạy sau
RESULTS_DIR = EVAL_DIR / "results"            # gitignore: nhật ký từng lần chạy
GENERATION_CASES_DIR = EVAL_DIR / "generation_cases"
GENERATION_CALIBRATION_DIR = EVAL_DIR / "generation_calibration"
GENERATION_BASELINE_PATH = EVAL_DIR / "generation_baseline.json"
GENERATION_RESULTS_DIR = RESULTS_DIR / "generation"
# Làn `IsSup` (run_citations). Cố ý KHÔNG có baseline: đây là điểm số trên dữ liệu người dùng thật,
# đổi mỗi ngày — xem docstring `evals/citations.py` và bảng làn trong README.
CITATION_FIXTURES_DIR = EVAL_DIR / "citation_fixtures"
CITATION_RESULTS_DIR = RESULTS_DIR / "citations"


# Phiên bản schema của DỮ LIỆU eval (golden case, calibration, citation fixture) — khác hẳn
# `judge.SCHEMA_VERSION` vốn là phiên bản schema JSON mà judge trả về.
SCHEMA_VERSION = 1


class DatasetError(ValueError):
    """Golden/calibration/fixture data sai shape hoặc không nhất quán."""


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise DatasetError(f"Thiếu file {path}") from exc
    except json.JSONDecodeError as exc:
        raise DatasetError(f"JSON hỏng ở {path}:{exc.lineno}:{exc.colno}: {exc.msg}") from exc
    if not isinstance(value, dict):
        raise DatasetError(f"{path} phải chứa một JSON object")
    return value


def _manifest_files(directory: Path, manifest: Mapping[str, Any]) -> list[Path]:
    entries = manifest.get("cases") or manifest.get("fixtures")
    if not isinstance(entries, list) or not entries:
        raise DatasetError(f"{directory / 'manifest.json'}: danh sách cases/fixtures phải không rỗng")
    paths: list[Path] = []
    for raw in entries:
        if not isinstance(raw, str) or not raw.strip():
            raise DatasetError("Tên file trong manifest phải là chuỗi không rỗng")
        name = raw if raw.endswith(".json") else f"{raw}.json"
        path = directory / name
        if path.name == "manifest.json" or path.parent != directory:
            raise DatasetError(f"Tên file không hợp lệ trong manifest: {raw!r}")
        paths.append(path)
    if len(paths) != len(set(paths)):
        raise DatasetError("Manifest có tên file lặp")
    listed_names = {path.name for path in paths}
    unlisted_names = sorted(
        path.name
        for path in directory.glob("*.json")
        if path.name != "manifest.json" and path.name not in listed_names
    )
    if unlisted_names:
        raise DatasetError(f"Có JSON chưa được khai báo trong manifest: {unlisted_names}")
    return paths


def _doc(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def doc_vectors() -> dict[str, Any]:
    return _doc(VECTORS_PATH)


def doc_baseline() -> dict[str, Any]:
    return _doc(BASELINE_PATH)


def doc_generation_baseline() -> dict[str, Any]:
    return _doc(GENERATION_BASELINE_PATH)


def ghi(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
