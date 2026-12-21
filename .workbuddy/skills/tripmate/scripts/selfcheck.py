#!/usr/bin/env python3
"""TripMate 一键自验证：检查依赖、密钥、模块导入，并运行全部单元测试。

用法：在 TripMate 项目根目录执行
    python .workbuddy/skills/tripmate/scripts/selfcheck.py
测试均为 mock，不消耗 API 额度、不依赖网络。
"""
import importlib
import os
import sys
import unittest
from pathlib import Path

# 项目根 = 本脚本上四级（scripts -> tripmate -> skills -> .workbuddy -> 项目根）
ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

REQUIRED_MODULES = [
    "requests", "dotenv", "streamlit", "pydeck", "markdown_it",
    "budget_agent", "planner_agent", "review_agent", "workflow",
    "amap_agent", "meituan_agent", "weather_agent", "travel_config", "trip_view",
]
KEY_NAMES = ["DEEPSEEK_API_KEY", "REVIEW_API_KEY"]


def check_modules():
    failed = []
    for name in REQUIRED_MODULES:
        try:
            importlib.import_module(name)
            print(f"  [OK] 模块 {name}")
        except Exception as exc:  # noqa: BLE001
            failed.append(name)
            print(f"  [FAIL] 模块 {name}: {exc}")
    return failed


def check_keys():
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env", override=True)
    missing = []
    for name in KEY_NAMES:
        val = os.getenv(name, "").strip()
        ok = bool(val) and not val.startswith("请替换") and val != "your_key_here"
        print(f"  [{'OK' if ok else 'WARN'}] 密钥 {name}: {'已配置' if ok else '未配置（真实调用会失败，但不影响 mock 测试）'}")
        if not ok:
            missing.append(name)
    return missing


def run_tests():
    print("\n=== 运行单元测试（mock，不联网）===")
    suite = unittest.TestLoader().discover(str(ROOT), pattern="test_*.py")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


def main():
    print("=== TripMate 自验证 ===\n")
    print(f"项目根目录: {ROOT}\n")
    print("=== 1. 依赖与模块导入 ===")
    failed_modules = check_modules()
    print("\n=== 2. 密钥配置检查 ===")
    missing_keys = check_keys()
    print("\n=== 3. 单元测试 ===")
    tests_ok = run_tests()

    print("\n=== 自验证总结 ===")
    print(f"  模块导入: {'全部通过' if not failed_modules else '失败 ' + str(failed_modules)}")
    print(f"  密钥配置: {'必需密钥齐全' if not missing_keys else '缺少 ' + str(missing_keys)}")
    print(f"  单元测试: {'全部通过' if tests_ok else '存在失败'}")
    ok = not failed_modules and tests_ok
    print("\n结果:", "PASS ✅ 系统可正常运行与自验证" if ok else "FAIL ❌ 请按上面提示修复")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
