# owner: AI
"""Dependency analysis: what may and may not be reordered."""

from __future__ import annotations

import pytest

from app.ai.scheduler import dependency_edges, load_use_pairs, validate_order
from app.core.parser import parse


def prog(text: str):
    result = parse(text)
    assert result.success, result.errors
    return result.instructions


def test_independent_instructions_can_swap():
    p = prog("ADDI R1, R0, 1\nADDI R2, R0, 2")
    assert validate_order(p, [1, 0]) == []


@pytest.mark.parametrize("text,why", [
    ("ADDI R1, R0, 1\nADD R2, R1, R1", "RAW"),
    ("ADD R2, R1, R1\nADDI R1, R0, 5", "WAR"),
    ("ADDI R1, R0, 1\nADDI R1, R0, 2", "WAW"),
])
def test_register_hazards_block_swapping(text, why):
    p = prog(text)
    assert validate_order(p, [1, 0]) != []
    assert why in dependency_edges(p)[0][2]


def test_r0_is_never_a_dependency():
    p = prog("ADDI R0, R0, 5\nADD R1, R0, R0")
    assert dependency_edges(p) == []


def test_store_then_load_same_word_keeps_order():
    p = prog("SW R1, 0(R0)\nLW R2, 0(R0)")
    assert validate_order(p, [1, 0]) != []


def test_accesses_to_different_words_from_r0_may_swap():
    p = prog("SW R1, 0(R0)\nLW R2, 4(R0)")
    assert validate_order(p, [1, 0]) == []


def test_unknown_aliasing_between_different_bases_is_conservative():
    p = prog("SW R1, 0(R3)\nLW R2, 0(R4)")
    assert validate_order(p, [1, 0]) != []


def test_same_base_different_offset_blocked_if_base_changes_in_between():
    p = prog("SW R1, 0(R3)\nADDI R3, R3, 4\nLW R2, 4(R3)")
    # 0(R3) and 4(R3) look different, but R3 changes, so they are the same word
    edges = {(i, j) for i, j, _ in dependency_edges(p)}
    assert (0, 2) in edges


def test_two_loads_never_conflict():
    p = prog("LW R1, 0(R0)\nLW R2, 0(R0)")
    assert validate_order(p, [1, 0]) == []


@pytest.mark.parametrize("bad", [[0], [0, 0], [0, 1, 2], "01", [0.0, 1], [True, 0]])
def test_order_must_be_a_permutation(bad):
    p = prog("NOP\nNOP")
    assert validate_order(p, bad) != []


def test_load_use_pairs_match_the_simulators_stall_count():
    from app.core.pipeline import run_simulation

    for text in [
        "LW R1, 0(R0)\nADD R2, R1, R1\nLW R3, 4(R0)\nSW R3, 8(R0)",
        "LW R1, 0(R0)\nNOP\nADD R2, R1, R1",
        "LW R0, 0(R0)\nADD R2, R0, R0",
    ]:
        p = prog(text)
        assert len(load_use_pairs(p)) == run_simulation(p).stall_count, text


# --------------------------------------------------------------------------
# Property test: every order the validator accepts must leave the *same final
# registers and memory* in the real simulator. Random programs mix ALU ops,
# loads and stores over few registers/addresses so that dependences and memory
# aliasing (including a redefined base register) show up constantly.
# --------------------------------------------------------------------------
import random

from app.core.pipeline import run_simulation
from app.core.processor import Processor


def _random_program(rng: random.Random) -> str:
    regs = ["R0", "R1", "R2", "R3", "R4"]
    lines = []
    for _ in range(rng.randint(4, 12)):
        kind = rng.choice(["alu", "alu", "addi", "lw", "lw", "sw", "sw"])
        rd, a, b = rng.choice(regs), rng.choice(regs), rng.choice(regs)
        if kind == "alu":
            lines.append(f"{rng.choice(['ADD', 'SUB', 'AND', 'OR'])} {rd}, {a}, {b}")
        elif kind == "addi":
            # small values keep base registers usable as (aligned) addresses
            lines.append(f"ADDI {rd}, {a}, {rng.choice([0, 4, 8, -4])}")
        elif kind == "lw":
            lines.append(f"LW {rd}, {rng.choice([0, 4, 8])}({rng.choice(['R0', 'R0', 'R1'])})")
        else:
            lines.append(f"SW {b}, {rng.choice([0, 4, 8])}({rng.choice(['R0', 'R0', 'R1'])})")
    return "\n".join(lines)


def _final(instrs, seed):
    rng = random.Random(seed)
    proc = Processor()
    for r in range(1, 5):
        proc.write_reg(f"R{r}", rng.choice([0, 4, 8, 12]))  # valid-looking addresses
    for addr in range(0, 64, 4):
        proc.store(addr, rng.randint(-50, 50))
    result = run_simulation(list(instrs), processor=proc)
    return result.final_state["registers"], result.final_state["memory"]


def test_every_accepted_order_preserves_final_state():
    checked = accepted_nontrivial = 0
    for seed in range(400):
        rng = random.Random(seed)
        text = _random_program(rng)
        original = prog(text)
        try:
            want = _final(original, seed)
        except Exception:  # e.g. a random base register made an address invalid
            continue
        for _ in range(25):
            order = list(range(len(original)))
            rng.shuffle(order)
            if validate_order(original, order) != []:
                continue
            reordered = prog("\n".join(original[i].text for i in order))
            assert _final(reordered, seed) == want, f"seed={seed} order={order}\n{text}"
            checked += 1
            accepted_nontrivial += order != sorted(order)
    assert checked > 500 and accepted_nontrivial > 100  # the test actually exercised reorderings
