import argparse
import sys

from .scanner import cmd_scan
from .checker import cmd_check
from .planner import cmd_plan


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="disktool",
        description="网盘资源维护命令行工具 - scan / check / plan",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  # 扫描本地目录生成索引
  disktool scan D:\\MyCloud -i my_index

  # 从导出的网盘清单导入
  disktool scan manifest.json -m -i baiduyun

  # 检查新资源包与历史索引的差异
  disktool check D:\\NewPackage -i my_index

  # 生成清理计划 (先人工确认, 再执行)
  disktool plan -i my_index -o cleanup_plan.sh

  # 生成计划时优先保留某路径下的文件
  disktool plan -i my_index --prefer "归档" --prefer "正式版"
        """,
    )

    subparsers = parser.add_subparsers(dest="command", help="可用命令")

    scan_parser = subparsers.add_parser(
        "scan",
        help="扫描目录或清单文件，生成哈希索引并显示统计",
    )
    scan_parser.add_argument(
        "source",
        help="要扫描的本地目录路径，或导出的网盘清单文件(JSON)",
    )
    scan_parser.add_argument(
        "-m", "--manifest",
        action="store_true",
        help="将 source 视为导出的清单文件(JSON格式) 而非目录",
    )
    scan_parser.add_argument(
        "-i", "--index",
        help="索引名称 (默认: default)，用于后续 check/plan 引用",
    )
    scan_parser.add_argument(
        "-a", "--algorithm",
        default="md5",
        choices=["md5", "sha1", "sha256"],
        help="哈希算法 (默认: md5)",
    )
    scan_parser.add_argument(
        "--no-recursive",
        action="store_true",
        help="不递归扫描子目录",
    )
    scan_parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="静默模式，只显示结果不显示进度",
    )

    check_parser = subparsers.add_parser(
        "check",
        help="检查新资源包，比对历史索引识别重复/新增/改名文件",
    )
    check_parser.add_argument(
        "source",
        help="新资源包的目录路径，或清单文件(JSON)",
    )
    check_parser.add_argument(
        "-m", "--manifest",
        action="store_true",
        help="将 source 视为清单文件而非目录",
    )
    check_parser.add_argument(
        "-i", "--index",
        help="历史索引名称 (默认: default)",
    )
    check_parser.add_argument(
        "-a", "--algorithm",
        default="md5",
        choices=["md5", "sha1", "sha256"],
        help="哈希算法 (默认: md5)",
    )
    check_parser.add_argument(
        "--no-recursive",
        action="store_true",
        help="不递归扫描子目录",
    )
    check_parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="静默模式",
    )

    plan_parser = subparsers.add_parser(
        "plan",
        help="生成清理计划，按保留/删除/版本分段列出",
    )
    plan_parser.add_argument(
        "-i", "--index",
        help="索引名称 (默认: default)",
    )
    plan_parser.add_argument(
        "-o", "--output",
        help="导出计划到文件 (支持 .json 或 .sh 文本脚本)",
    )
    plan_parser.add_argument(
        "--prefer",
        action="append",
        default=[],
        metavar="KEYWORD",
        help="优先保留路径中包含该关键词的文件 (可多次指定)",
    )
    plan_parser.add_argument(
        "--no-version-detect",
        action="store_true",
        help="不进行疑似版本检测 (只处理完全相同的文件)",
    )
    plan_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="仅输出计划，提示不会实际删除",
    )
    plan_parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="只显示概览，不显示明细",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return 0

    try:
        if args.command == "scan":
            return cmd_scan(args)
        elif args.command == "check":
            return cmd_check(args)
        elif args.command == "plan":
            return cmd_plan(args)
        else:
            parser.print_help()
            return 1
    except KeyboardInterrupt:
        print("\n操作已中断。")
        return 130
    except FileNotFoundError as e:
        print(f"错误: {e}")
        return 2
    except Exception as e:
        print(f"未预期的错误: {type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
