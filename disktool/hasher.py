import hashlib
import os
from pathlib import Path
from typing import Optional, Callable


CHUNK_SIZE = 8 * 1024 * 1024  # 8MB


def compute_file_hash(
    file_path: str | Path,
    algorithm: str = "md5",
    progress_callback: Optional[Callable[[int, int], None]] = None,
) -> str:
    file_path = Path(file_path)
    file_size = file_path.stat().st_size
    hasher = hashlib.new(algorithm)
    bytes_read = 0

    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            hasher.update(chunk)
            bytes_read += len(chunk)
            if progress_callback:
                progress_callback(bytes_read, file_size)

    return hasher.hexdigest()


def compute_partial_hash(
    file_path: str | Path,
    algorithm: str = "md5",
    max_bytes: int = 4 * 1024 * 1024,
) -> str:
    file_path = Path(file_path)
    hasher = hashlib.new(algorithm)
    total_read = 0

    with open(file_path, "rb") as f:
        while total_read < max_bytes:
            chunk = f.read(min(CHUNK_SIZE, max_bytes - total_read))
            if not chunk:
                break
            hasher.update(chunk)
            total_read += len(chunk)

    return hasher.hexdigest()


def quick_fingerprint(
    file_path: str | Path,
    algorithm: str = "md5",
) -> dict:
    file_path = Path(file_path)
    stat = file_path.stat()
    partial = compute_partial_hash(file_path, algorithm)
    return {
        "size": stat.st_size,
        "partial_hash": partial,
        "mtime": int(stat.st_mtime),
    }
