r"""M02-L02 Demo 3：带输入校验的命令行计算器（while True + 卫语句 + 状态机循环）。

运行方式（Windows 11 PowerShell，位于仓库根目录）：
    # 1. 自动演示模式（无需手动输入，直接观摩完整交互与异常校验）：
    python .\demos\M02\L02\cli_calculator_loop.py --demo

    # 2. 真实交互模式（你可以亲自敲入表达式，如 0.1 + 0.2，输入 quit 退出）：
    python .\demos\M02\L02\cli_calculator_loop.py
"""

import sys
from decimal import Decimal, InvalidOperation


SUPPORTED_OPS = {"+", "-", "*", "/"}


def evaluate_expression(raw_line: str) -> tuple[bool, str]:
    """解析并计算形如 '<数字A> <运算符> <数字B>' 的表达式。

    使用卫语句逐层拦截非法输入，返回 (是否成功, 结果或错误提示)。
    """
    parts = raw_line.strip().split()
    if len(parts) != 3:
        return False, "格式错误：请输入 3 段内容，并用空格隔开，例如：0.1 + 0.2"

    left_text, operator, right_text = parts

    if operator not in SUPPORTED_OPS:
        return False, f"不支持的运算符 '{operator}'，当前仅支持：+ - * /"

    try:
        left = Decimal(left_text)
        right = Decimal(right_text)
    except InvalidOperation:
        return False, f"数字解析失败：'{left_text}' 或 '{right_text}' 不是合法数字"

    if operator == "/" and right == Decimal("0"):
        return False, "数学错误：除数不能为 0"

    if operator == "+":
        result = left + right
    elif operator == "-":
        result = left - right
    elif operator == "*":
        result = left * right
    else:
        result = left / right

    return True, f"{left} {operator} {right} = {result}"


def run_calculator(scripted_inputs: list[str] | None = None) -> None:
    """运行命令行计算器状态机循环。

    参数 scripted_inputs 不为 None 时，按顺序回放预设指令（用于自动化演示与测试）；
    为 None 时，进入真实的 input() 交互模式。
    """
    print("=" * 64)
    print("精密命令行计算器（基于 Decimal，输入 help 查看帮助，quit 退出）")
    print("=" * 64)

    history: list[str] = []
    step_index = 0

    while True:
        # 1. 获取输入（兼容回放模式与真实键盘输入）
        if scripted_inputs is not None:
            if step_index >= len(scripted_inputs):
                break
            raw_line = scripted_inputs[step_index]
            step_index += 1
            print(f"\ncalc> {raw_line}")
        else:
            try:
                raw_line = input("\ncalc> ")
            except (KeyboardInterrupt, EOFError):
                print(f"\n检测到中断信号，已安全退出。本次共完成 {len(history)} 次有效计算。")
                break

        command = raw_line.strip().lower()

        # 2. 卫语句：空行直接跳过，进入下一轮循环
        if not command:
            continue

        # 3. 状态机控制指令
        if command in {"quit", "exit", "q"}:
            print(f"再见！本次会话共完成 {len(history)} 次有效计算。")
            break

        if command == "help":
            print("用法：<数字> <运算符> <数字>（例如：0.1 + 0.2），支持 + - * /")
            print("指令：help（帮助）| history（历史记录）| quit（退出）")
            continue

        if command == "history":
            if not history:
                print("暂无计算历史。")
            else:
                for idx, record in enumerate(history, start=1):
                    print(f"  {idx}. {record}")
            continue

        # 4. 正常业务计算
        ok, message = evaluate_expression(raw_line)
        if not ok:
            print(f"[校验拦截] {message}")
            continue

        history.append(message)
        print(f"[计算结果] {message}")


def main() -> None:
    if "--demo" in sys.argv:
        demo_commands = [
            "help",
            "",
            "0.1 + 0.2",
            "100 / 0",
            "10 ^ 2",
            "abc + 5",
            "199.90 * 3",
            "history",
            "quit",
        ]
        run_calculator(scripted_inputs=demo_commands)
    else:
        run_calculator()


if __name__ == "__main__":
    main()
