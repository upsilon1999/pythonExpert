"""
M02-L03 L1/L2 Demo 1: 四大容器核心操作、集合运算、推导式与经典避坑

运行方式（在工作区根目录执行）:
    python demos/M02/L03/containers_and_comprehensions.py

学习目标:
1. 熟练区分 list / tuple / dict / set 的创建语法边界（如 (42,) 与 set()）。
2. 掌握字典安全读写 (.get / items) 与集合的去重、交/并/差集运算。
3. 掌握列表/字典/集合推导式，以及规避“边遍历边删除列表元素”的跳项 Bug。
"""

from __future__ import annotations


def demo_syntax_traps() -> None:
    """实验 1：新手最容易写错的容器字面量边界。"""
    print("=" * 68)
    print("【实验 1】四大容器字面量边界：单元素元组与空集合")
    print("=" * 68)

    not_a_tuple = (42)
    real_tuple = (42,)
    empty_dict = {}
    empty_set: set[str] = set()

    print(f"  (42)  的类型是：{type(not_a_tuple).__name__}  <-- 没逗号只是数学括号！")
    print(f"  (42,) 的类型是：{type(real_tuple).__name__}  <-- 必须带逗号才是单元素元组")
    print(f"  {{}}    的类型是：{type(empty_dict).__name__}  <-- 空花括号永远是 dict")
    print(f"  set() 的类型是：{type(empty_set).__name__}  <-- 空集合必须用 set()")

    assert isinstance(not_a_tuple, int)
    assert isinstance(real_tuple, tuple)
    assert isinstance(empty_dict, dict)
    assert isinstance(empty_set, set)


def demo_dict_and_set_patterns() -> None:
    """实验 2：后端高频实战——字典安全计数与集合交并差运算。"""
    print("\n" + "=" * 68)
    print("【实验 2】字典安全读取/统计 与 集合交/并/差集运算")
    print("=" * 68)

    # 1. 字典安全读取 .get() 与状态码频次统计
    status_codes = [200, 200, 404, 200, 500, 404, 200]
    counts: dict[int, int] = {}
    for code in status_codes:
        # 用 .get(code, 0) 避免首次出现时触发 KeyError
        counts[code] = counts.get(code, 0) + 1

    print(f"  HTTP 状态码统计：{counts}")
    print(f"  查询不存在的状态码 502（用 .get 兜底）：{counts.get(502, 0)}")
    assert counts == {200: 4, 404: 2, 500: 1}

    # 2. 集合运算：分析昨天和今天活跃用户的留存与新增
    yesterday_users = {"u101", "u102", "u103", "u104"}
    today_users = {"u103", "u104", "u105", "u106"}

    retained = yesterday_users & today_users   # 交集：两天都活跃（次日留存）
    new_users = today_users - yesterday_users  # 差集：今天新增活跃
    churned = yesterday_users - today_users    # 差集：昨天来今天没来（流失）
    all_active = yesterday_users | today_users # 并集：两天总去重活跃用户

    print(f"\n  次日留存用户 (交集 &)：{sorted(retained)}")
    print(f"  今日新增用户 (差集 -)：{sorted(new_users)}")
    print(f"  今日流失用户 (差集 -)：{sorted(churned)}")
    print(f"  两日总活跃数 (并集 |)：{len(all_active)} 人 -> {sorted(all_active)}")
    assert retained == {"u103", "u104"}
    assert new_users == {"u105", "u106"}


def demo_comprehensions_and_safe_filter() -> None:
    """实验 3：三大推导式与规避“边遍历边删除”跳项 Bug。"""
    print("\n" + "=" * 68)
    print("【实验 3】三大推导式 & 为什么绝不能边遍历边 remove()")
    print("=" * 68)

    # 1. 反面教材：边遍历边删除列表元素，会漏删相邻的无效数据！
    raw_scores = [85, -1, -5, 92, -3, 78]
    buggy = raw_scores.copy()
    for score in buggy:
        if score < 0:
            buggy.remove(score)  # 删除 -1 后，后面的 -5 左移占了原位置，循环指针直接跳过它！
    print(f"  [反面教材] 边遍历边 remove 负数结果：{buggy}  <-- -5 漏删了！")
    assert -5 in buggy

    # 2. 正解：列表推导式生成新列表（简洁、安全、性能好）
    valid_scores = [score for score in raw_scores if score >= 0]
    print(f"  [正确写法] 列表推导式过滤负数结果：{valid_scores}")
    assert valid_scores == [85, 92, 78]

    # 3. 字典推导式：批量构建商品折扣价映射
    prices = {"keyboard": 299, "mouse": 129, "monitor": 1599}
    discounted = {name: round(price * 0.9, 2) for name, price in prices.items() if price >= 200}
    print(f"  [字典推导式] 满 200 打 9 折商品：{discounted}")
    assert discounted == {"keyboard": 269.1, "monitor": 1439.1}

    # 4. 集合推导式：提取日志中所有出现过的去重错误模块名（统一转小写）
    raw_modules = ["Auth", "payment", "AUTH", "Order", "Payment"]
    unique_modules = {m.lower() for m in raw_modules}
    print(f"  [集合推导式] 去重归一化模块名：{sorted(unique_modules)}")
    assert unique_modules == {"auth", "order", "payment"}


def main() -> None:
    demo_syntax_traps()
    demo_dict_and_set_patterns()
    demo_comprehensions_and_safe_filter()


if __name__ == "__main__":
    main()
