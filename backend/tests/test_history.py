# owner: M5
# History tests

from types import SimpleNamespace
from app.simulator.pipeline_state import PipelineState, StageSlot
from app.core.instruction import Instruction

from app.simulator.history import SimulationHistory


class MockInstruction:
    def __init__(self, instruction_id, text, opcode="ADD"):
        self.instruction_id = instruction_id
        self.text = text
        self.opcode = opcode


class MockProcessor:
    def __init__(self):
        self.registers = {
            f"R{i}": 0 for i in range(32)
        }
        self.memory = {}

    def snapshot(self):
        return {
            "registers": self.registers,
            "memory": self.memory,
        }


def make_stage(instruction=None, stalled=False):
    return SimpleNamespace(
        instruction=instruction,
        stalled=stalled,
    )


def make_state(
    if_stage=None,
    id_stage=None,
    ex_stage=None,
    mem_stage=None,
    wb_stage=None,
    forwards=None,
):
    return SimpleNamespace(
        if_stage=if_stage,
        id_stage=id_stage,
        ex_stage=ex_stage,
        mem_stage=mem_stage,
        wb_stage=wb_stage,
        forwards=forwards if forwards is not None else [],
    )




def test_record_creates_correct_snapshot_structure():
    history = SimulationHistory()
    processor = MockProcessor()

    instruction = MockInstruction(0, "ADD R1, R2, R3")

    state = make_state(
        if_stage=make_stage(instruction),
        forwards=[],
    )

    snapshot = history.record(state, processor)

    assert snapshot["cycle"] == 1

    assert set(snapshot["stages"].keys()) == {
        "IF", "ID", "EX", "MEM", "WB"
    }

    assert snapshot["stages"]["IF"] == {
        "instruction_id": 0,
        "text": "ADD R1, R2, R3",
        "stalled": False,
    }

    assert snapshot["forwards"] == []
    assert len(snapshot["registers"]) == 32
    assert snapshot["memory"] == {}
    assert snapshot["completed"] == 0



def test_record_captures_all_pipeline_stages_and_stall():
    history = SimulationHistory()
    processor = MockProcessor()

    state = make_state(
        if_stage=make_stage(
            MockInstruction(0, "ADD R1, R2, R3")
        ),
        id_stage=make_stage(
            MockInstruction(1, "SUB R4, R5, R6"),
            stalled=True,
        ),
        ex_stage=make_stage(
            MockInstruction(2, "ADDI R7, R8, 10")
        ),
        mem_stage=make_stage(
            MockInstruction(3, "LW R9, 0(R10)")
        ),
        wb_stage=make_stage(
            MockInstruction(4, "OR R11, R12, R13")
        ),
    )

    snapshot = history.record(state, processor)

    assert snapshot["stages"]["IF"]["instruction_id"] == 0
    assert snapshot["stages"]["ID"]["instruction_id"] == 1
    assert snapshot["stages"]["ID"]["stalled"] is True
    assert snapshot["stages"]["EX"]["instruction_id"] == 2
    assert snapshot["stages"]["MEM"]["instruction_id"] == 3
    assert snapshot["stages"]["WB"]["instruction_id"] == 4

    assert snapshot["completed"] == 1


def test_completed_instruction_count_increases_when_instruction_reaches_wb():
    history = SimulationHistory()
    processor = MockProcessor()

    first_state = make_state(
        wb_stage=make_stage(
            MockInstruction(0, "ADD R1, R2, R3")
        )
    )

    second_state = make_state(
        wb_stage=make_stage(
            MockInstruction(1, "SUB R4, R5, R6")
        )
    )

    third_state = make_state()

    first = history.record(first_state, processor)
    second = history.record(second_state, processor)
    third = history.record(third_state, processor)

    assert first["completed"] == 1
    assert second["completed"] == 2
    assert third["completed"] == 2

    assert history.total_cycles() == 3



def test_record_captures_forwarding_events():
    history = SimulationHistory()
    processor = MockProcessor()

    forwards = [
        {
            "register": "R1",
            "from_stage": "MEM",
            "from_instruction": 0,
            "to_instruction": 2,
        },
        {
            "register": "R2",
            "from_stage": "WB",
            "from_instruction": 1,
            "to_instruction": 2,
        },
    ]

    state = make_state(forwards=forwards)

    snapshot = history.record(state, processor)

    assert snapshot["forwards"] == forwards
    assert isinstance(snapshot["forwards"], list)


def test_forwards_is_always_present_when_empty():
    history = SimulationHistory()
    processor = MockProcessor()

    state = make_state()

    snapshot = history.record(state, processor)

    assert "forwards" in snapshot
    assert snapshot["forwards"] == []
    assert snapshot["stall"] is None



def test_snapshots_are_independent_of_processor_changes():
    history = SimulationHistory()
    processor = MockProcessor()

    processor.registers["R1"] = 10
    processor.memory["8"] = 100

    first_snapshot = history.record(
        make_state(),
        processor,
    )

    # Change the processor after recording cycle 1.
    processor.registers["R1"] = 50
    processor.memory["8"] = 200

    second_snapshot = history.record(
        make_state(),
        processor,
    )

    assert first_snapshot["registers"]["R1"] == 10
    assert first_snapshot["memory"]["8"] == 100

    assert second_snapshot["registers"]["R1"] == 50
    assert second_snapshot["memory"]["8"] == 200


