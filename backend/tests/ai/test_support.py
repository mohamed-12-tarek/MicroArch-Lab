# owner: AI
from __future__ import annotations

import pytest

from app.ai.support import UnsupportedConstruct, analyze


def test_python_signature_is_extracted():
    sig = analyze("python", "def f(a: int, arr: list[int]) -> int:\n    arr[0] = a & 3\n    return a | 1")
    assert [(p.name, p.kind) for p in sig.params] == [("a", "scalar"), ("arr", "array")]
    assert sig.returns_value and "->" not in sig.source  # annotations stripped


def test_c_signature_is_extracted():
    sig = analyze("c", "#include <stdint.h>\nvoid g(int x[4], int k) { x[0] = x[1] - k; }")
    assert [(p.name, p.kind, p.length_hint) for p in sig.params] == [("x", "array", 4), ("k", "scalar", None)]
    assert not sig.returns_value


@pytest.mark.parametrize("src", [
    "import os\ndef f(a): return a",
    "def f(a):\n    return len(a)",
    "def f(a):\n    return a ** 2",
    "def f(a):\n    return a << 32",
    "def f(a, k):\n    return a >> k",
    "def f(a, b):\n    return (a > 0) and (b > 0)",
    "def f(a):\n    return ~a",
    "def f(a):\n    x = [1, 2]\n    return a",
    "def f(a):\n    return 1.5",
    "def f(a):\n    return undefined_name",
    "def f(arr):\n    x = arr\n    return arr[0]",
    "def f(a):\n    for i in range(1000):\n        a = a + 1\n    return a",
    "def f(a):\n    for i in range(4):\n        for j in range(40):\n            a = a + 1\n    return a",
    "def f(a):\n    return a\ndef g(b):\n    return b",
    "x = 1",
    "def f(a, *rest):\n    return a",
    "",
])
def test_python_rejections(src):
    with pytest.raises(UnsupportedConstruct):
        analyze("python", src)


@pytest.mark.parametrize("src", [
    "int f(int a) { return a * 3; }",
    "int f(int *p) { return *p; }",
    "int f(int a) { return a << 32; }",
    "int f(int a, int k) { return a << k; }",
    "int f(int a) { return (a > 0) && (a < 5); }",
    "int f(int a) { switch (a) { default: return a; } }",
    "int f(int a) { for (int i = 0; i < a; i++) { } return a; }",
    "int f(int a) { return g(a); }",
    "int g(int a) { return a; }\nint f(int a) { return g(a); }",
    "#include <stdio.h>\nint f(int a) { return a; }",
    'int f(int a) { return "x"[0]; }',
    "int f(float a) { return 1; }",
    "int f(int a) { int arr[3]; return a; }",
    "int f(int a) { return &a; }",
])
def test_c_rejections(src):
    with pytest.raises(UnsupportedConstruct):
        analyze("c", src)


def test_xor_shifts_and_control_flow_are_accepted():
    py = analyze(
        "python",
        "def f(a, b):\n    if a < b:\n        return a ^ (b << 2)\n    return a >> 1",
    )
    assert py.returns_value
    c = analyze(
        "c",
        "int f(int a, int b) { if (a < b) { return a ^ (b << 2); } return a >> 1; }",
    )
    assert c.language == "c" and c.returns_value


def test_while_loop_is_accepted():
    py = analyze("python", "def f(a):\n    while a > 0:\n        a = a - 1\n    return a")
    assert py.returns_value
    c = analyze("c", "int f(int a) { while (a > 0) { a = a - 1; } return a; }")
    assert c.language == "c"


def test_rejection_message_lists_what_is_supported():
    with pytest.raises(UnsupportedConstruct) as info:
        analyze("python", "def f(a, b):\n    return a * b")
    assert "multiplication" in str(info.value) and "Supported:" in str(info.value)
