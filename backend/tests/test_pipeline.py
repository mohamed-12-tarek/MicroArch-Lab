# owner: M5
# Runner tests
"""Tests for ``app.core.pipeline.run_simulation``.

Two groups:

* **FakeEngine tests** - the loop itself (stop condition, empty last cycle,
  1000-cycle limit, recording order) without depending on M4's engine.
* **Real engine tests** - the runner on real programs: cycle formula
  ``N + 4 + stalls``, result shape, errors and the service integration.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.api import service
from app.core.errors import MAX_CYCLES, SimulationError
from app.core.parser import parse
from app.core.pipeline import SimulationResult, run_simulation
from app.simulator.pipeline_state import PipelineState, StageSlot

STAGES = ("IF", "ID", "EX", "MEM", "WB")


# ---------------------------------------------------------------------------
# Test doubles
# ---------------------------------------------------------------------------
class FakeInstruction:
    def __init__(self, instruction_id: int, text: str = "NOP", opcode: str = "NOP"):
        self.instruction_id = instruction_id
        self.text = text
        self.opcode = opcode


class FakeProcessor:
    """Only provides ``snapshot()`` like the real Processor."""

    def __init__(self):
        self.registers = {f"R{i}": 0 for i in range(32)}
        self.memory = {}
        self.snapshots_taken = 0

    def snapshot(self):
        self.snapshots_taken += 1
        return {"registers": self.registers.copy(), "memory": self.memory.copy()}


class FakeEngine:
    """Replays a script of states; the state after the script is empty/finished.

    ``script`` is a list of PipelineState objects returned by ``step`` in
    order.  Once it is exhausted ``step`` returns an empty finished state.
    With ``endless=True`` every step returns a busy state (never finishes).
    """

    def __init__(self, script=(), endless=False, on_step=None):
        self.script = list(script)
        self.endless = endless
        self.on_step = on_step
        self.step_calls = 0
        self.received_states = []

    def step(self, state):
        self.received_states.append(state)
        self.step_calls += 1
        if self.on_step is not None:
            self.on_step(self.step_calls)
        if self.endless:
            return busy_state(0)
        if self.script:
            return self.script.pop(0)
        return PipelineState(pc=99)

    def is_finished(self, state):
        if self.endless:
            return False
        return state.is_empty() and state.pc == 99


def busy_state(instruction_id: int, text: str = "ADD R1, R1, R1") -> PipelineState:
    return PipelineState(
        IF=StageSlot(instruction=FakeInstruction(instruction_id, text)),
        pc=instruction_id + 1,
    )


def wb_state(instruction_id: int) -> PipelineState:
    return PipelineState(
        WB=StageSlot(instruction=FakeInstruction(instruction_id)),
        pc=instruction_id + 1,
    )


def run_asm(code: str, **kwargs) -> SimulationResult:
    parsed = parse(code)
    assert parsed.success, [error.to_dict() for error in parsed.errors]
    return run_simulation(parsed.instructions, **kwargs)


def reg(result: SimulationResult, name: str) -> int:
    return result.final_state["registers"][name]


# ---------------------------------------------------------------------------
# Loop behaviour (FakeEngine)
# ---------------------------------------------------------------------------
class TestRunnerLoop:
    def test_stops_when_engine_reports_finished(self):
        engine = FakeEngine([busy_state(0), busy_state(1), busy_state(2)])

        result = run_simulation([], engine=engine, processor=FakeProcessor())

        assert result.total_cycles == 3
        assert engine.step_calls == 4  # 3 real cycles + the empty final one

    def test_final_empty_cycle_is_not_recorded(self):
        engine = FakeEngine([busy_state(0), busy_state(1)])

        result = run_simulation([], engine=engine, processor=FakeProcessor())

        assert [cycle["cycle"] for cycle in result.history] == [1, 2]
        assert result.history[-1]["stages"]["IF"]["instruction_id"] == 1

    def test_empty_program_records_nothing(self):
        result = run_simulation([], engine=FakeEngine([]), processor=FakeProcessor())

        assert result.total_cycles == 0
        assert result.history == []
        assert result.stall_count == 0
        assert result.forward_count == 0

    def test_empty_program_with_real_engine(self):
        result = run_simulation([])

        assert result.total_cycles == 0
        assert result.history == []
        assert reg(result, "R1") == 0

    def test_first_step_receives_an_empty_pipeline_state(self):
        engine = FakeEngine([busy_state(0)])

        run_simulation([], engine=engine, processor=FakeProcessor())

        first = engine.received_states[0]
        assert isinstance(first, PipelineState)
        assert first.is_empty()
        assert first.pc == 0

    def test_each_step_receives_the_previous_state(self):
        script = [busy_state(0), busy_state(1), busy_state(2)]
        engine = FakeEngine(list(script))

        run_simulation([], engine=engine, processor=FakeProcessor())

        assert engine.received_states[1] is script[0]
        assert engine.received_states[2] is script[1]
        assert engine.received_states[3] is script[2]

    def test_total_cycles_equals_number_of_recorded_snapshots(self):
        engine = FakeEngine([busy_state(i) for i in range(6)])

        result = run_simulation([], engine=engine, processor=FakeProcessor())

        assert result.total_cycles == len(result.history) == 6

    def test_processor_is_snapshotted_once_per_recorded_cycle(self):
        processor = FakeProcessor()
        engine = FakeEngine([busy_state(0), busy_state(1)])

        run_simulation([], engine=engine, processor=processor)

        # 2 recorded cycles + 1 final snapshot for ``final_state``.
        assert processor.snapshots_taken == 3

    def test_history_records_state_of_processor_at_that_cycle(self):
        processor = FakeProcessor()

        def mutate(call_number):
            processor.registers["R1"] = call_number * 10

        engine = FakeEngine([busy_state(0), busy_state(1)], on_step=mutate)

        result = run_simulation([], engine=engine, processor=processor)

        assert result.history[0]["registers"]["R1"] == 10
        assert result.history[1]["registers"]["R1"] == 20
        # ``final_state`` is read after the last (empty) step, so it reflects
        # the processor as it is when the loop ends.
        assert reg(result, "R1") == processor.registers["R1"]

    def test_stall_and_forward_counts_come_from_the_history(self):
        reason = "Load-use hazard on R2: instruction 0 (LW R2, 0(R0)) is in EX"
        waiting = PipelineState(
            ID=StageSlot(instruction=FakeInstruction(1)), pc=2
        )
        stalled = PipelineState(
            ID=StageSlot(instruction=FakeInstruction(1)),
            pc=2, stall=True, stall_reason=reason,
        )
        forwarded = busy_state(2)
        forwarded.forwards = [
            {"register": "R1", "from_stage": "MEM", "from_instruction": 0, "to_instruction": 2},
            {"register": "R2", "from_stage": "WB", "from_instruction": 1, "to_instruction": 2},
        ]
        engine = FakeEngine([waiting, stalled, forwarded])

        result = run_simulation([], engine=engine, processor=FakeProcessor())

        assert result.stall_count == 1
        assert result.forward_count == 2
        assert result.history[2]["forwards"][0]["register"] == "R1"

    def test_stall_marker_moves_to_the_previous_cycle(self):
        reason = "Load-use hazard on R2: instruction 0 (LW R2, 0(R0)) is in EX"
        waiting = PipelineState(ID=StageSlot(instruction=FakeInstruction(1)), pc=2)
        stalled = PipelineState(
            ID=StageSlot(instruction=FakeInstruction(1)),
            pc=2, stall=True, stall_reason=reason,
        )
        engine = FakeEngine([waiting, stalled])

        result = run_simulation([], engine=engine, processor=FakeProcessor())

        first, second = result.history
        assert first["stall"] == {"instruction_id": 1, "register": "R2", "reason": reason}
        assert first["stages"]["ID"]["stalled"] is True
        assert second["stall"] is None
        assert second["stages"]["ID"]["stalled"] is False

    def test_stall_is_left_alone_when_previous_cycle_does_not_match(self):
        stalled = PipelineState(
            ID=StageSlot(instruction=FakeInstruction(1)),
            pc=2, stall=True, stall_reason="Load-use hazard on R2: x",
        )
        engine = FakeEngine([busy_state(0), stalled])

        result = run_simulation([], engine=engine, processor=FakeProcessor())

        assert result.history[0]["stall"] is None
        assert result.history[1]["stall"] is not None

    def test_completed_counter_counts_instructions_reaching_wb(self):
        engine = FakeEngine([busy_state(0), wb_state(0), wb_state(1)])

        result = run_simulation([], engine=engine, processor=FakeProcessor())

        assert [cycle["completed"] for cycle in result.history] == [0, 1, 2]


# ---------------------------------------------------------------------------
# Cycle limit
# ---------------------------------------------------------------------------
class TestCycleLimit:
    def test_default_limit_is_one_thousand(self):
        assert MAX_CYCLES == 1000

    def test_never_finishing_engine_raises_simulation_error(self):
        engine = FakeEngine(endless=True)

        with pytest.raises(SimulationError) as info:
            run_simulation([], engine=engine, processor=FakeProcessor())

        assert "1000" in str(info.value)
        assert info.value.to_dict()["type"] == "simulation"

    def test_runner_stops_after_the_limit_not_forever(self):
        engine = FakeEngine(endless=True)

        with pytest.raises(SimulationError):
            run_simulation([], engine=engine, processor=FakeProcessor())

        # 1000 recorded cycles + the step that exposed the 1001st busy cycle.
        assert engine.step_calls == MAX_CYCLES + 1

    def test_exactly_max_cycles_is_allowed(self):
        engine = FakeEngine([busy_state(i) for i in range(10)])

        result = run_simulation(
            [], engine=engine, processor=FakeProcessor(), max_cycles=10
        )

        assert result.total_cycles == 10

    def test_one_more_than_max_cycles_raises(self):
        engine = FakeEngine([busy_state(i) for i in range(11)])

        with pytest.raises(SimulationError) as info:
            run_simulation([], engine=engine, processor=FakeProcessor(), max_cycles=10)

        assert "10 cycles" in str(info.value)

    def test_limit_message_is_fixed(self):
        with pytest.raises(SimulationError) as info:
            run_simulation(
                [], engine=FakeEngine(endless=True), processor=FakeProcessor(), max_cycles=5
            )

        assert str(info.value) == "Simulation did not finish within 5 cycles"


# ---------------------------------------------------------------------------
# Real engine: cycle counts and results
# ---------------------------------------------------------------------------
class TestRealPrograms:
    def test_single_instruction_takes_five_cycles(self):
        result = run_asm("ADDI R1, R0, 9")

        assert result.total_cycles == 5
        assert reg(result, "R1") == 9

    def test_independent_instructions_have_no_stall_no_forward(self):
        result = run_asm(
            "ADDI R1, R0, 1\nADDI R2, R0, 2\nADDI R3, R0, 3\nADDI R4, R0, 4\nADDI R5, R0, 5"
        )

        assert result.total_cycles == 9
        assert result.stall_count == 0
        assert result.forward_count == 0
        assert [reg(result, f"R{i}") for i in range(1, 6)] == [1, 2, 3, 4, 5]

    def test_dependent_chain_is_solved_by_forwarding_without_stall(self):
        result = run_asm("ADDI R1, R0, 10\nADDI R2, R0, 20\nADD R3, R1, R2")

        assert result.total_cycles == 7
        assert result.stall_count == 0
        assert result.forward_count == 2
        assert reg(result, "R3") == 30

    def test_load_use_costs_exactly_one_stall(self):
        result = run_asm(
            "ADDI R1, R0, 40\nSW R1, 0(R0)\nLW R2, 0(R0)\nADD R3, R2, R0"
        )

        assert result.total_cycles == 4 + 4 + 1
        assert result.stall_count == 1
        assert reg(result, "R3") == 40

    def test_load_use_stall_cycle_details(self):
        result = run_asm(
            "ADDI R1, R0, 40\nSW R1, 0(R0)\nLW R2, 0(R0)\nADD R3, R2, R0"
        )

        stalled_cycles = [c for c in result.history if c["stall"] is not None]
        assert len(stalled_cycles) == 1
        stall_cycle = stalled_cycles[0]
        # Cycle 5 (api-contract): the consumer (I3) is in ID flagged as stalled,
        # while the LW (I2) is still in EX.
        assert stall_cycle["cycle"] == 5
        assert stall_cycle["stages"]["EX"]["instruction_id"] == 2
        assert stall_cycle["stall"] == {
            "instruction_id": 3,
            "register": "R2",
            "reason": "Load-use hazard on R2: instruction 2 (LW R2, 0(R0)) is in EX",
        }
        assert stall_cycle["stages"]["ID"]["stalled"] is True
        assert stall_cycle["stages"]["ID"]["instruction_id"] == 3

    def test_cycle_after_the_stall_has_the_bubble_and_no_marker(self):
        result = run_asm(
            "ADDI R1, R0, 40\nSW R1, 0(R0)\nLW R2, 0(R0)\nADD R3, R2, R0"
        )

        after = result.history[5]  # cycle 6
        assert after["stall"] is None
        assert after["stages"]["EX"] is None  # the bubble
        assert after["stages"]["ID"] == {
            "instruction_id": 3, "text": "ADD R3, R2, R0", "stalled": False
        }
        assert after["stages"]["MEM"]["instruction_id"] == 2

    def test_load_with_gap_instruction_does_not_stall(self):
        result = run_asm(
            "ADDI R1, R0, 5\nSW R1, 0(R0)\nLW R2, 0(R0)\nNOP\nADD R3, R2, R0"
        )

        assert result.stall_count == 0
        assert result.total_cycles == 5 + 4
        assert reg(result, "R3") == 5

    @pytest.mark.parametrize("stalls_program, expected_stalls", [
        ("LW R1, 0(R0)\nADD R2, R1, R0", 1),
        ("LW R1, 0(R0)\nADD R2, R1, R1", 1),
        ("LW R1, 0(R0)\nLW R2, 0(R0)\nADD R3, R1, R2", 1),
        ("LW R1, 0(R0)\nADD R2, R1, R0\nLW R3, 0(R0)\nADD R4, R3, R0", 2),
    ])
    def test_cycles_follow_n_plus_4_plus_stalls(self, stalls_program, expected_stalls):
        n = len(stalls_program.splitlines())

        result = run_asm(stalls_program)

        assert result.stall_count == expected_stalls
        assert result.total_cycles == n + 4 + expected_stalls

    def test_forwarding_chain(self):
        result = run_asm(
            "ADDI R1, R0, 1\nADD R2, R1, R1\nADD R3, R2, R2\nADD R4, R3, R3"
        )

        assert result.total_cycles == 8
        assert result.stall_count == 0
        assert result.forward_count == 3
        assert [reg(result, f"R{i}") for i in range(1, 5)] == [1, 2, 4, 8]

    def test_memory_program(self):
        result = run_asm(
            "ADDI R1, R0, 100\nADDI R2, R0, 8\nSW R1, 0(R2)\nLW R3, 0(R2)"
        )

        assert result.total_cycles == 8
        assert result.stall_count == 0
        assert reg(result, "R3") == 100
        assert result.final_state["memory"] == {8: 100}

    def test_nop_and_r0_are_never_changed(self):
        result = run_asm("ADDI R0, R0, 5\nADD R1, R0, R0\nNOP\nADDI R2, R0, 7")

        assert result.total_cycles == 8
        assert reg(result, "R0") == 0
        assert reg(result, "R1") == 0
        assert reg(result, "R2") == 7
        assert result.forward_count == 0

    def test_arithmetic_program(self):
        result = run_asm(
            "ADDI R1, R0, 12\nADDI R2, R0, 10\nADD R3, R1, R2\n"
            "SUB R4, R1, R2\nAND R5, R1, R2\nOR R6, R1, R2"
        )

        assert result.total_cycles == 10
        assert result.stall_count == 0
        assert [reg(result, n) for n in ("R3", "R4", "R5", "R6")] == [22, 2, 8, 14]

    def test_store_value_from_load_stalls(self):
        result = run_asm("ADDI R1, R0, 7\nSW R1, 0(R0)\nLW R2, 0(R0)\nSW R2, 4(R0)")

        assert result.stall_count == 1
        assert result.final_state["memory"] == {0: 7, 4: 7}

    def test_branch_loop_sums_one_to_five(self):
        result = run_asm(
            "ADDI R1, R0, 5\n"
            "ADDI R2, R0, 0\n"
            "loop:\n"
            "ADD R2, R2, R1\n"
            "ADDI R1, R1, -1\n"
            "BNE R1, R0, loop\n"
            "ADDI R3, R2, 0"
        )

        # 18 executed instructions + 4 fill + 4 taken branches x 2 flushed cycles.
        assert result.total_cycles == 30
        assert result.stall_count == 0
        assert reg(result, "R1") == 0
        assert reg(result, "R2") == 15
        assert reg(result, "R3") == 15

    def test_taken_branch_leaves_a_two_cycle_bubble(self):
        result = run_asm(
            "ADDI R1, R0, 0\n"
            "BEQ R1, R0, 3\n"
            "ADDI R2, R0, 99\n"
            "ADDI R3, R0, 7"
        )

        flush_cycle = next(
            cycle for cycle in result.history
            if cycle["stages"]["EX"]
            and cycle["stages"]["EX"]["instruction_id"] == 1
        )
        assert flush_cycle["stages"]["ID"] is None
        assert flush_cycle["stages"]["IF"] is None
        assert reg(result, "R2") == 0
        assert reg(result, "R3") == 7

    def test_infinite_branch_loop_hits_the_cycle_limit(self):
        with pytest.raises(SimulationError) as info:
            run_asm("loop:\nBEQ R1, R0, loop")

        assert "1000" in str(info.value)

    def test_wraps_to_32_bit_signed(self):
        result = run_asm(
            "ADDI R1, R0, 32767\nADD R2, R1, R1\nADD R3, R2, R2\nADD R4, R3, R3\n"
            "ADD R5, R4, R4\nADD R6, R5, R5\nADD R7, R6, R6\nADD R8, R7, R7\n"
            "ADD R9, R8, R8\nADD R10, R9, R9\nADD R11, R10, R10\nADD R12, R11, R11\n"
            "ADD R13, R12, R12\nADD R14, R13, R13\nADD R15, R14, R14\nADD R16, R15, R15\n"
            "ADD R17, R16, R16"
        )

        assert -(2 ** 31) <= reg(result, "R17") < 2 ** 31


# ---------------------------------------------------------------------------
# Result shape and independence
# ---------------------------------------------------------------------------
class TestResultShape:
    @pytest.fixture
    def result(self):
        return run_asm("ADDI R1, R0, 10\nADDI R2, R0, 20\nADD R3, R1, R2")

    def test_returns_simulation_result(self, result):
        assert isinstance(result, SimulationResult)

    def test_to_dict_has_the_documented_fields(self, result):
        data = result.to_dict()

        assert set(data) == {
            "history", "total_cycles", "stall_count", "forward_count", "final_state"
        }
        assert data["total_cycles"] == len(data["history"]) == 7

    def test_every_cycle_has_all_fields(self, result):
        for cycle in result.history:
            assert set(cycle) == {
                "cycle", "stages", "forwards", "registers", "memory", "completed", "stall",
                "branch", "flushed",
            }
            assert tuple(cycle["stages"]) == STAGES

    def test_cycles_are_numbered_from_one(self, result):
        assert [c["cycle"] for c in result.history] == list(range(1, 8))

    def test_every_cycle_has_32_registers_with_r0_zero(self, result):
        for cycle in result.history:
            assert len(cycle["registers"]) == 32
            assert cycle["registers"]["R0"] == 0

    def test_forwards_key_exists_even_when_empty(self, result):
        assert all(isinstance(c["forwards"], list) for c in result.history)
        assert result.history[0]["forwards"] == []

    def test_forward_events_have_the_fixed_shape(self, result):
        events = [f for c in result.history for f in c["forwards"]]

        assert len(events) == 2
        for event in events:
            assert set(event) == {"register", "from_stage", "from_instruction", "to_instruction"}
            assert event["from_stage"] in ("MEM", "WB")
            assert event["register"] != "R0"

    def test_basic_forwards_match_the_api_contract(self, result):
        cycle5 = result.history[4]

        assert cycle5["forwards"] == [
            {"register": "R1", "from_stage": "WB", "from_instruction": 0, "to_instruction": 2},
            {"register": "R2", "from_stage": "MEM", "from_instruction": 1, "to_instruction": 2},
        ]

    def test_completed_grows_to_the_instruction_count(self, result):
        completed = [c["completed"] for c in result.history]

        assert completed == [0, 0, 0, 0, 1, 2, 3]

    def test_stages_hold_instruction_id_text_and_stalled(self, result):
        first_if = result.history[0]["stages"]["IF"]

        assert first_if == {
            "instruction_id": 0, "text": "ADDI R1, R0, 10", "stalled": False
        }
        assert result.history[0]["stages"]["ID"] is None

    def test_pipeline_is_empty_after_last_instruction(self, result):
        last = result.history[-1]["stages"]

        assert last["WB"]["instruction_id"] == 2
        assert all(last[stage] is None for stage in ("IF", "ID", "EX", "MEM"))

    def test_final_state_matches_the_last_cycle(self, result):
        last = result.history[-1]

        assert result.final_state["registers"] == last["registers"]
        assert result.final_state["memory"] == last["memory"]

    def test_history_snapshots_are_independent_of_later_cycles(self, result):
        assert result.history[0]["registers"]["R1"] == 0
        assert result.history[4]["registers"]["R1"] == 10
        assert result.history[-1]["registers"]["R3"] == 30
        assert result.history[3]["registers"]["R3"] == 0

    def test_mutating_the_result_does_not_affect_a_new_run(self, result):
        result.history[0]["registers"]["R1"] = 999
        result.final_state["registers"]["R3"] = -1

        again = run_asm("ADDI R1, R0, 10\nADDI R2, R0, 20\nADD R3, R1, R2")

        assert again.history[0]["registers"]["R1"] == 0
        assert reg(again, "R3") == 30

    def test_runs_are_independent_and_repeatable(self):
        code = "ADDI R1, R0, 3\nSW R1, 0(R0)\nLW R2, 0(R0)\nADD R3, R2, R2"

        first = run_asm(code)
        second = run_asm(code)

        assert first.to_dict() == second.to_dict()

    def test_memory_is_empty_until_a_store(self):
        result = run_asm("ADDI R1, R0, 3\nSW R1, 0(R0)\nNOP\nNOP")

        memories = [c["memory"] for c in result.history]
        assert memories[0] == {}
        assert memories[-1] == {0: 3}

    def test_input_instructions_are_not_modified(self):
        parsed = parse("ADDI R1, R0, 1\nADD R2, R1, R1")
        before = [i.to_dict() for i in parsed.instructions]

        run_simulation(parsed.instructions)

        assert [i.to_dict() for i in parsed.instructions] == before


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------
class TestErrors:
    def test_unaligned_load_raises_simulation_error_with_line(self):
        with pytest.raises(SimulationError) as info:
            run_asm("ADDI R1, R0, 2\nLW R2, 0(R1)")

        assert info.value.line == 2
        assert "Unaligned memory address" in str(info.value)
        assert info.value.to_dict()["type"] == "simulation"

    def test_unaligned_store_raises_simulation_error(self):
        with pytest.raises(SimulationError) as info:
            run_asm("ADDI R1, R0, 1\nSW R1, 2(R0)")

        assert info.value.line == 2

    def test_out_of_range_address_raises(self):
        with pytest.raises(SimulationError) as info:
            run_asm("ADDI R1, R0, 4096\nLW R2, 0(R1)")

        assert "out of range" in str(info.value)

    def test_negative_address_raises(self):
        with pytest.raises(SimulationError):
            run_asm("ADDI R1, R0, -4\nSW R1, 0(R1)")

    def test_only_simulation_errors_escape(self):
        programs = [
            "ADDI R1, R0, 2\nLW R2, 0(R1)",
            "ADDI R1, R0, 4096\nSW R1, 0(R1)",
        ]
        for code in programs:
            with pytest.raises(SimulationError):
                run_asm(code)

    def test_engine_errors_propagate_unchanged(self):
        class BrokenEngine(FakeEngine):
            def step(self, state):
                raise SimulationError("boom", line=7)

        with pytest.raises(SimulationError) as info:
            run_simulation([], engine=BrokenEngine(), processor=FakeProcessor())

        assert info.value.line == 7


# ---------------------------------------------------------------------------
# Service integration (the real runner is wired into the API layer)
# ---------------------------------------------------------------------------
class TestServiceIntegration:
    def test_service_uses_the_real_engine(self):
        assert service.engine_name() == "real"

    def test_basic_program_through_the_service(self):
        response = service.simulate_code(
            "ADDI R1, R0, 10\nADDI R2, R0, 20\nADD R3, R1, R2"
        )

        assert response.success is True
        assert response.engine == "real"
        assert response.total_cycles == 7
        assert response.stall_count == 0
        assert response.forward_count == 2
        assert response.final_state.registers["R3"] == 30
        assert len(response.history) == 7

    def test_load_use_through_the_service(self):
        response = service.simulate_code(
            "ADDI R1, R0, 40\nSW R1, 0(R0)\nLW R2, 0(R0)\nADD R3, R2, R0"
        )

        assert response.total_cycles == 9
        assert response.stall_count == 1
        stalled = [cycle for cycle in response.history if cycle.stall is not None]
        assert len(stalled) == 1
        assert stalled[0].stall.register_name == "R2"
        assert stalled[0].stall.instruction_id == 3
        assert stalled[0].cycle == 5
        assert response.final_state.memory == {"0": 40}

    def test_branch_loop_through_the_service(self):
        response = service.simulate_code(
            "ADDI R1, R0, 5\nADDI R2, R0, 0\n"
            "loop: ADD R2, R2, R1\nADDI R1, R1, -1\nBNE R1, R0, loop\n"
            "ADDI R3, R2, 0"
        )

        assert response.success is True
        assert response.total_cycles == 30
        assert response.final_state.registers["R2"] == 15
        assert response.final_state.registers["R3"] == 15

    def test_directives_initialize_memory_through_the_service(self):
        response = service.simulate_code(
            ".data\n"
            "first: .word 10\n"
            "second: .word 20\n"
            ".text\n"
            "LW R1, first(R0)\n"
            "LW R2, second(R0)\n"
            "NOP\n"
            "ADD R3, R1, R2"
        )

        assert response.success is True
        assert response.total_cycles == 8
        assert response.stall_count == 0
        assert response.forward_count == 1
        assert response.final_state.registers["R3"] == 30
        assert response.final_state.memory == {"0": 10, "4": 20}

    def test_word_values_are_visible_from_the_first_cycle(self):
        response = service.simulate_code(
            ".data\n.word 0xFFFFFFFF\n.text\nLW R1, 0(R0)"
        )

        assert response.success is True
        assert response.final_state.registers["R1"] == -1
        assert response.history[0].memory == {"0": -1}

    def test_xor_and_shifts_through_the_service(self):
        response = service.simulate_code(
            "ADDI R1, R0, 6\n"
            "XORI R2, R1, 3\n"
            "SLL R3, R1, 1\n"
            "SRL R4, R2, 1\n"
            "SRA R5, R3, 2"
        )

        assert response.success is True
        registers = response.final_state.registers
        assert (registers["R1"], registers["R2"], registers["R3"]) == (6, 5, 12)
        assert (registers["R4"], registers["R5"]) == (2, 3)

    def test_simulation_error_becomes_success_false_with_line(self):
        response = service.simulate_code("ADDI R1, R0, 2\nLW R2, 0(R1)")

        assert response.success is False
        assert response.errors[0].line == 2
        assert response.errors[0].type == "simulation"
