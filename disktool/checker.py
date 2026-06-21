import os
from collections import defaultdict
from pathlib import Path

from .scanner import scan_directory, load_manifest_files
from .storage import load_index, get_index_path
from .table import print_table, print_section, format_size


def _build_hash_map(index_data: dict) -> dict[str, list[dict]]:
    hash_map: dict[str, list[dict]] = defaultdict(list)
    for path, info in index_data.get("files", {}).items():
        h = info.get("hash")
        if h:
            hash_map[h].append(info)
    return dict(hash_map)


def _build_name_map(index_data: dict) -> dict[str, list[dict]]:
    name_map: dict[str, list[dict]] = defaultdict(list)
    for path, info in index_data.get("files", {}).items():
        name = info.get("name") or os.path.basename(path)
        name_map[name].append(info)
    return dict(name_map)


def check_against_index(
    new_files_by_hash: dict[str, list[dict]],
    index_data: dict,
) -> dict:
    old_hash_map = _build_hash_map(index_data)
    old_name_map = _build_name_map(index_data)
    new_name_map: dict[str, list[dict]] = defaultdict(list)

    for h, file_list in new_files_by_hash.items():
        for f in file_list:
            name = f.get("name") or os.path.basename(f["path"])
            new_name_map[name].append(f)

    exact_matches = []
    renamed_files = []
    new_files = []
    same_name_diff_content = []

    matched_hashes = set()
    matched_new_paths = set()

    for h, new_file_list in new_files_by_hash.items():
        if h in old_hash_map:
            old_files = old_hash_map[h]
            for new_f in new_file_list:
                new_name = new_f.get("name") or os.path.basename(new_f["path"])
                old_names = [
                    o.get("name") or os.path.basename(o["path"])
                    for o in old_files
                ]
                if new_name in old_names:
                    match_type = "exact"
                    old_match = next(
                        (o for o in old_files
                         if (o.get("name") or os.path.basename(o["path"])) == new_name),
                        old_files[0],
                    )
                else:
                    match_type = "renamed"
                    old_match = old_files[0]

                entry = {
                    "new_file": new_f,
                    "old_file": old_match,
                    "hash": h,
                    "size": new_f["size"],
                }

                if match_type == "exact":
                    exact_matches.append(entry)
                else:
                    renamed_files.append(entry)

                matched_hashes.add(h)
                matched_new_paths.add(new_f["path"])

    for name, new_file_list in new_name_map.items():
        if name in old_name_map:
            old_files = old_name_map[name]
            for new_f in new_file_list:
                if new_f["path"] in matched_new_paths:
                    continue
                h = new_f.get("hash")
                old_hashes = {o.get("hash") for o in old_files}
                if h and h not in old_hashes:
                    same_name_diff_content.append({
                        "new_file": new_f,
                        "old_files": old_files,
                        "name": name,
                        "new_size": new_f["size"],
                        "old_sizes": [o["size"] for o in old_files],
                    })
                    matched_new_paths.add(new_f["path"])

    for h, new_file_list in new_files_by_hash.items():
        for new_f in new_file_list:
            if new_f["path"] not in matched_new_paths:
                new_files.append({
                    "file": new_f,
                    "hash": h,
                })

    total_new_size = sum(f["file"]["size"] for f in new_files)
    instant_size = sum(e["size"] for e in exact_matches) + sum(r["size"] for r in renamed_files)
    total_check_size = total_new_size + instant_size

    return {
        "exact_matches": exact_matches,
        "renamed_files": renamed_files,
        "new_files": new_files,
        "same_name_diff_content": same_name_diff_content,
        "stats": {
            "new_total": len(new_files),
            "new_size": total_new_size,
            "exact_total": len(exact_matches),
            "exact_size": instant_size - sum(r["size"] for r in renamed_files),
            "renamed_total": len(renamed_files),
            "renamed_size": sum(r["size"] for r in renamed_files),
            "same_name_diff_total": len(same_name_diff_content),
            "checked_total": sum(len(v) for v in new_files_by_hash.values()),
            "instant_upload_size": instant_size,
            "need_upload_size": total_new_size,
            "total_size": total_check_size,
        },
    }


