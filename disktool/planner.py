import json
import os
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from .scanner import analyze_duplicates
from .storage import load_index, get_index_path
from .table import print_table, print_section, format_size


VERSION_PATTERNS = [
    re.compile(r'(?:v|ver|版本)\s*(\d+(?:\.\d+)*)', re.IGNORECASE),
    re.compile(r'(\d{4}[-_.]?\d{2}[-_.]?\d{2})'),
    re.compile(r'(?:\(|\[)\s*(\d{4}[-_.]?\d{2}[-_.]?\d{2})\s*(?:\)|\])'),
    re.compile(r'(?:final|最终版|完整版|精简版|压缩版|高清版|标清版|4k|1080p|720p)', re.IGNORECASE),
    re.compile(r'(?:-|_)\s*(?:copy|副本|复件)\s*(\d*)', re.IGNORECASE),
]


def _extract_version(name: str) -> tuple[str, str | None]:
    base = name
    version = None
    for pat in VERSION_PATTERNS:
        m = pat.search(name)
        if m:
            version = m.group(0)
            base = name[:m.start()] + name[m.end():]
            break
    return base.strip(" ._-"), version


def _path_priority(path: str, prefer_rules: list[str] | None = None) -> tuple[int, int, str]:
    p = Path(path)
    parts = p.parts
    depth = len(parts)
    name = p.name.lower()

    score = 0

    if prefer_rules:
        for rule in prefer_rules:
            if rule in path:
                score += 100

    flag_keywords = ["final", "最终", "完整", "高清", "4k", "1080p", "official", "正式"]
    for kw in flag_keywords:
        if kw in name:
            score += 10

    bad_keywords = ["副本", "copy", "复件", "新建文件夹", "untitled", "tmp", "temp"]
    for kw in bad_keywords:
        if kw in name:
            score -= 20

    return (-score, depth, path)


def _detect_same_name_versions(files: list[dict]) -> list[list[dict]]:
    name_groups: dict[str, list[dict]] = defaultdict(list)
    for f in files:
        name = f.get("name") or os.path.basename(f["path"])
        base, _ver = _extract_version(name)
        stem = Path(base).stem if "." in base else base
        name_groups[stem.lower()].append(f)

    version_groups = []
    for stem, group in name_groups.items():
        if len(group) >= 2:
            hashes = {f.get("hash") for f in group}
            if len(hashes) > 1:
                version_groups.append(group)
    return version_groups


def _pick_keep_file(group_files: list[dict], prefer_rules: list[str] | None = None) -> dict:
    sorted_files = sorted(
        group_files,
        key=lambda f: (
            _path_priority(f["path"], prefer_rules),
            -(f.get("mtime", 0)),
            -f["size"],
        ),
    )
    return sorted_files[0]


def build_cleanup_plan(
    index_data: dict,
    prefer_rules: list[str] | None = None,
    include_version_detect: bool = True,
) -> dict:
    all_files = list(index_data.get("files", {}).values())

    files_by_hash: dict[str, list[dict]] = defaultdict(list)
    for f in all_files:
        h = f.get("hash")
        if h:
            files_by_hash[h].append(f)

    duplicate_groups = []
    keep_paths = []
    delete_paths = []

    for h, g_files in files_by_hash.items():
        if len(g_files) > 1:
            keep = _pick_keep_file(g_files, prefer_rules)
            dups = [f for f in g_files if f["path"] != keep["path"]]
            keep_paths.append(keep)
            delete_paths.extend(dups)
            duplicate_groups.append({
                "hash": h,
                "size": keep["size"],
                "keep": keep,
                "delete": dups,
            })

    version_groups = []
    version_deletes = []
    version_keeps = []

    if include_version_detect:
        candidates = [f for f in all_files if f["path"] not in {d["path"] for d in delete_paths}]
        detected = _detect_same_name_versions(candidates)
        for group in detected:
            keep = _pick_keep_file(group, prefer_rules)
            dels = [f for f in group if f["path"] != keep["path"]]
            version_groups.append({
                "base_name": _extract_version(keep.get("name") or os.path.basename(keep["path"]))[0],
                "keep": keep,
                "delete": dels,
                "files": group,
            })
            version_keeps.append(keep)
            version_deletes.extend(dels)

    all_delete_paths = delete_paths + version_deletes

    total_reclaim = sum(f["size"] for f in all_delete_paths)
    duplicate_reclaim = sum(f["size"] for f in delete_paths)
    version_reclaim = sum(f["size"] for f in version_deletes)

    return {
        "generated_at": datetime.now().isoformat(),
        "source": index_data.get("source"),
        "stats": {
            "total_files": len(all_files),
            "duplicate_groups": len(duplicate_groups),
            "duplicate_files": len(delete_paths),
            "duplicate_reclaim_size": duplicate_reclaim,
            "version_groups": len(version_groups),
            "version_files": len(version_deletes),
            "version_reclaim_size": version_reclaim,
            "total_delete_files": len(all_delete_paths),
            "total_reclaim_size": total_reclaim,
        },
        "keep_paths": keep_paths,
        "delete_paths": delete_paths,
        "version_keep_paths": version_keeps,
        "version_delete_paths": version_deletes,
        "duplicate_groups": duplicate_groups,
        "version_groups": version_groups,
    }


