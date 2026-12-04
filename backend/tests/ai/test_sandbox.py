# owner: AI
"""The sandbox layer itself, fed *unvalidated* source (defence in depth)."""

from __future__ import annotations

import os
import time

import pytest

from app.ai import sandbox
from app.ai.errors import ReferenceError_, ToolchainUnavailable
from app.ai.support import analyze

CASE = {"scalars": {}, "arrays": {}}


def run(src, timeout=2):
    return sandbox.execute_python(src, "f", [], [CASE], timeout_s=timeout)


def test_python_and_c_references_agree():
    case = {"scalars": {"k": 10}, "arrays": {"arr": [1, 2, 3]}}
    py = analyze("python", "def f(arr, k):\n    s = k\n    for i in range(3):\n        s = s + arr[i]\n        arr[i] = arr[i] - 1\n    return s")
    assert sandbox.run_reference(py, [case])[0].returned == 16
    assert sandbox.run_reference(py, [case])[0].arrays == {"arr": [0, 1, 2]}
    if sandbox.find_c_compiler():
        c = analyze("c", "int f(int *arr, int k) { int s = k; for (int i = 0; i < 3; i++) { s += arr[i]; arr[i] = arr[i] - 1; } return s; }")
        got = sandbox.run_reference(c, [case])[0]
        assert (got.returned, got.arrays) == (16, {"arr": [0, 1, 2]})


def test_infinite_loop_is_stopped_by_the_timeout():
    start = time.time()
    with pytest.raises(ReferenceError_, match="did not finish"):
        run("def f():\n    while True:\n        pass", timeout=1)
    assert time.time() - start < 4


@pytest.mark.skipif(os.name != "posix", reason="resource limits are POSIX only")
def test_memory_bomb_is_stopped():
    with pytest.raises(ReferenceError_):
        run("def f():\n    x = [0] * (10 ** 10)\n    return 1")


@pytest.mark.parametrize("src", [
    "def f():\n    return __import__('os').getcwd()",
    "def f():\n    return open('/etc/passwd')",
    "def f():\n    return eval('1')",
    "def f():\n    import os\n    return 1",
])
def test_dangerous_builtins_do_not_exist(src):
    with pytest.raises(ReferenceError_):
        run(src)


def test_non_int_return_is_rejected():
    with pytest.raises(ReferenceError_, match="int"):
        run("def f():\n    return 'x'")


def test_no_compiler_raises_toolchain_unavailable(monkeypatch):
    monkeypatch.setattr(sandbox, "find_c_compiler", lambda: None)
    sig = analyze("c", "int f(int a) { return a; }")
    with pytest.raises(ToolchainUnavailable):
        sandbox.run_reference(sig, [{"scalars": {"a": 1}, "arrays": {}}])
    assert sandbox.check_c_compiles(sig) is None  # skipped, not an error