def test_snapshots_are_independent_of_pipeline_changes():
    history = SimulationHistory()
    processor = MockProcessor()

    state = make_state(
        if_stage=make_stage(
            MockInstruction(0, "ADD R1, R2, R3")
        )
    )

    first_snapshot = history.record(state, processor)

    # Change the original pipeline state.
    state.if_stage.instruction.text = "SUB R1, R2, R3"
    state.forwards.append({
        "register": "R1",
        "from_stage": "MEM",
        "from_instruction": 1,
        "to_instruction": 2,
    })

    second_snapshot = history.record(state, processor)

    assert (
        first_snapshot["stages"]["IF"]["text"]
        == "ADD R1, R2, R3"
    )

    assert first_snapshot["forwards"] == []

    assert (
        second_snapshot["stages"]["IF"]["text"]
        == "SUB R1, R2, R3"
    )

    assert len(second_snapshot["forwards"]) == 1



def test_get_history_returns_independent_copy():
    history = SimulationHistory()
    processor = MockProcessor()

    history.record(make_state(), processor)

    returned_history = history.get_history()

    returned_history[0]["registers"]["R1"] = 999
    returned_history[0]["forwards"].append({
        "register": "R1",
        "from_stage": "MEM",
        "from_instruction": 0,
        "to_instruction": 1,
    })

    original_history = history.get_history()

    assert original_history[0]["registers"]["R1"] == 0
    assert original_history[0]["forwards"] == []

def test_record_captures_top_level_stall():
    history = SimulationHistory()
    processor = MockProcessor()

    state = make_state()
    state.stall = {
        "instruction_id": 2,
        "register": "R2",
        "reason": "Load-use hazard on R2",
    }

    snapshot = history.record(state, processor)

    assert snapshot["stall"] == {
        "instruction_id": 2,
        "register": "R2",
        "reason": "Load-use hazard on R2",
    }


# ---------------- Real M4 PipelineState integration ----------------

def test_history_records_real_pipeline_state_stages():
    history = SimulationHistory()
    processor = MockProcessor()

    instruction = Instruction(
        opcode="ADD",
        rd="R3",
        rs1="R1",
        rs2="R2",
        line_number=1,
        raw="ADD R3, R1, R2",
        instruction_id=0,
    )

    state = PipelineState(
        IF=StageSlot(instruction=instruction),
    )

    snapshot = history.record(state, processor)

    assert snapshot["stages"]["IF"] == {
        "instruction_id": 0,
        "text": "ADD R3, R1, R2",
        "stalled": False,
    }

    assert snapshot["stages"]["ID"] is None
    assert snapshot["stages"]["EX"] is None
    assert snapshot["stages"]["MEM"] is None
    assert snapshot["stages"]["WB"] is None


def test_history_counts_instruction_in_real_wb_stage():
    history = SimulationHistory()
    processor = MockProcessor()

    instruction = Instruction(
        opcode="ADD",
        rd="R3",
        rs1="R1",
        rs2="R2",
        line_number=1,
        raw="ADD R3, R1, R2",
        instruction_id=0,
    )

    state = PipelineState(
        WB=StageSlot(instruction=instruction),
    )

    snapshot = history.record(state, processor)

    assert snapshot["completed"] == 1


def test_history_marks_real_id_stage_as_stalled():
    history = SimulationHistory()
    processor = MockProcessor()

    instruction = Instruction(
        opcode="ADD",
        rd="R3",
        rs1="R2",
        rs2="R0",
        line_number=2,
        raw="ADD R3, R2, R0",
        instruction_id=1,
    )

    state = PipelineState(
        ID=StageSlot(instruction=instruction),
        stall=True,
        stall_reason=(
            "Load-use hazard on R2: "
            "instruction 1 is waiting for LW"
        ),
    )

    snapshot = history.record(state, processor)

    assert snapshot["stages"]["ID"] == {
        "instruction_id": 1,
        "text": "ADD R3, R2, R0",
        "stalled": True,
    }

    assert snapshot["stall"] == {
        "instruction_id": 1,
        "register": "R2",
        "reason": (
            "Load-use hazard on R2: "
            "instruction 1 is waiting for LW"
        ),
    }


def test_history_records_real_pipeline_forwarding_events():
    history = SimulationHistory()
    processor = MockProcessor()

    forwards = [{
        "register": "R1",
        "from_stage": "MEM",
        "from_instruction": 0,
        "to_instruction": 1,
    }]

    state = PipelineState(forwards=forwards)

    snapshot = history.record(state, processor)

    assert snapshot["forwards"] == forwards

    # The snapshot must not share the original forwarding list.
    assert snapshot["forwards"] is not state.forwards


def test_history_real_pipeline_snapshot_is_independent():
    history = SimulationHistory()
    processor = MockProcessor()

    instruction = Instruction(
        opcode="ADDI",
        rd="R1",
        rs1="R0",
        immediate=10,
        line_number=1,
        raw="ADDI R1, R0, 10",
        instruction_id=0,
    )

    state = PipelineState(
        IF=StageSlot(instruction=instruction),
    )

    first_snapshot = history.record(state, processor)

    # Mutate processor and pipeline data after recording.
    processor.registers["R1"] = 50
    processor.memory["8"] = 100
    state.forwards.append({
        "register": "R1",
        "from_stage": "MEM",
        "from_instruction": 0,
        "to_instruction": 1,
    })

    second_snapshot = history.record(state, processor)

    assert first_snapshot["registers"]["R1"] == 0
    assert first_snapshot["memory"] == {}
    assert first_snapshot["forwards"] == []

    assert second_snapshot["registers"]["R1"] == 50
    assert second_snapshot["memory"]["8"] == 100
    assert len(second_snapshot["forwards"]) == 1
