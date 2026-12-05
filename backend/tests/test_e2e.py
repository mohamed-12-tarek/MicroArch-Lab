# owner: M5
# End-to-end API tests
"""Every program in ``examples/`` through the real HTTP API.

Both entry points are covered (``POST /api/simulate`` and
``POST /api/simulate/upload``) and compared with
``tests/golden/expected_results.json``.
"""

from __future__ import annotations

import pytest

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
SUCCESS_NAMES = [n for n in EXAMPLE_NAMES if not n.startswith("error_")]
ERROR_NAMES = [n for n in EXAMPLE_NAMES if n.startswith("error_")]
STAGES = {"IF", "ID", "EX", "MEM", "WB"}


def _simulate(client, code: str) -> dict:
    response = client.post("/api/simulate", json={"code": code})
    assert response.status_code == 200, response.text
    return response.json()


def _upload(client, name: str, content: bytes) -> dict:
    response = client.post(
        "/api/simulate/upload",
        files={"file": (name, content, "text/plain")},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _non_zero(registers: dict) -> dict:
    return {name: value for name, value in registers.items() if value != 0}


def _check_success(body: dict, expected: dict) -> None:
    assert body["success"] is True
    assert body["engine"] == "real"
    assert body["errors"] == []
    assert body["warnings"] == []
    assert body["total_cycles"] == expected["cycles"]
    assert body["stall_count"] == expected["stalls"]
    assert body["forward_count"] == expected["forwards"]
    assert len(body["history"]) == expected["cycles"]
    assert _non_zero(body["final_state"]["registers"]) == expected["registers"]
    assert body["final_state"]["memory"] == expected["memory"]


def test_health_reports_the_real_engine(client):
    body = client.get("/api/health").json()

    assert body["status"] == "ok"
    assert body["engine"] == "real"


@pytest.mark.parametrize("name", SUCCESS_NAMES)
def test_simulate_example(name, client, example_code, golden_results):
    body = _simulate(client, example_code(name))

    _check_success(body, golden_results[name])


@pytest.mark.parametrize("name", SUCCESS_NAMES)
def test_upload_example(name, client, examples_dir, golden_results):
    content = (examples_dir / name).read_bytes()

    body = _upload(client, name, content)

    _check_success(body, golden_results[name])


@pytest.mark.parametrize("name", SUCCESS_NAMES)
def test_simulate_and_upload_give_identical_results(name, client, example_code, examples_dir):
    via_code = _simulate(client, example_code(name))
    via_file = _upload(client, name, (examples_dir / name).read_bytes())

    assert via_code == via_file


@pytest.mark.parametrize("name", SUCCESS_NAMES)
def test_history_shape_for_every_cycle(name, client, example_code, golden_results):
    body = _simulate(client, example_code(name))
    program_size = len(body["instructions"])
    # branches.asm loops: instructions reach WB once per iteration.
    executed = 18 if name == "branches.asm" else program_size

    for index, cycle in enumerate(body["history"], start=1):
        assert cycle["cycle"] == index
        assert set(cycle["stages"]) == STAGES
        assert isinstance(cycle["forwards"], list)
        assert len(cycle["registers"]) == 32
        assert cycle["registers"]["R0"] == 0
        assert 0 <= cycle["completed"] <= executed
        for event in cycle["forwards"]:
            assert set(event) == {"register", "from_stage", "from_instruction", "to_instruction"}
            assert event["from_stage"] in ("MEM", "WB")
            assert event["register"] != "R0"

    assert body["history"][-1]["completed"] == executed
    if name == "branches.asm":
        # 4 taken branches x 2 flushed cycles.
        assert body["total_cycles"] == executed + 4 + 2 * 4 + body["stall_count"]
    else:
        assert body["total_cycles"] == program_size + 4 + body["stall_count"]


def test_basic_forwards_land_in_cycle_five(client, example_code):
    body = _simulate(client, example_code("basic.asm"))

    forwards = {
        (f["register"], f["from_stage"], f["from_instruction"], f["to_instruction"])
        for f in body["history"][4]["forwards"]
    }
    assert forwards == {("R1", "WB", 0, 2), ("R2", "MEM", 1, 2)}


def test_load_use_stall_details(client, example_code):
    body = _simulate(client, example_code("load_use.asm"))
    stalled = [c for c in body["history"] if c["stall"] is not None]

    assert len(stalled) == 1
    cycle = stalled[0]
    assert cycle["cycle"] == 5
    assert cycle["stall"]["register"] == "R2"
    assert cycle["stall"]["instruction_id"] == 3
    assert cycle["stall"]["reason"] == (
        "Load-use hazard on R2: instruction 2 (LW R2, 0(R0)) is in EX"
    )
    assert cycle["stages"]["ID"]["stalled"] is True
    assert body["history"][6]["forwards"] == [
        {"register": "R2", "from_stage": "WB", "from_instruction": 2, "to_instruction": 3}
    ]


def test_memory_program_writes_memory_in_the_history(client, example_code):
    body = _simulate(client, example_code("memory.asm"))

    assert body["history"][0]["memory"] == {}
    assert body["history"][-1]["memory"] == {"8": 100}


def test_nop_and_r0_example_keeps_r0_zero(client, example_code):
    body = _simulate(client, example_code("nop_and_r0.asm"))

    assert all(cycle["registers"]["R0"] == 0 for cycle in body["history"])


@pytest.mark.parametrize("name", ERROR_NAMES)
def test_error_examples_return_http_200_with_success_false(
    name, client, example_code, golden_results
):
    expected = golden_results[name]["error"]

    body = _simulate(client, example_code(name))

    assert body["success"] is False
    assert body["history"] == []
    assert body["total_cycles"] == 0
    error = body["errors"][0]
    assert error["line"] == expected["line"]
    assert error["type"] == expected["type"]
    assert expected["message"] in error["message"]


@pytest.mark.parametrize("name", ERROR_NAMES)
def test_error_examples_through_upload(name, client, examples_dir, golden_results):
    expected = golden_results[name]["error"]

    body = _upload(client, name, (examples_dir / name).read_bytes())

    assert body["success"] is False
    assert body["errors"][0]["line"] == expected["line"]
    assert body["errors"][0]["type"] == expected["type"]


def test_every_example_is_covered(examples_dir):
    on_disk = {p.name for p in examples_dir.glob("*.asm")}

    assert on_disk == set(EXAMPLE_NAMES)