def print_plan_summary(plan: dict) -> None:
    stats = plan["stats"]
    print_section("清理计划概览")

    headers = ["指标", "数量", "可回收空间"]
    rows = [
        ["重复内容组", stats["duplicate_groups"], "-"],
        ["  → 建议删除文件", stats["duplicate_files"], format_size(stats["duplicate_reclaim_size"])],
        ["疑似版本组", stats["version_groups"], "-"],
        ["  → 建议删除旧版", stats["version_files"], format_size(stats["version_reclaim_size"])],
        ["合计删除", stats["total_delete_files"], format_size(stats["total_reclaim_size"])],
    ]
    print_table(headers, rows)


def print_plan_detail(plan: dict, max_items: int = 100) -> None:
    if plan["duplicate_groups"]:
        print_section("一、保留路径 (重复组内优先级最高)")
        headers = ["序号", "路径", "大小", "重复次数"]
        rows = []
        for i, g in enumerate(plan["duplicate_groups"][:max_items], 1):
            rows.append([
                i,
                g["keep"]["path"][-80:],
                format_size(g["size"]),
                len(g["delete"]) + 1,
            ])
        if len(plan["duplicate_groups"]) > max_items:
            rows.append(["...", f"(另有 {len(plan['duplicate_groups']) - max_items} 组)", "", ""])
        print_table(headers, rows)

        print_section("二、建议删除路径 (重复副本)")
        headers = ["序号", "所属组", "删除路径", "大小"]
        rows = []
        idx = 1
        truncated = False
        for gi, g in enumerate(plan["duplicate_groups"]):
            if idx > max_items:
                truncated = True
                break
            for d in g["delete"]:
                if idx > max_items:
                    truncated = True
                    break
                rows.append([
                    idx,
                    f"#{gi + 1}",
                    d["path"][-80:],
                    format_size(d["size"]),
                ])
                idx += 1
        if truncated:
            remaining = sum(len(g["delete"]) for g in plan["duplicate_groups"]) - (idx - 1)
            if remaining > 0:
                rows.append(["...", "", f"(另有 {remaining} 项)", ""])
        print_table(headers, rows)

    if plan["version_groups"]:
        print_section("三、疑似不同版本 (人工确认)")
        headers = ["序号", "组名", "保留版本", "删除版本数"]
        rows = []
        for i, g in enumerate(plan["version_groups"][:max_items], 1):
            keep_name = g["keep"].get("name") or os.path.basename(g["keep"]["path"])
            rows.append([
                i,
                g["base_name"][:50],
                keep_name,
                len(g["delete"]),
            ])
        if len(plan["version_groups"]) > max_items:
            rows.append(["...", "", f"(另有 {len(plan['version_groups']) - max_items} 组)", ""])
        print_table(headers, rows)

        print()
        print("版本组明细:")
        for i, g in enumerate(plan["version_groups"][:20], 1):
            print(f"  组 #{i} - {g['base_name']}")
            keep_name = g["keep"].get("name") or os.path.basename(g["keep"]["path"])
            print(f"    [保留] {keep_name}  ({format_size(g['keep']['size'])})")
            for d in g["delete"]:
                d_name = d.get("name") or os.path.basename(d["path"])
                print(f"    [删除] {d_name}  ({format_size(d['size'])})")
            print()


