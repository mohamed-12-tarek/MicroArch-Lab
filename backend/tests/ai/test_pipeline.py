# owner: AI
"""End-to-end tests of the AI pipeline with a scripted (mock) LLM."""

from __future__ import annotations

import shutil

import pytest

from app.ai import sandbox
from app.ai.errors import LLMUpstreamError
from app.ai.pipeline import compile_source

from .fakes import (
    ADD_ASM, ADD_PARAMS, ADD_PY, ADD_RET, SUM_ASM, SUM_C, SUM_GOOD_ASM, SUM_GOOD_ORDER,
    SUM_PARAMS, SUM_PY, SUM_RET, FakeLLM, answer, order,
)

needs_gcc = pytest.mark.skipif(shutil.which("gcc") is None and shutil.which("cc") is None,
                               reason="no C compiler installed")


def sum_answer(asm: str = SUM_ASM) -> str:
    return answer(asm, SUM_PARAMS, SUM_RET)


# --------------------------------------------------------------------------
# 1. successful translation
# --------------------------------------------------------------------------
def test_successful_translation_is_verified():
    llm = FakeLLM([answer(ADD_ASM, ADD_PARAMS, ADD_RET)])
    result = compile_source(ADD_PY, "python", llm)

    assert result.success
    assert result.assembly == ADD_ASM
    assert result.verification.status == "passed"
    assert result.verification.cases_checked == 7
    assert (result.cycles_before, result.stalls_before) == (6, 0)
    assert (result.cycles_after, result.stalls_after) == (6, 0)
    assert result.optimized is False
    assert result.attempts == 1
    assert len(llm.calls) == 1  # no stalls -> the scheduler is never called
    assert [h.kind for h in result.hazards] == ["forwarding"]


# --------------------------------------------------------------------------
# 2. errors[] are sent back and fixed (<= 3 repairs)
# --------------------------------------------------------------------------
def test_parse_error_is_sent_back_to_the_llm_and_fixed():
    bad = "ADD R2, R1, R1\nMULT R2, R2, R2"
    llm = FakeLLM([
        answer(bad, {"a": {"reg": "R1"}}, {"reg": "R2"}),
        answer("ADD R2, R1, R1", {"a": {"reg": "R1"}}, {"reg": "R2"}),
    ])
    result = compile_source("def f(a):\n    return a + a", "python", llm)

    assert result.success and result.attempts == 2
    assert "Line 2: Unsupported instruction: MULT" in llm.calls[1][1][-1]["content"]
    assert result.verification.status == "passed"


def test_simulation_error_is_sent_back_too():
    src = "def f(arr):\n    return arr[0]"
    p = {"arr": {"mem": 0, "length": 1}}
    llm = FakeLLM([
        answer("LW R2, 2(R0)", p, {"reg": "R2"}),  # unaligned
        answer("LW R2, 0(R0)", p, {"reg": "R2"}),
    ])
    result = compile_source(src, "python", llm)

    assert result.success and result.attempts == 2
    assert "Unaligned memory address: 2" in llm.last_user_message
    assert "Line 1" in llm.last_user_message


def test_bad_mapping_is_sent_back():
    llm = FakeLLM([
        answer(ADD_ASM, {"x": {"reg": "R1"}, "y": {"reg": "R2"}}, ADD_RET),
        answer(ADD_ASM, ADD_PARAMS, ADD_RET),
    ])
    result = compile_source(ADD_PY, "python", llm)

    assert result.success and result.attempts == 2
    assert "must contain exactly" in llm.last_user_message


def test_non_json_reply_counts_as_an_attempt():
    llm = FakeLLM(["Sure! Here is your assembly: ADD R3, R1, R2", answer(ADD_ASM, ADD_PARAMS, ADD_RET)])
    result = compile_source(ADD_PY, "python", llm)
    assert result.success and result.attempts == 2


def test_markdown_fenced_json_is_accepted():
    llm = FakeLLM(["```json\n" + answer(ADD_ASM, ADD_PARAMS, ADD_RET) + "\n```"])
    assert compile_source(ADD_PY, "python", llm).success


