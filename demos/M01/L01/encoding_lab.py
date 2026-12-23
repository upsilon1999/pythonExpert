"""
M01-L01 难点 Demo：字符编码（UTF-8 vs GBK）与 Windows 中文乱码真相

运行方式（在项目根目录 e:\\workspace\\pythonExpert 下）：
    python demos/M01/L01/encoding_lab.py

演示目标：
1. 展示同一句中文在 UTF-8（全球通用标准）与 GBK（Windows 简体中文历史默认编码）下
   对应的底层十六进制字节完全不同。
2. 现场复现“UTF-8 编码写入，却用 GBK 错误解码”导致的经典中文乱码（如 '浣犲ソ'）。
3. 演示读写文本文件时显式指定 encoding="utf-8" 的工程铁律。
"""

from __future__ import annotations

import locale
import sys
import tempfile
from pathlib import Path


def main() -> None:
    sample_text = "你好，后端工程师！"

    print("=" * 64)
    print("  M01-L01 实验：为什么 Windows 下经常出现中文乱码？")
    print("=" * 64)

    # 1. 查看当前 Python 运行环境的编码配置
    print("\n[1] 当前 Python 编码环境诊断：")
    print(f"  sys.getdefaultencoding()       = {sys.getdefaultencoding()}")
    print(f"  sys.stdout.encoding            = {sys.stdout.encoding}")
    print(f"  locale.getpreferredencoding()  = {locale.getpreferredencoding(False)}")
    print(f"  sys.flags.utf8_mode            = {sys.flags.utf8_mode}  (1 表示已开启 PYTHONUTF8=1)")

    # 2. 对比同一句中文在不同编码规则下的“二进制翻译结果”
    utf8_bytes = sample_text.encode("utf-8")
    gbk_bytes = sample_text.encode("gbk")

    print("\n[2] 同一句中文的底层字节对比：")
    print(f"  原始文本 : {sample_text}")
    print(f"  UTF-8    : 占用 {len(utf8_bytes):>2} 字节 -> {utf8_bytes.hex(' ')}")
    print(f"  GBK      : 占用 {len(gbk_bytes):>2} 字节 -> {gbk_bytes.hex(' ')}")
    print("  观察结论 : 在 UTF-8 中一个常见汉字占 3 字节；在 GBK 中占 2 字节，字节序列完全不同！")

    # 3. 复现经典乱码现场：用 UTF-8 写入，却拿 GBK 的字典去硬读
    print("\n[3] 乱码复现实验（UTF-8 字节被错误当成 GBK 解码）：")
    garbled = utf8_bytes.decode("gbk", errors="replace")
    print(f"  错误解码结果 : {garbled}")
    print("  真相揭晓     : 乱码不是文件坏了，而是“写入用的密码本”和“读取用的密码本”不一致！")

    # 4. 工程正确示范：永远显式声明 encoding="utf-8"
    print("\n[4] 工程标准做法：文件读写永远显式指定 encoding='utf-8'")
    with tempfile.TemporaryDirectory(prefix="pyexpert_enc_") as tmp_dir:
        demo_file = Path(tmp_dir) / "greeting.txt"
        demo_file.write_text(sample_text, encoding="utf-8")

        correct_read = demo_file.read_text(encoding="utf-8")
        print(f"  写入文件       : {demo_file.name}")
        print(f"  UTF-8 正确读取 : {correct_read}")


if __name__ == "__main__":
    main()
