# owner: AI
"""Test doubles and canned programs for the AI compiler tests."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Sequence, Tuple


class FakeLLM:
    """Plays back scripted replies; records every call. No network, no key."""

    def __init__(self, replies: Sequence[Any]):
        self.replies: List[Any] = list(replies)
        self.calls: List[Tuple[str, List[Dict[str, str]]]] = []

    def complete(self, system: str, messages: Sequence[Dict[str, str]]) -> str:
        self.calls.append((system, [dict(m) for m in messages]))
        if not self.replies:
            raise AssertionError("FakeLLM ran out of scripted replies")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    @property
    def last_user_message(self) -> str:
        return self.calls[-1][1][-1]["content"]


def answer(assembly: str, params: Dict[str, Any], ret: Any) -> str:
    return json.dumps({"assembly": assembly, "params": params, "return": ret})


def order(indexes: List[int]) -> str:
    return json.dumps({"order": indexes})


# --- programs -------------------------------------------------------------
ADD_PY = "def f(a, b):\n    c = a + b\n    return c - 1"
ADD_ASM = "ADD R3, R1, R2\nADDI R3, R3, -1"
ADD_PARAMS = {"a": {"reg": "R1"}, "b": {"reg": "R2"}}
ADD_RET = {"reg": "R3"}

# Sum of a 3-element array, written the naive way: every LW is followed by its
# consumer, so there are 3 load-use stalls (7 instructions -> 14 cycles).
SUM_PY = (
    "def f(arr):\n"
    "    s = 0\n"
    "    for i in range(3):\n"
    "        s = s + arr[i]\n"
    "    return s"
)
SUM_C = (
    "int f(int *arr) { int s = 0; for (int i = 0; i < 3; i++) { s = s + arr[i]; } return s; }"
)
SUM_ASM = (
    "ADDI R5, R0, 0\n"
    "LW R2, 0(R0)\nADD R5, R5, R2\n"
    "LW R3, 4(R0)\nADD R5, R5, R3\n"
    "LW R4, 8(R0)\nADD R5, R5, R4"
)
SUM_PARAMS = {"arr": {"mem": 0, "length": 3}}
SUM_RET = {"reg": "R5"}
# ADDI, LW, LW, LW, ADD, ADD, ADD  -> 0 stalls, 11 cycles
SUM_GOOD_ORDER = [0, 1, 3, 5, 2, 4, 6]
SUM_GOOD_ASM = (
    "ADDI R5, R0, 0\nLW R2, 0(R0)\nLW R3, 4(R0)\nLW R4, 8(R0)\n"
    "ADD R5, R5, R2\nADD R5, R5, R3\nADD R5, R5, R4"
)