def test_gives_up_after_three_repairs():
    bad = answer("MULT R3, R1, R2", ADD_PARAMS, ADD_RET)
    llm = FakeLLM([bad] * 4)
    result = compile_source(ADD_PY, "python", llm)

    assert not result.success
    assert result.assembly is None
    assert result.attempts == 4 and len(llm.calls) == 4
    assert result.errors[0].type == "translation"
    assert "MULT" in result.errors[0].message


def test_index_error_from_short_array_is_fed_back():
    src = "def f(arr):\n    return arr[0] + arr[1]"
    llm = FakeLLM([
        answer("LW R2, 0(R0)", {"arr": {"mem": 0, "length": 1}}, {"reg": "R2"}),
        answer("LW R2, 0(R0)\nLW R3, 4(R0)\nADDI R5, R0, 0\nADD R4, R2, R3",
               {"arr": {"mem": 0, "length": 2}}, {"reg": "R4"}),
    ])
    result = compile_source(src, "python", llm)
    assert result.success and result.attempts == 2
    assert "IndexError" in llm.last_user_message


# --------------------------------------------------------------------------
# 3. verification failure: never return the assembly as correct
# --------------------------------------------------------------------------
def test_wrong_assembly_is_reported_as_failed_without_assembly():
    wrong = "ADD R3, R1, R2\nADDI R3, R3, 1"  # +1 instead of -1
    llm = FakeLLM([answer(wrong, ADD_PARAMS, ADD_RET)])
    result = compile_source(ADD_PY, "python", llm)

    assert not result.success
    assert result.assembly is None
    assert result.verification.status == "failed"
    assert "Case" in result.verification.reason and "R3" in result.verification.reason
    assert result.errors[0].type == "verification"
    assert len(llm.calls) == 1  # no optimisation of a wrong program


def test_array_result_is_compared_too():
    src = "def f(arr):\n    arr[0] = arr[1] + arr[1]"
    p = {"arr": {"mem": 0, "length": 2}}
    ok = FakeLLM([answer("LW R2, 4(R0)\nADDI R3, R0, 0\nADD R2, R2, R2\nSW R2, 0(R0)", p, None)])
    assert compile_source(src, "python", ok).verification.status == "passed"
    bad = FakeLLM([answer("LW R2, 4(R0)\nSW R2, 0(R0)", p, None)])
    result = compile_source(src, "python", bad)
    assert result.verification.status == "failed" and "array `arr`" in result.verification.reason


# --------------------------------------------------------------------------
# 4. unsupported programs: clear message, no guessing, no LLM call
# --------------------------------------------------------------------------
@pytest.mark.parametrize("language,source", [
    ("python", "def f(a, b):\n    return a * b"),
    ("python", "def f(a, b):\n    if a and b:\n        return 1\n    return 2"),
    ("python", "def f(n):\n    while n < 4:\n        n = n << n\n    return n"),
    ("python", "def f(n):\n    for i in range(n):\n        pass\n    return n"),
    ("python", "def f(a):\n    return f(a)"),
    ("python", "def f(a):\n    return 'hi'"),
    ("c", "int f(int a, int b) { return a * b; }"),
    ("c", "int f(int a) { if ((a > 1) && (a < 5)) { return 1; } return 2; }"),
    ("c", "int f(int a) { return a / 2; }"),
    ("c", "int f(int a) { return f(a); }"),
])
def test_unsupported_source_returns_a_clear_message_without_calling_the_llm(language, source):
    llm = FakeLLM([])
    result = compile_source(source, language, llm)

    assert not result.success and result.assembly is None
    assert result.errors[0].type == "unsupported"
    assert "Supported:" in result.errors[0].message
    assert llm.calls == []


def test_llm_may_declare_unsupported():
    llm = FakeLLM([__import__("json").dumps({"unsupported": "needs a shift"})])
    result = compile_source(ADD_PY, "python", llm)
    assert result.errors[0].type == "unsupported" and "needs a shift" in result.errors[0].message