def export_plan_to_json(plan: dict, output_path: str | Path) -> None:
    output_path = Path(output_path)
    serializable = {
        "generated_at": plan["generated_at"],
        "source": plan["source"],
        "stats": plan["stats"],
        "keep_paths": [f["path"] for f in plan["keep_paths"]],
        "delete_paths": [f["path"] for f in plan["delete_paths"]],
        "version_keep_paths": [f["path"] for f in plan["version_keep_paths"]],
        "version_delete_paths": [f["path"] for f in plan["version_delete_paths"]],
        "duplicate_groups": [
            {
                "hash": g["hash"],
                "size": g["size"],
                "keep": g["keep"]["path"],
                "delete": [f["path"] for f in g["delete"]],
            }
            for g in plan["duplicate_groups"]
        ],
        "version_groups": [
            {
                "base_name": g["base_name"],
                "keep": g["keep"]["path"],
                "delete": [f["path"] for f in g["delete"]],
            }
            for g in plan["version_groups"]
        ],
    }
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(serializable, f, ensure_ascii=False, indent=2)


def export_delete_commands(plan: dict, output_path: str | Path) -> None:
    output_path = Path(output_path)
    all_deletes = plan["delete_paths"] + plan["version_delete_paths"]
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(f"# 清理计划 - 生成于 {plan['generated_at']}\n")
        f.write(f"# 预计释放空间: {format_size(plan['stats']['total_reclaim_size'])}\n")
        f.write(f"# 共 {len(all_deletes)} 个待删除文件\n\n")
        f.write("# ===== 重复文件删除 =====\n")
        for d in plan["delete_paths"]:
            p = d["path"].replace("'", "'\"'\"'")
            f.write(f"rm -f '{p}'  # {format_size(d['size'])}\n")
        f.write("\n# ===== 疑似旧版本删除 (需人工确认后取消注释) =====\n")
        for d in plan["version_delete_paths"]:
            p = d["path"].replace("'", "'\"'\"'")
            f.write(f"# rm -f '{p}'  # {format_size(d['size'])}\n")


def cmd_plan(args) -> int:
    index_name = args.index or "default"
    output = args.output
    prefer = args.prefer or []

    print("清理计划生成器")
    print(f"使用索引: {index_name}")
    if prefer:
        print(f"优先保留路径包含: {', '.join(prefer)}")
    print()

    index_path = get_index_path(index_name)
    if not index_path.exists():
        print(f"错误: 索引 '{index_name}' 不存在, 请先执行 scan 命令创建索引。")
        return 1

    index_data = load_index(index_path)
    if not index_data.get("files"):
        print("索引中没有文件数据。")
        return 1

    plan = build_cleanup_plan(
        index_data,
        prefer_rules=prefer,
        include_version_detect=not args.no_version_detect,
    )

    print_plan_summary(plan)

    if not args.quiet:
        print_plan_detail(plan)

    print_section("使用提示")
    print("1. 请先人工核对 [三、疑似不同版本] 部分，确认无误后再操作。")
    print("2. 建议先执行网盘的 '去重' 或使用秒传功能上传后，再删除本地副本。")
    print("3. 删除前请务必确认回收站/历史版本功能可用，防止误删。")
    print()

    if output:
        out_path = Path(output)
        if out_path.suffix.lower() == ".json":
            export_plan_to_json(plan, out_path)
        else:
            export_delete_commands(plan, out_path)
        print(f"计划已导出: {out_path.resolve()}")

    if args.dry_run and plan["stats"]["total_delete_files"] > 0:
        print()
        print(f"[DRY RUN] 以上操作不会实际删除任何文件。")
        print(f"确认无误后可去掉 --dry-run 参数，或使用导出的命令脚本。")

    return 0
