import json
import os
from pathlib import Path
from typing import Any


DEFAULT_INDEX_DIR = Path.home() / ".disktool"
DEFAULT_INDEX_FILE = "index.json"


def ensure_index_dir(index_dir: Path | None = None) -> Path:
    idx_dir = Path(index_dir) if index_dir else DEFAULT_INDEX_DIR
    idx_dir.mkdir(parents=True, exist_ok=True)
    return idx_dir


def get_index_path(name: str = "default", index_dir: Path | None = None) -> Path:
    idx_dir = ensure_index_dir(index_dir)
    safe_name = name.replace(os.sep, "_").replace(":", "_")
    return idx_dir / f"{safe_name}.json"


def load_index(index_path: Path) -> dict[str, Any]:
    if not index_path.exists():
        return {
            "version": 1,
            "created_at": None,
            "updated_at": None,
            "source": None,
            "files": {},
        }
    with open(index_path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_index(index_path: Path, data: dict[str, Any]) -> None:
    index_path.parent.mkdir(parents=True, exist_ok=True)
    with open(index_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_manifest(manifest_path: Path) -> dict[str, Any]:
    with open(manifest_path, "r", encoding="utf-8") as f:
        return json.load(f)
