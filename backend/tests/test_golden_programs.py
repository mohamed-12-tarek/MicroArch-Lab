# owner: M5
# Golden programs + reference interpreter
"""Golden results for ``examples/*.asm`` and a randomized comparison.

* **Golden:** every example program against ``golden/expected_results.json``
  (cycles, stalls, forwards, non-zero registers, memory, or the error).
  The numbers were worked out by hand from the pipeline rules, not copied
  from the simulator's output.
* **Reference comparison:** 200 seeded random programs run on the pipeline and
  on a tiny one-instruction-at-a-time interpreter.  Final registers and memory
  must be identical, and the cycle / stall / forward counts must match an
  independent timing model.
"""

from __future__ import annotations

import random
from typing import Dict, List, Tuple

import pytest

from app.core.errors import SimulationError
from app.core.parser import parse
from app.core.pipeline import run_simulation

EXAMPLE_NAMES = (
    "basic.asm",
    "independent.asm",
    "arithmetic.asm",
    "branches.asm",
    "directives.asm",
    "memory.asm",
    "load_use.asm",
    "forwarding.asm",
    "nop_and_r0.asm",
    "error_unsupported_opcode.asm",
    "error_memory_alignment.asm",
)
SUCCESS_NAMES = [name for name in EXAMPLE_NAMES if not name.startswith("error_")]
ERROR_NAMES = [name for name in EXAMPLE_NAMES if name.startswith("error_")]


def _non_zero(registers: Dict[str, int]) -> Dict[str, int]:
    return {name: value for name, value in registers.items() if value != 0}


def _string_keys(memory: Dict) -> Dict[str, int]:
    return {str(address): value for address, value in memory.items()}


# ---------------------------------------------------------------------------
# Golden programs
# ---------------------------------------------------------------------------
def test_golden_file_lists_every_example(golden_results, examples_dir):
    on_disk = {path.name for path in examples_dir.glob("*.asm")}

    assert set(golden_results) == set(EXAMPLE_NAMES)
    assert on_disk == set(EXAMPLE_NAMES)


@pytest.mark.parametrize("name", SUCCESS_NAMES)
def test_golden_program_results(name, golden_results, example_code):
    expected = golden_results[name]
    parsed = parse(example_code(name))
    assert parsed.success

    result = run_simulation(parsed.instructions, initial_memory=parsed.data)

    assert result.total_cycles == expected["cycles"]
    assert result.stall_count == expected["stalls"]
    assert result.forward_count == expected["forwards"]
    assert _non_zero(result.final_state["registers"]) == expected["registers"]
    assert _string_keys(result.final_state["memory"]) == expected["memory"]


@pytest.mark.parametrize("name", SUCCESS_NAMES)
def test_golden_cycle_formula(name, golden_results, example_code):
    expected = golden_results[name]
    count = len(parse(example_code(name)).instructions)

    if name == "branches.asm":
        # The loop executes 18 instructions; 4 of its 5 branches are taken and
        # each taken branch flushes IF and ID, so it costs two extra cycles.
        assert expected["cycles"] == 18 + 4 + 2 * 4 + expected["stalls"]
        return

    assert expected["cycles"] == count + 4 + expected["stalls"]


@pytest.mark.parametrize("name", SUCCESS_NAMES)
def test_golden_history_length_and_r0(name, golden_results, example_code):
    parsed = parse(example_code(name))
    result = run_simulation(parsed.instructions, initial_memory=parsed.data)

    assert len(result.history) == golden_results[name]["cycles"]
    for cycle in result.history:
        assert cycle["registers"]["R0"] == 0
        assert len(cycle["registers"]) == 32


def test_load_use_is_the_only_example_with_a_stall(golden_results):
    stalling = [n for n in SUCCESS_NAMES if golden_results[n]["stalls"] > 0]

    assert stalling == ["load_use.asm"]


@pytest.mark.parametrize("name", ERROR_NAMES)
def test_golden_errors(name, golden_results, example_code):
    expected = golden_results[name]["error"]
    parsed = parse(example_code(name))

    if expected["type"] == "parse":
        assert not parsed.success
        error = parsed.errors[0].to_dict()
        assert error["line"] == expected["line"]
        assert expected["message"] in error["message"]
    else:
        assert parsed.success
        with pytest.raises(SimulationError) as info:
            run_simulation(parsed.instructions, initial_memory=parsed.data)
        assert info.value.line == expected["line"]
        assert expected["message"] in str(info.value)


# ---------------------------------------------------------------------------
# Reference interpreter (one instruction at a time, no pipeline)
# ---------------------------------------------------------------------------
def _wrap(value: int) -> int:
    value &= 0xFFFFFFFF
    return value - 0x100000000 if value >= 0x80000000 else value


