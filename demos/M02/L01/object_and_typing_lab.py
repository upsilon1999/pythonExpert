r"""M02-L01 Demo 1：Python 对象模型（id/type/value）与动态强类型实验。

运行方式（Windows 11 PowerShell，位于仓库根目录）：
    python .\demos\M02\L01\object_and_typing_lab.py
"""


def inspect_object(label: str, obj: object) -> None:
    """打印任意 Python 对象的三要素：内存身份(id)、类型(type)、值(value)。"""
    print(f"  {label:<12} -> id={id(obj)} | type={type(obj).__name__:<8} | value={obj!r}")


def demo_object_trinity() -> None:
    """实验 1：一切皆对象——每个值在内存中都自带三张身份证信息。"""
    print("=" * 64)
    print("实验 1：Python 对象的三要素（id / type / value）")
    print("=" * 64)

    age = 25
    price = 19.9
    username = "alice"
    is_vip = True
    empty_value = None

    inspect_object("age", age)
    inspect_object("price", price)
    inspect_object("username", username)
    inspect_object("is_vip", is_vip)
    inspect_object("empty_value", empty_value)
    print()


def demo_dynamic_and_strong_typing() -> None:
    """实验 2：动态类型（变量名可改贴别的对象）vs 强类型（绝不偷偷乱转换）。"""
    print("=" * 64)
    print("实验 2：动态类型 vs 强类型")
    print("=" * 64)

    # 1) 动态类型：同一个变量名，运行时可以重新指向完全不同类型的对象
    payload = 100
    print("[动态类型] 初始绑定为整数：")
    inspect_object("payload", payload)

    payload = "100"
    print("[动态类型] 重新绑定为字符串（id 和 type 都变了）：")
    inspect_object("payload", payload)

    # 2) 强类型：不会像弱类型语言那样把 "100" 和 5 悄悄拼成 "1005" 或算成 105
    print("\n[强类型] 尝试直接计算 '100' + 5：")
    try:
        _ = "100" + 5  # type: ignore[operator]
    except TypeError as exc:
        print(f"  Python 立刻拒绝并报错 -> TypeError: {exc}")

    # 正确做法：显式转换类型，意图清晰、绝不含糊
    explicit_sum = int("100") + 5
    explicit_concat = "100" + str(5)
    print(f"  显式转整数相加 int('100') + 5  = {explicit_sum!r}")
    print(f"  显式转字符串拼接 '100' + str(5) = {explicit_concat!r}")
    print()


def demo_bool_and_none_facts() -> None:
    """实验 3：两个后端高频细节——bool 是 int 的子类，None 是全局唯一单例。"""
    print("=" * 64)
    print("实验 3：bool 与 None 的底层小真相")
    print("=" * 64)

    print(f"isinstance(True, int)  -> {isinstance(True, int)}")
    print(f"True == 1, False == 0  -> {True == 1}, {False == 0}")
    print(f"True + True + False    -> {True + True + False}  (统计列表里有多少个 True 常用技巧)")

    a = None
    b = None
    print(f"\nid(a) == id(b)         -> {id(a) == id(b)} (全程序只有一个 None 对象)")
    print(f"a is None              -> {a is None}  (工业界判断空值的唯一推荐写法)")


if __name__ == "__main__":
    demo_object_trinity()
    demo_dynamic_and_strong_typing()
    demo_bool_and_none_facts()
