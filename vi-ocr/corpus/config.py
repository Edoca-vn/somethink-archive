"""Đường dẫn của pipeline, đọc từ vi-ocr/config.toml (gitignore; mẫu ở config.example.toml)."""
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config.toml"
REQUIRED_KEYS = ("corpus_json", "mineru_zips_tgz")


@dataclass(frozen=True)
class Config:
    corpus_json: Path
    mineru_zips_tgz: Path
    data_dir: Path


def load_config(path: Path = DEFAULT_CONFIG) -> Config:
    path = Path(path)
    if not path.exists():
        raise SystemExit(f"Không thấy {path}: chép config.example.toml thành config.toml rồi sửa đường dẫn.")
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    missing = [k for k in REQUIRED_KEYS if k not in raw]
    if missing:
        raise SystemExit(f"{path} thiếu khóa: {', '.join(missing)}")
    data_dir = Path(raw.get("data_dir", "data"))
    if not data_dir.is_absolute():
        data_dir = ROOT / data_dir
    cfg = Config(Path(raw["corpus_json"]), Path(raw["mineru_zips_tgz"]), data_dir)
    for p in (cfg.corpus_json, cfg.mineru_zips_tgz):
        if not p.exists():
            raise SystemExit(f"Không thấy {p}: kiểm lại {path}.")
    return cfg