# --------------------------------------------------------------------------
# 5. reordering reduces stalls
# --------------------------------------------------------------------------
def test_reordering_removes_load_use_stalls_and_stays_correct():
    llm = FakeLLM([sum_answer(), order(SUM_GOOD_ORDER)])
    result = compile_source(SUM_PY, "python", llm)

    assert result.success and result.optimized
    assert (result.cycles_before, result.stalls_before) == (14, 3)
    assert (result.cycles_after, result.stalls_after) == (11, 0)
    assert result.assembly == SUM_GOOD_ASM
    assert result.verification.status == "passed"
    load_use = [h for h in result.hazards if h.kind == "load-use"]
    assert len(load_use) == 3 and all(h.resolved for h in load_use)
    assert {h.register_name for h in load_use} == {"R2", "R3", "R4"}


def test_invalid_order_is_rejected_then_a_valid_one_is_accepted():
    breaks_raw = [0, 2, 1, 3, 4, 5, 6]  # ADD uses R2 before the LW that loads it
    llm = FakeLLM([sum_answer(), order(breaks_raw), order(SUM_GOOD_ORDER)])
    result = compile_source(SUM_PY, "python", llm)

    assert result.optimized and result.stalls_after == 0
    assert "Invalid order" in llm.last_user_message or "must stay before" in llm.calls[2][1][-1]["content"]
    assert any("attempt 1 rejected" in w for w in result.warnings)


def test_falls_back_to_the_original_when_no_valid_order_is_found():
    not_a_permutation = [0, 1, 2]
    llm = FakeLLM([sum_answer(), order(not_a_permutation), order([0, 0, 0, 0, 0, 0, 0])])
    result = compile_source(SUM_PY, "python", llm)

    assert result.success and not result.optimized
    assert result.assembly == SUM_ASM.replace("\n", "\n")  # unchanged
    assert (result.stalls_before, result.stalls_after) == (3, 3)
    assert any("No valid reordering" in w for w in result.warnings)
    load_use = [h for h in result.hazards if h.kind == "load-use"]
    assert len(load_use) == result.stalls_before and not any(h.resolved for h in load_use)


def test_an_order_that_does_not_reduce_stalls_is_not_accepted():
    identity = list(range(7))
    llm = FakeLLM([sum_answer(), order(identity), order(identity)])
    result = compile_source(SUM_PY, "python", llm)
    assert not result.optimized
    assert "still has 3 stall" in llm.last_user_message


def test_llm_failure_during_reordering_keeps_the_verified_translation():
    llm = FakeLLM([sum_answer(), LLMUpstreamError("provider down")])
    result = compile_source(SUM_PY, "python", llm)
    assert result.success and not result.optimized
    assert result.verification.status == "passed"
    assert any("Reordering skipped" in w for w in result.warnings)


# --------------------------------------------------------------------------
# 6. C
# --------------------------------------------------------------------------
@needs_gcc
def test_c_translation_is_verified_by_running_the_c_program():
    llm = FakeLLM([sum_answer(), order(SUM_GOOD_ORDER)])
    result = compile_source(SUM_C, "c", llm)
    assert result.success and result.optimized
    assert result.verification.status == "passed"
    assert (result.cycles_before, result.cycles_after) == (14, 11)


@needs_gcc
def test_c_wrong_assembly_fails():
    wrong = SUM_ASM.replace("ADD R5, R5, R3", "SUB R5, R5, R3")
    result = compile_source(SUM_C, "c", FakeLLM([sum_answer(wrong)]))
    assert not result.success and result.verification.status == "failed"


@needs_gcc
def test_c_that_does_not_compile_is_rejected_before_the_llm():
    llm = FakeLLM([])
    result = compile_source("int f(int a) { return a +; }", "c", llm)
    assert not result.success and "does not compile" in result.errors[0].message
    assert llm.calls == []


@needs_gcc
def test_c_int_overflow_wraps_like_the_simulator():
    src = "int f(int a, int b) { return a + b; }"
    llm = FakeLLM([answer("ADD R3, R1, R2", {"a": {"reg": "R1"}, "b": {"reg": "R2"}}, {"reg": "R3"})])
    assert compile_source(src, "c", llm).verification.status == "passed"


