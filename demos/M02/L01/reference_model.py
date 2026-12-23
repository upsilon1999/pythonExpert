r"""M02-L01 Demo 2：变量是“便利贴”而不是“盒子”——引用模型、可变/不可变与 is vs ==。

运行方式（Windows 11 PowerShell，位于仓库根目录）：
    python .\demos\M02\L01\reference_model.py
"""


def demo_immutable_rebind() -> None:
    """实验 1：不可变对象（int / str）——修改变量其实是“撕下便利贴贴到新对象”。"""
    print("=" * 64)
    print("实验 1：不可变对象（int）赋值与“修改”的真相")
    print("=" * 64)

    a = 1000
    b = a  # 把便利贴 b 也贴到同一个 1000 对象上
    print(f"初始状态: a={a}, id(a)={id(a)}")
    print(f"          b={b}, id(b)={id(b)} | a is b -> {a is b}")

    b = b + 1  # 整数不可变：在内存中新建对象 1001，再把 b 改贴到 1001
    print("\n执行 b = b + 1 之后：")
    print(f"          a={a}, id(a)={id(a)} (原地未动)")
    print(f"          b={b}, id(b)={id(b)} (贴到了全新对象)")
    print(f"          a is b -> {a is b}")
    print()


def demo_mutable_aliasing_bug() -> None:
    """实验 2：可变对象（list）——两个便利贴贴在同一个列表上，引发“幽灵串改”。"""
    print("=" * 64)
    print("实验 2：可变对象（list）共享引用导致的“幽灵串改”事故")
    print("=" * 64)

    cart_a = ["机械键盘", "无线鼠标"]
    cart_b = cart_a  # 危险！并没有复制一份新列表，只是多贴了一张便利贴

    print(f"初始: cart_a={cart_a}, id={id(cart_a)}")
    print(f"      cart_b={cart_b}, id={id(cart_b)} | cart_a is cart_b -> {cart_a is cart_b}")

    # 只操作 cart_b，原地追加商品
    cart_b.append("4K显示器")

    print("\n执行 cart_b.append('4K显示器') 之后：")
    print(f"      cart_a={cart_a}, id={id(cart_a)}  <-- 惨案：cart_a 也被改了！")
    print(f"      cart_b={cart_b}, id={id(cart_b)}")

    # 正确做法：明确创建独立副本
    cart_c = cart_a.copy()
    cart_c.append("降噪耳机")
    print("\n使用 cart_a.copy() 创建独立副本并修改 cart_c 之后：")
    print(f"      cart_a={cart_a}, id={id(cart_a)}")
    print(f"      cart_c={cart_c}, id={id(cart_c)}")
    print(f"      cart_a is cart_c -> {cart_a is cart_c} (不同内存地址)")
    print()


def demo_equality_vs_identity() -> None:
    """实验 3：==（长得一样）vs is（是不是同一个对象），以及小整数缓存陷阱。"""
    print("=" * 64)
    print("实验 3：== vs is，以及为什么严禁用 is 比较数字")
    print("=" * 64)

    list_1 = [1, 2, 3]
    list_2 = [1, 2, 3]
    print(f"list_1 == list_2 -> {list_1 == list_2} (内容相等)")
    print(f"list_1 is list_2 -> {list_1 is list_2} (内存地址不同: {id(list_1)} vs {id(list_2)})")

    # CPython 会预先缓存 [-5, 256] 范围内的小整数，但大整数每次动态运算会新建对象
    small_x = int("100")
    small_y = int("100")
    big_x = int("100000")
    big_y = int("100000")

    print("\nCPython 小整数缓存陷阱（演示用，切勿依赖此特性）：")
    print(f"  int('100') is int('100')       -> {small_x is small_y} (命中 [-5, 256] 缓存池)")
    print(f"  int('100000') is int('100000') -> {big_x is big_y} (超出缓存，各自新建对象！)")
    print(f"  int('100000') == int('100000') -> {big_x == big_y} (比值请永远用 ==)")


if __name__ == "__main__":
    demo_immutable_rebind()
    demo_mutable_aliasing_bug()
    demo_equality_vs_identity()
