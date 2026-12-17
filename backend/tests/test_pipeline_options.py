"""Tests for the pipeline option switches and the cycle explanation data.

Owner: M7.  Covers ``forwarding`` / ``load_use_stall`` on the real engine, plus
the ``branch`` and ``flushed`` fields the explanation panel reads.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.api.service import simulate_code

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def _example(name: str) -> str:
    return (EXAMPLES / name).read_text(encoding="utf-8")


def _nonzero_registers(result) -> dict:
    return {k: v for k, v in result.final_state.registers.items() if v != 0}


# ---------------------------------------------------------------------------
# Forwarding switch
# ---------------------------------------------------------------------------
def test_forwarding_off_adds_stalls_and_keeps_the_results():
    code = _example("basic.asm")
    on = simulate_code(code)
    off = simulate_code(code, forwarding=False)

    assert off.success is True
    assert off.forward_count == 0
    assert off.stall_count == 2
    assert off.total_cycles == 9
    assert off.total_cycles > on.total_cycles
    assert off.final_state.registers == on.final_state.registers
    assert _nonzero_registers(off) == {"R1": 10, "R2": 20, "R3": 30}


def test_forwarding_off_reports_a_data_hazard_reason():
    result = simulate_code(_example("basic.asm"), forwarding=False)
    reasons = [cycle.stall.reason for cycle in result.history if cycle.stall is not None]
    assert len(reasons) == 2
    assert all("forwarding is off" in reason for reason in reasons)


def test_forwarding_off_still_gets_load_use_right():
    on = simulate_code(_example("load_use.asm"))
    off = simulate_code(_example("load_use.asm"), forwarding=False)

    assert off.success is True
    assert off.final_state.registers == on.final_state.registers
    assert _nonzero_registers(off) == {"R1": 40, "R2": 40, "R3": 40}
    assert off.total_cycles == 12
    assert off.stall_count == 4


def test_forwarding_off_still_gets_branches_right():
    on = simulate_code(_example("branches.asm"))
    off = simulate_code(_example("branches.asm"), forwarding=False)

    assert off.success is True
    assert off.final_state.registers == on.final_state.registers
    assert _nonzero_registers(off) == {"R2": 15, "R3": 15}
    assert off.total_cycles > on.total_cycles
    assert off.forward_count == 0


# ---------------------------------------------------------------------------
# Load-use stall switch
# ---------------------------------------------------------------------------
def test_load_use_stall_off_produces_the_stale_value():
    on = simulate_code(_example("load_use.asm"))
    off = simulate_code(_example("load_use.asm"), load_use_stall=False)

    assert off.success is True
    assert off.stall_count == 0
    assert off.total_cycles == on.total_cycles - 1
    assert off.final_state.registers["R2"] == 40
    # Without the stall and without a MEM load forward, EX uses the R2 value
    # read in ID (0) instead of 40.
    assert off.final_state.registers["R3"] == 0


def test_load_use_stall_switch_does_not_change_programs_without_loads():
    code = _example("basic.asm")
    normal = simulate_code(code)
    off = simulate_code(code, load_use_stall=False)
    assert off.total_cycles == normal.total_cycles
    assert off.final_state.registers == normal.final_state.registers


# ---------------------------------------------------------------------------
# Branch and flush metadata for the cycle explanation
# ---------------------------------------------------------------------------
def test_branch_events_and_flushed_instructions_are_recorded():
    result = simulate_code(_example("branches.asm"))

    events = [(cycle.cycle, cycle.branch.taken) for cycle in result.history if cycle.branch]
    assert events == [(7, True), (12, True), (17, True), (22, True), (27, False)]

    first = result.history[6]
    assert first.branch.instruction_id == 4
    assert first.branch.text == "BNE R1, R0, 2"
    assert first.branch.target == 2
    assert [(item.stage, item.instruction_id, item.text) for item in first.flushed] == [
        ("ID", 5, "ADDI R3, R2, 0")
    ]

    last = result.history[26]
    assert last.branch.taken is False
    assert last.flushed == []

    event_cycles = {7, 12, 17, 22, 27}
    for cycle in result.history:
        if cycle.cycle not in event_cycles:
            assert cycle.branch is None
            assert cycle.flushed == []


def test_straight_line_program_has_no_branch_events():
    result = simulate_code(_example("basic.asm"))
    for cycle in result.history:
        assert cycle.branch is None
        assert cycle.flushed == []


def test_directives_program_keeps_branch_fields_absent():
    result = simulate_code(_example("directives.asm"))
    assert result.success is True
    assert all(cycle.branch is None and cycle.flushed == [] for cycle in result.history)
