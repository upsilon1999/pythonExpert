"""
M02-L03 L2 Demo 3: 浅拷贝（Shallow Copy）串改事故复现 vs 深拷贝（Deep Copy）

运行方式（在工作区根目录执行）:
    python demos/M02/L03/shallow_vs_deep_copy.py

学习目标:
1. 通过 id() 内存地址铁证，区分“直接赋值”“浅拷贝”“深拷贝”三者的本质区别。
2. 亲眼看到嵌套结构中 .copy() 引发的“隐蔽串改”线上事故。
3. 认清 [[0] * 3] * 3 这一经典二维列表初始化陷阱及其正确写法。
"""

from __future__ import annotations

import copy


def create_default_order_template() -> dict[str, object]:
    """构造一个嵌套结构的默认订单模板（外层 dict，内层包含 list）。"""
    return {
        "currency": "CNY",
        "items": ["标准包装盒"],
        "meta": {"channel": "web"},
    }


def demo_assignment_vs_shallow_vs_deep() -> None:
    """实验 1：对比直接赋值、浅拷贝、深拷贝在嵌套容器下的表现。"""
    print("=" * 68)
    print("【实验 1】订单模板复制事故：直接赋值 vs 浅拷贝 vs 深拷贝")
    print("=" * 68)

    # --- 场景 A：直接赋值（只是多贴了一张便利贴） ---
    template_a = create_default_order_template()
    order_a = template_a
    order_a["currency"] = "USD"
    print("\n[场景 A] 直接赋值 (order_a = template_a)")
    print(f"  外层对象是否同一个？ {order_a is template_a}  (id: {id(order_a)} == {id(template_a)})")
    print(f"  改 order_a['currency'] 后，原模板也被改了：{template_a['currency']}")

    # --- 场景 B：浅拷贝（外层新建，但内层 list/dict 仍共享同一份引用！） ---
    template_b = create_default_order_template()
    order_b = template_b.copy()  # 等价于 copy.copy(template_b)

    # 改外层不可变字段：互不影响
    order_b["currency"] = "USD"
    # 改内层可变 list：灾难发生！
    order_b["items"].append("iPhone 16")  # type: ignore[attr-defined]
    order_b["meta"]["channel"] = "mobile"  # type: ignore[index]

    print("\n[场景 B] 浅拷贝 (order_b = template_b.copy())")
    print(f"  外层 dict 是否同一个？ {order_b is template_b}  (外层已独立)")
    print(f"  内层 items 是否同一个？{order_b['items'] is template_b['items']}  <-- 警告：内层仍共享！")
    print(f"  内层 meta  是否同一个？{order_b['meta'] is template_b['meta']}  <-- 警告：内层仍共享！")
    print(f"  原模板 currency（未受影响）：{template_b['currency']}")
    print(f"  原模板 items   （惨遭污染）：{template_b['items']}")
    print(f"  原模板 meta    （惨遭污染）：{template_b['meta']}")
    assert "iPhone 16" in template_b["items"]  # type: ignore[operator]

    # --- 场景 C：深拷贝（外层 + 所有嵌套内层递归彻底克隆） ---
    template_c = create_default_order_template()
    order_c = copy.deepcopy(template_c)

    order_c["currency"] = "USD"
    order_c["items"].append("iPhone 16")  # type: ignore[attr-defined]
    order_c["meta"]["channel"] = "mobile"  # type: ignore[index]

    print("\n[场景 C] 深拷贝 (order_c = copy.deepcopy(template_c))")
    print(f"  外层 dict 是否同一个？ {order_c is template_c}")
    print(f"  内层 items 是否同一个？{order_c['items'] is template_c['items']}")
    print(f"  内层 meta  是否同一个？{order_c['meta'] is template_c['meta']}")
    print(f"  原模板完好无损：{template_c}")
    print(f"  新订单独立变更：{order_c}")
    assert template_c["items"] == ["标准包装盒"]
    assert template_c["meta"] == {"channel": "web"}


def demo_nested_list_multiply_trap() -> None:
    """实验 2：经典踩坑 [[0] * 3] * 3 —— 乘号复制的是内层列表的引用！"""
    print("\n" + "=" * 68)
    print("【实验 2】二维列表乘法陷阱：[[0] * 3] * 3 vs 列表推导式")
    print("=" * 68)

    # 错误写法：把同一个 [0, 0, 0] 的引用复制了 3 次
    bad_board = [[0] * 3] * 3
    bad_board[0][0] = 1
    print("\n[错误写法] bad_board = [[0] * 3] * 3，仅修改 bad_board[0][0] = 1：")
    for idx, row in enumerate(bad_board):
        print(f"  第 {idx} 行：{row}  (id={id(row)})")
    print("  >>> 3 行全变了！因为 3 个槽位指向内存里的同一个列表！")
    assert bad_board[0] is bad_board[1] is bad_board[2]

    # 正确写法：用列表推导式每次循环都新建一个独立列表
    good_board = [[0] * 3 for _ in range(3)]
    good_board[0][0] = 1
    print("\n[正确写法] good_board = [[0] * 3 for _ in range(3)]，修改 good_board[0][0] = 1：")
    for idx, row in enumerate(good_board):
        print(f"  第 {idx} 行：{row}  (id={id(row)})")
    print("  >>> 3 行内存地址各不相同，只有第 0 行第 0 列被修改！")
    assert good_board == [[1, 0, 0], [0, 0, 0], [0, 0, 0]]


def main() -> None:
    demo_assignment_vs_shallow_vs_deep()
    demo_nested_list_multiply_trap()


if __name__ == "__main__":
    main()