def reference_run(instructions) -> Tuple[Dict[str, int], Dict[int, int]]:
    """Execute the program sequentially and return (registers, memory)."""
    registers = {f"R{i}": 0 for i in range(32)}
    memory: Dict[int, int] = {}

    for ins in instructions:
        op = ins.opcode
        if op == "NOP":
            continue
        if op == "ADDI":
            result = registers[ins.rs1] + ins.immediate
        elif op in ("ADD", "SUB", "AND", "OR"):
            a, b = registers[ins.rs1], registers[ins.rs2]
            result = {"ADD": a + b, "SUB": a - b, "AND": a & b, "OR": a | b}[op]
        elif op == "LW":
            registers_value = memory.get(registers[ins.rs1] + ins.immediate, 0)
            result = registers_value
        elif op == "SW":
            memory[registers[ins.rs1] + ins.immediate] = _wrap(registers[ins.rs2])
            continue
        else:  # pragma: no cover
            raise AssertionError(op)

        if ins.rd != "R0":
            registers[ins.rd] = _wrap(result)

    return registers, memory


def reference_timing(instructions) -> Tuple[int, int]:
    """Independent timing model -> (stalls, forwards).

    * A stall belongs to instruction ``k`` when ``k - 1`` is a ``LW`` whose
      (non-R0) destination ``k`` reads.
    * EX happens ``ex(j) = j + stalls_up_to(j)`` cycles after instruction 0's;
      a source needs forwarding when its nearest earlier writer is 1 or 2
      EX-cycles away.
    """
    count = len(instructions)
    stall_at = [False] * count
    for k in range(1, count):
        previous = instructions[k - 1]
        if previous.opcode == "LW" and previous.rd != "R0":
            if previous.rd in instructions[k].source_registers():
                stall_at[k] = True

    ex = []
    shift = 0
    for j in range(count):
        shift += 1 if stall_at[j] else 0
        ex.append(j + shift)

    forwards = 0
    for j, consumer in enumerate(instructions):
        for register in consumer.source_registers():
            if register == "R0":
                continue
            for i in range(j - 1, -1, -1):
                if instructions[i].destination_register() == register:
                    if ex[j] - ex[i] <= 2:
                        forwards += 1
                    break

    return sum(stall_at), forwards


# ---------------------------------------------------------------------------
# Random program generator
# ---------------------------------------------------------------------------
POOL = [f"R{i}" for i in range(0, 7)]  # R0 included on purpose
BASE = "R9"  # never written by the random body -> always 8 -> aligned addresses


def random_program(rng: random.Random) -> str:
    lines: List[str] = [f"ADDI {BASE}, R0, 8"]
    length = rng.randint(4, 25)
    while len(lines) < length:
        kind = rng.choice(["alu", "alu", "addi", "lw", "sw", "nop", "load_use"])
        if kind == "alu":
            op = rng.choice(["ADD", "SUB", "AND", "OR"])
            lines.append(f"{op} {rng.choice(POOL)}, {rng.choice(POOL)}, {rng.choice(POOL)}")
        elif kind == "addi":
            lines.append(f"ADDI {rng.choice(POOL)}, {rng.choice(POOL)}, {rng.randint(-200, 200)}")
        elif kind == "lw":
            lines.append(f"LW {rng.choice(POOL)}, {rng.randrange(0, 64, 4)}({BASE})")
        elif kind == "sw":
            lines.append(f"SW {rng.choice(POOL)}, {rng.randrange(0, 64, 4)}({BASE})")
        elif kind == "nop":
            lines.append("NOP")
        else:  # LW immediately followed by an instruction reading its result
            dest = rng.choice(POOL[1:])
            lines.append(f"LW {dest}, {rng.randrange(0, 64, 4)}({BASE})")
            if rng.random() < 0.5:
                lines.append(f"ADD {rng.choice(POOL)}, {dest}, {rng.choice(POOL)}")
            else:
                lines.append(f"SW {dest}, {rng.randrange(0, 64, 4)}({BASE})")
    return "\n".join(lines)


def _programs(count: int = 200, seed: int = 20260528):
    rng = random.Random(seed)
    return [random_program(rng) for _ in range(count)]


PROGRAMS = _programs()


def test_generator_is_deterministic_and_has_200_programs():
    assert len(PROGRAMS) == 200
    assert PROGRAMS == _programs()


def test_generated_programs_contain_load_use_pairs():
    with_pairs = 0
    for code in PROGRAMS:
        instructions = parse(code).instructions
        if reference_timing(instructions)[0] > 0:
            with_pairs += 1

    assert with_pairs > 100


@pytest.mark.parametrize("index", range(len(PROGRAMS)))
def test_pipeline_matches_reference_interpreter(index):
    code = PROGRAMS[index]
    parsed = parse(code)
    assert parsed.success, [e.to_dict() for e in parsed.errors]
    instructions = parsed.instructions

    result = run_simulation(instructions, initial_memory=parsed.data)
    ref_registers, ref_memory = reference_run(instructions)
    ref_stalls, ref_forwards = reference_timing(instructions)

    assert result.final_state["registers"] == ref_registers, code
    assert result.final_state["memory"] == ref_memory, code
    assert result.stall_count == ref_stalls, code
    assert result.forward_count == ref_forwards, code
    assert result.total_cycles == len(instructions) + 4 + ref_stalls, code


def test_reference_interpreter_on_a_known_program():
    instructions = parse(
        "ADDI R1, R0, 5\nSW R1, 4(R0)\nLW R2, 4(R0)\nADD R3, R2, R1\nADDI R0, R0, 9"
    ).instructions

    registers, memory = reference_run(instructions)

    assert registers["R3"] == 10
    assert registers["R0"] == 0
    assert memory == {4: 5}
