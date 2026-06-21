#!/usr/bin/env python3
"""
测试脚本: 创建测试数据并依次验证 scan / check / plan 三个命令
运行: python test_disktool.py
"""
import os
import sys
import shutil
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def create_test_data(base_dir: Path):
    base_dir = Path(base_dir)
    base_dir.mkdir(parents=True, exist_ok=True)

    unique1 = base_dir / "原创文档.txt"
    unique1.write_text("这是一份独一无二的文档内容，没有其他副本。\n包含多段文字用于测试。", encoding="utf-8")

    shared_content = "共享内容 - 这个文件会有多个副本，用于测试重复检测。\n" * 100
    dup_a = base_dir / "归档" / "重要资料_v1.pdf.tmp"
    dup_b = base_dir / "下载" / "重要资料.pdf.tmp"
    dup_c = base_dir / "备份" / "2024" / "重要资料_副本.pdf.tmp"
    for p in [dup_a, dup_b, dup_c]:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(shared_content.encode("utf-8"))

    renamed_content = "这个文件被改名了，但内容没有变。\n用于测试改名检测。\n" * 50
    orig = base_dir / "原始名称.docx.tmp"
    renamed = base_dir / "重命名后的文件.docx.tmp"
    orig.write_bytes(renamed_content.encode("utf-8"))
    renamed.write_bytes(renamed_content.encode("utf-8"))

    ver_old = base_dir / "软件_安装包_v1.0.exe.tmp"
    ver_new = base_dir / "软件_安装包_v2.0_final.exe.tmp"
    ver_old.write_bytes(("旧版本内容 " * 1000).encode("utf-8"))
    ver_new.write_bytes(("新版本内容 包含更多功能 " * 1200).encode("utf-8"))

    print(f"测试数据已创建于: {base_dir}")
    return {
        "base": base_dir,
        "unique_files": [unique1],
        "duplicates": [dup_a, dup_b, dup_c],
        "renamed_pair": (orig, renamed),
        "versions": (ver_old, ver_new),
    }


def create_new_package(pkg_dir: Path, test_data):
    pkg_dir = Path(pkg_dir)
    if pkg_dir.exists():
        shutil.rmtree(pkg_dir)
    pkg_dir.mkdir(parents=True)

    pkg_dup = pkg_dir / "相同的资料.pdf.tmp"
    pkg_dup.write_bytes(test_data["duplicates"][0].read_bytes())

    pkg_rename = pkg_dir / "另一个名字的文件.docx.tmp"
    pkg_rename.write_bytes(test_data["renamed_pair"][0].read_bytes())

    pkg_new = pkg_dir / "全新文件_从未见过.txt"
    pkg_new.write_text("这是全新内容，不在原来的索引里。\n", encoding="utf-8")

    pkg_same_name = pkg_dir / "原创文档.txt"
    pkg_same_name.write_text("同名但不同内容 - 用于测试同名不同版本检测\n" * 20, encoding="utf-8")

    print(f"新资源包已创建于: {pkg_dir}")
    return pkg_dir


def run_test():
    tmp_root = Path(tempfile.mkdtemp(prefix="disktool_test_"))
    print("=" * 60)
    print("网盘资源维护工具 - 功能验证测试")
    print("=" * 60)

    try:
        test_data = create_test_data(tmp_root / "library")
        pkg_dir = create_new_package(tmp_root / "new_package", test_data)

        print("\n" + "=" * 60)
        print("【测试 1/3】 scan 命令 - 扫描目录并生成索引")
        print("=" * 60)
        from disktool.cli import main
        rc = main([
            "scan",
            str(test_data["base"]),
            "-i", "test_index",
        ])
        assert rc == 0, f"scan 命令返回码: {rc}"
        print("✓ scan 命令执行成功")

        print("\n" + "=" * 60)
        print("【测试 2/3】 check 命令 - 检查新资源包")
        print("=" * 60)
        rc = main([
            "check",
            str(pkg_dir),
            "-i", "test_index",
        ])
        assert rc == 0, f"check 命令返回码: {rc}"
        print("✓ check 命令执行成功")

        print("\n" + "=" * 60)
        print("【测试 3/3】 plan 命令 - 生成清理计划")
        print("=" * 60)
        plan_output = tmp_root / "cleanup_plan.json"
        rc = main([
            "plan",
            "-i", "test_index",
            "-o", str(plan_output),
            "--prefer", "归档",
            "--dry-run",
        ])
        assert rc == 0, f"plan 命令返回码: {rc}"
        assert plan_output.exists(), "计划文件未生成"
        print(f"✓ plan 命令执行成功，计划已导出: {plan_output}")

        print("\n" + "=" * 60)
        print("所有测试通过 ✓")
        print("=" * 60)
        print(f"\n测试目录: {tmp_root}")
        print("您可以手动查看上述目录中的文件，验证功能。")
        return 0

    except AssertionError as e:
        print(f"\n✗ 测试失败: {e}")
        return 1
    except Exception as e:
        print(f"\n✗ 未预期的错误: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(run_test())
