import os
import time
from collections import defaultdict
from pathlib import Path

from .hasher import compute_file_hash, quick_fingerprint
from .storage import load_index, save_index, get_index_path
from .table import print_table, print_section, format_size


def scan_directory(
    directory: str | Path,
    recursive: bool = True,
    show_progress: bool = True,
    algorithm: str = "md5",
) -> dict[str, list[dict]]:
    directory = Path(directory)
    if not directory.exists():
        raise FileNotFoundError(f"目录不存在: {directory}")

    files_by_fingerprint: dict[str, list[dict]] = defaultdict(list)
    all_files: list[Path] = []

    if show_progress:
        print(f"[1/2] 扫描文件列表: {directory}")

    if recursive:
        for root, _dirs, files in os.walk(directory):
            for fname in files:
                all_files.append(Path(root) / fname)
    else:
        for item in directory.iterdir():
            if item.is_file():
                all_files.append(item)

    if show_progress:
        print(f"    发现 {len(all_files)} 个文件")
        print(f"[2/2] 计算文件哈希 (算法: {algorithm.upper()})")

    for idx, file_path in enumerate(all_files, 1):
        try:
            stat = file_path.stat()
            rel_path = str(file_path.relative_to(directory))
            abs_path = str(file_path.resolve())

            if show_progress:
                progress = f"[{idx}/{len(all_files)}]"
                print(f"    {progress} {rel_path[:70]}...", end="\r")

            fp = quick_fingerprint(file_path, algorithm)
            full_hash = compute_file_hash(file_path, algorithm)

            file_info = {
                "path": abs_path,
                "rel_path": rel_path,
                "name": file_path.name,
                "size": stat.st_size,
                "mtime": int(stat.st_mtime),
                "hash": full_hash,
                "partial_hash": fp["partial_hash"],
                "scanned_at": int(time.time()),
            }
            files_by_fingerprint[full_hash].append(file_info)
        except (PermissionError, OSError) as e:
            if show_progress:
                print(f"    跳过 {file_path}: {e}")

    if show_progress:
        print()
        print("    扫描完成")

    return dict(files_by_fingerprint)


def load_manifest_files(manifest_path: str | Path) -> dict[str, list[dict]]:
    manifest_path = Path(manifest_path)
    if not manifest_path.exists():
        raise FileNotFoundError(f"清单文件不存在: {manifest_path}")

    from .storage import load_manifest
    data = load_manifest(manifest_path)

    files_by_hash: dict[str, list[dict]] = defaultdict(list)
    for file_info in data.get("files", []):
        h = file_info.get("hash") or file_info.get("md5")
        if not h:
            continue
        if "scanned_at" not in file_info:
            file_info["scanned_at"] = int(time.time())
        files_by_hash[h].append(file_info)

    return dict(files_by_hash)


def build_index_data(
    files_by_hash: dict[str, list[dict]],
    source: str,
) -> dict:
    all_files = {}
    for h, file_list in files_by_hash.items():
        for f in file_list:
            all_files[f["path"]] = f

    return {
        "version": 1,
        "created_at": int(time.time()),
        "updated_at": int(time.time()),
        "source": source,
        "files": all_files,
    }


def analyze_duplicates(files_by_hash: dict[str, list[dict]]) -> dict:
    duplicate_groups = []
    total_duplicate_size = 0

    for h, file_list in files_by_hash.items():
        if len(file_list) > 1:
            sizes = [f["size"] for f in file_list]
            group_size = sum(sizes[1:])
            total_duplicate_size += group_size
            duplicate_groups.append({
                "hash": h,
                "count": len(file_list),
                "size": sizes[0],
                "wasted_size": group_size,
                "files": file_list,
            })

    duplicate_groups.sort(key=lambda g: g["count"], reverse=True)

    total_files = sum(len(v) for v in files_by_hash.values())
    total_size = sum(v[0]["size"] for v in files_by_hash.values() if v)

    return {
        "total_files": total_files,
        "total_size": total_size,
        "duplicate_group_count": len(duplicate_groups),
        "total_duplicate_files": sum(g["count"] - 1 for g in duplicate_groups),
        "wasted_size": total_duplicate_size,
        "groups": duplicate_groups,
        "largest_group": duplicate_groups[0] if duplicate_groups else None,
    }


def print_scan_summary(analysis: dict) -> None:
    print_section("扫描结果概览")

    headers = ["指标", "数值"]
    rows = [
        ["总文件数", analysis["total_files"]],
        ["总大小", format_size(analysis["total_size"])],
        ["重复组数", analysis["duplicate_group_count"]],
        ["重复文件数", analysis["total_duplicate_files"]],
        ["可回收空间", format_size(analysis["wasted_size"])],
    ]
    print_table(headers, rows)

    if analysis["largest_group"]:
        g = analysis["largest_group"]
        print_section("最大重复组")
        group_headers = ["属性", "值"]
        group_rows = [
            ["哈希", g["hash"][:16] + "..."],
            ["文件数", g["count"]],
            ["单文件大小", format_size(g["size"])],
            ["冗余大小", format_size(g["wasted_size"])],
        ]
        print_table(group_headers, group_rows)

        print()
        print("包含文件:")
        file_headers = ["序号", "路径"]
        file_rows = [[i + 1, f["path"][-80:]] for i, f in enumerate(g["files"][:10])]
        if len(g["files"]) > 10:
            file_rows.append(["...", f"(另有 {len(g['files']) - 10} 个文件)"])
        print_table(file_headers, file_rows)


def cmd_scan(args) -> int:
    source = args.source
    is_manifest = args.manifest
    index_name = args.index or "default"
    algorithm = args.algorithm or "md5"

    print(f"磁盘资源扫描工具")
    print(f"源: {source}")
    print(f"模式: {'清单文件' if is_manifest else '目录扫描'}")
    print()

    if is_manifest:
        files_by_hash = load_manifest_files(source)
    else:
        files_by_hash = scan_directory(
            source,
            recursive=not args.no_recursive,
            show_progress=not args.quiet,
            algorithm=algorithm,
        )

    if not files_by_hash:
        print("未找到任何文件。")
        return 1

    index_data = build_index_data(files_by_hash, source)
    index_path = get_index_path(index_name)
    save_index(index_path, index_data)

    if not args.quiet:
        analysis = analyze_duplicates(files_by_hash)
        print_scan_summary(analysis)

    print()
    print(f"索引已保存至: {index_path}")
    return 0