# --------------------------------------------------------------------------
# 7. new ISA features: xor, shifts, branches, while, directives
# --------------------------------------------------------------------------
def test_xor_and_shift_are_translated_and_verified():
    src = "def f(a):\n    return (a ^ 3) << 2"
    asm = "XORI R2, R1, 3\nSLL R3, R2, 2"
    llm = FakeLLM([answer(asm, {"a": {"reg": "R1"}}, {"reg": "R3"})])
    result = compile_source(src, "python", llm)

    assert result.success and result.assembly == asm
    assert result.verification.status == "passed"
    assert result.optimized is False


def test_arithmetic_right_shift_matches_python():
    src = "def f(a):\n    return a >> 3"
    asm = "SRA R2, R1, 3"
    llm = FakeLLM([answer(asm, {"a": {"reg": "R1"}}, {"reg": "R2"})])
    result = compile_source(src, "python", llm)
    assert result.success and result.verification.status == "passed"


IF_ASM = (
    "BLT R1, R2, then\n"
    "ADD R3, R1, R0\n"
    "BEQ R0, R0, done\n"
    "then: ADD R3, R2, R0\n"
    "done: NOP"
)


def test_if_else_is_translated_to_branches_and_labels():
    src = "def f(a, b):\n    if a < b:\n        return b\n    return a"
    mapping = {"a": {"reg": "R1"}, "b": {"reg": "R2"}}
    llm = FakeLLM([answer(IF_ASM, mapping, {"reg": "R3"})])
    result = compile_source(src, "python", llm)

    assert result.success and result.verification.status == "passed"
    assert result.assembly is not None and "BLT R1, R2, 3" in result.assembly
    assert result.optimized is False
    assert len(llm.calls) == 1  # the scheduler is never called for branches
    assert any("Reordering skipped" in w for w in result.warnings)


@needs_gcc
def test_c_if_else_is_verified_too():
    src = "int f(int a, int b) { if (a < b) { return b; } return a; }"
    mapping = {"a": {"reg": "R1"}, "b": {"reg": "R2"}}
    llm = FakeLLM([answer(IF_ASM, mapping, {"reg": "R3"})])
    result = compile_source(src, "c", llm)
    assert result.success and result.verification.status == "passed"


WHILE_ASM = (
    "ADDI R2, R0, 0\n"
    "ADDI R3, R0, 4\n"
    "loop: BGE R2, R3, done\n"
    "ADD R1, R1, R2\n"
    "ADDI R2, R2, 1\n"
    "BEQ R0, R0, loop\n"
    "done: ADD R4, R1, R0"
)


def test_while_loop_is_translated_to_branches():
    src = (
        "def f(a):\n"
        "    n = 0\n"
        "    while n < 4:\n"
        "        a = a + n\n"
        "        n = n + 1\n"
        "    return a"
    )
    llm = FakeLLM([answer(WHILE_ASM, {"a": {"reg": "R1"}}, {"reg": "R4"})])
    result = compile_source(src, "python", llm)

    assert result.success and result.verification.status == "passed"
    assert result.optimized is False
    assert any("Reordering skipped" in w for w in result.warnings)


def test_directives_in_generated_assembly_are_sent_back():
    src = "def f(a):\n    return a + 1"
    with_data = ".data\nk: .word 1\n.text\nADDI R3, R1, 1"
    mapping = {"a": {"reg": "R1"}}
    llm = FakeLLM([
        answer(with_data, mapping, {"reg": "R3"}),
        answer("ADDI R3, R1, 1", mapping, {"reg": "R3"}),
    ])
    result = compile_source(src, "python", llm)

    assert result.success and result.attempts == 2
    assert ".data" in llm.last_user_message


def test_c_without_a_compiler_is_unverified_not_passed(monkeypatch):
    monkeypatch.setattr(sandbox, "find_c_compiler", lambda: None)
    llm = FakeLLM([sum_answer(), order(SUM_GOOD_ORDER)])
    result = compile_source(SUM_C, "c", llm)

    assert result.success
    assert result.verification.status == "unverified"
    assert "compiler" in result.verification.reason
    assert result.optimized and result.stalls_after == 0  # reordering is still dependency-checked
    assert any("compiler" in w for w in result.warnings)