def print_check_result(result: dict, max_items: int = 50) -> None:
    stats = result["stats"]

    print_section("检查结果概览")
    headers = ["类别", "文件数", "大小"]
    rows = [
        ["待检查文件总数", stats["checked_total"], format_size(stats["total_size"])],
        ["可秒传(精确匹配)", stats["exact_total"], format_size(stats["exact_size"])],
        ["疑似改名(内容相同)", stats["renamed_total"], format_size(stats["renamed_size"])],
        ["同名不同内容", stats["same_name_diff_total"], "-"],
        ["全新内容(需上传)", stats["new_total"], format_size(stats["need_upload_size"])],
    ]
    print_table(headers, rows)

    if stats["total_size"] > 0:
        save_pct = (stats["instant_upload_size"] / stats["total_size"]) * 100
        print()
        print(f"可秒传比例: {save_pct:.1f}%  (节省 {format_size(stats['instant_upload_size'])})")

    if result["exact_matches"]:
        print_section("可秒传文件 (精确匹配)")
        headers = ["新路径", "历史路径", "大小"]
        rows = []
        for m in result["exact_matches"][:max_items]:
            new_p = m["new_file"]["path"][-60:]
            old_p = m["old_file"]["path"][-60:]
            rows.append([new_p, old_p, format_size(m["size"])])
        if len(result["exact_matches"]) > max_items:
            rows.append(["...", f"(另有 {len(result['exact_matches']) - max_items} 项)", ""])
        print_table(headers, rows)

    if result["renamed_files"]:
        print_section("疑似改名文件 (内容相同, 文件名不同)")
        headers = ["新文件名", "旧文件名", "大小", "匹配哈希"]
        rows = []
        for r in result["renamed_files"][:max_items]:
            new_name = r["new_file"].get("name") or os.path.basename(r["new_file"]["path"])
            old_name = r["old_file"].get("name") or os.path.basename(r["old_file"]["path"])
            rows.append([
                new_name,
                old_name,
                format_size(r["size"]),
                r["hash"][:12] + "...",
            ])
        if len(result["renamed_files"]) > max_items:
            rows.append(["...", f"(另有 {len(result['renamed_files']) - max_items} 项)", "", ""])
        print_table(headers, rows)

    if result["same_name_diff_content"]:
        print_section("同名但内容不同 (可能是新版本)")
        headers = ["文件名", "新文件大小", "旧文件大小", "备注"]
        rows = []
        for s in result["same_name_diff_content"][:max_items]:
            old_size_str = ", ".join(format_size(sz) for sz in s["old_sizes"])
            rows.append([
                s["name"],
                format_size(s["new_size"]),
                old_size_str,
                "需对比确认",
            ])
        if len(result["same_name_diff_content"]) > max_items:
            rows.append(["...", "", "", f"(另有 {len(result['same_name_diff_content']) - max_items} 项)"])
        print_table(headers, rows)

    if result["new_files"]:
        print_section("全新内容 (需上传)")
        headers = ["路径", "大小", "哈希"]
        rows = []
        for n in result["new_files"][:max_items]:
            f = n["file"]
            rows.append([
                f["path"][-70:],
                format_size(f["size"]),
                n["hash"][:12] + "...",
            ])
        if len(result["new_files"]) > max_items:
            rows.append(["...", "", f"(另有 {len(result['new_files']) - max_items} 项)"])
        print_table(headers, rows)


def cmd_check(args) -> int:
    source = args.source
    is_manifest = args.manifest
    index_name = args.index or "default"

    print("资源包一致性检查")
    print(f"资源包: {source}")
    print(f"历史索引: {index_name}")
    print()

    index_path = get_index_path(index_name)
    if not index_path.exists():
        print(f"错误: 索引 '{index_name}' 不存在, 请先执行 scan 命令创建索引。")
        return 1

    index_data = load_index(index_path)

    if is_manifest:
        new_files = load_manifest_files(source)
    else:
        algorithm = args.algorithm or "md5"
        new_files = scan_directory(
            source,
            recursive=not args.no_recursive,
            show_progress=not args.quiet,
            algorithm=algorithm,
        )

    if not new_files:
        print("资源包中未找到任何文件。")
        return 1

    result = check_against_index(new_files, index_data)
    print_check_result(result)

    return 0
