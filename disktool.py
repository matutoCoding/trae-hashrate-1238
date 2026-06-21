#!/usr/bin/env python3
"""
网盘资源维护命令行工具入口
使用: python disktool.py <command> [options]
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from disktool.cli import main

if __name__ == "__main__":
    sys.exit(main())
