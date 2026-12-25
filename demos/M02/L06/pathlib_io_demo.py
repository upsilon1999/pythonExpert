"""
M02-L06 Demo 1：pathlib 跨平台路径与 JSON / CSV 安全读写（Windows 11 避坑版）

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L06\\pathlib_io_demo.py
"""

from __future__ import annotations

import csv
import json
import tempfile
from pathlib import Path


def section(title: str) -> None:
    print(f"\n{'=' * 66}")
    print(f"  {title}")
    print(f"{'=' * 66}")


def demo_pathlib_basics() -> None:
    section("实验 1：pathlib.Path 跨平台路径拼接与常用属性")

    # __file__ 是当前脚本的路径；resolve() 将其转为不含 .. 的标准绝对路径
    script_path = Path(__file__).resolve()
    script_dir = script_path.parent

    # 用 "/" 运算符拼接路径：Windows 自动转成 "\"，Linux/Docker 自动用 "/"，彻底告别手拼反斜杠！
    virtual_config = script_dir / "config" / "app.json"

    print("当前脚本绝对路径 :", script_path)
    print("脚本所在目录     :", script_dir)
    print("文件名 (name)    :", script_path.name)
    print("纯文件名 (stem)  :", script_path.stem)
    print("后缀名 (suffix)  :", script_path.suffix)
    print("拼接出的配置路径 :", virtual_config)
    assert script_path.exists()
    assert script_path.suffix == ".py"


def demo_json_and_csv_io() -> None:
    section("实验 2：JSON 与 CSV 读写（强制 UTF-8 + Windows CSV newline='' 铁律）")

    # 使用 TemporaryDirectory 创建独立临时沙盒目录，with 结束自动清理，不污染工作区
    with tempfile.TemporaryDirectory(prefix="m02_l06_io_") as tmp_dir:
        base = Path(tmp_dir)
        data_dir = base / "exports"
        # parents=True 自动补齐中间缺失目录；exist_ok=True 目录已存在时不报错
        data_dir.mkdir(parents=True, exist_ok=True)

        # --- 1) JSON 写入与读取 ---
        report = {
            "service": "order-api",
            "region": "华东一区",
            "total_orders": 2,
            "items": [
                {"order_id": "ORD-001", "user": "张三", "amount": "199.50"},
                {"order_id": "ORD-002", "user": "李四", "amount": "89.00"},
            ],
        }
        json_file = data_dir / "report.json"

        # ensure_ascii=False 让中文直接可读（而不是 \u534e\u4e1c）；indent=2 美化缩进
        json_text = json.dumps(report, ensure_ascii=False, indent=2)
        json_file.write_text(json_text, encoding="utf-8")

        loaded_report = json.loads(json_file.read_text(encoding="utf-8"))
        print("JSON 文件路径 :", json_file)
        print("JSON 读回验证 :", loaded_report["region"], "| 订单数:", loaded_report["total_orders"])
        assert loaded_report == report

        # --- 2) CSV 写入与读取（Windows 必写 newline="" 防隔行空行！） ---
        csv_file = data_dir / "orders.csv"
        fieldnames = ["order_id", "user", "amount"]

        with csv_file.open(mode="w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(report["items"])

        # 验证原始文本行没有多余空行
        raw_lines = csv_file.read_text(encoding="utf-8").splitlines()
        print("CSV 原始行内容:", raw_lines)
        assert len(raw_lines) == 3  # 1 行表头 + 2 行数据

        with csv_file.open(mode="r", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        print("CSV DictReader 读回:", rows)
        assert rows == report["items"]

    print("临时沙盒目录已自动清理，工作区保持 100% 干净！")


if __name__ == "__main__":
    demo_pathlib_basics()
    demo_json_and_csv_io()
    print("\n[OK] Demo 1 全部实验与断言通过！")
