# owner: M5
# run_simulation (Runner)

"""Runner: executes a parsed program cycle by cycle and records the history.

``run_simulation`` is the single function ``app.api.service`` calls::

    run_simulation(instructions: list[Instruction]) -> SimulationResult

Loop (see ``05_M5.md``)::

    while True:
        state = engine.step(state)
        if engine.is_finished(state):   # the last, empty cycle is NOT recorded
            break
        history.record(state, processor)

Stall placement
---------------
The engine flags ``stall`` on the state *produced by* the step that detected
the Load-Use hazard (the held cycle).  The API contract and the mock fixtures
flag it on the cycle where the hazard first becomes visible (the consumer is
in ID, the ``LW`` is in EX).  The runner therefore moves the marker one
recorded cycle back (:func:`_move_stall_to_previous_cycle`), so the engine and
its tests stay untouched and the output matches ``docs/api-contract.md``.

``total_cycles`` is the number of recorded snapshots.  For straight-line code
with ``N`` instructions it equals ``N + 4 + stalls``; with branches it is
``executed + 4 + stalls + 2 * taken`` (a taken branch flushes IF and ID).  A
program that is still running after ``MAX_CYCLES`` recorded cycles raises a
:class:`SimulationError`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from app.core.errors import MAX_CYCLES, SimulationError
from app.core.processor import Processor
from app.simulator.cycle_engine import CycleEngine
from app.simulator.history import SimulationHistory
from app.simulator.pipeline_state import PipelineState


@dataclass
class SimulationResult:
    """Everything the service needs to build the API response."""

    history: List[Dict[str, Any]] = field(default_factory=list)
    total_cycles: int = 0
    stall_count: int = 0
    forward_count: int = 0
    final_state: Dict[str, Any] = field(
        default_factory=lambda: {"registers": {}, "memory": {}}
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "history": self.history,
            "total_cycles": self.total_cycles,
            "stall_count": self.stall_count,
            "forward_count": self.forward_count,
            "final_state": self.final_state,
        }


def _move_stall_to_previous_cycle(history: SimulationHistory) -> None:
    """Re-attach the stall of the newest snapshot to the one before it.

    Only moves the marker when the previous cycle really holds the stalled
    instruction in ID; otherwise the snapshot is left as the engine reported it.
    """
    if len(history.history) < 2:
        return

    previous, current = history.history[-2], history.history[-1]
    stall = current["stall"]
    if stall is None:
        return

    previous_id = previous["stages"]["ID"]
    if previous_id is None or previous_id["instruction_id"] != stall["instruction_id"]:
        return

    previous["stall"] = stall
    previous_id["stalled"] = True
    current["stall"] = None
    if current["stages"]["ID"] is not None:
        current["stages"]["ID"]["stalled"] = False


def run_simulation(
    instructions: Sequence[Any],
    *,
    max_cycles: int = MAX_CYCLES,
    processor: Optional[Any] = None,
    engine: Optional[Any] = None,
    initial_memory: Optional[Sequence[tuple[int, int]]] = None,
    forwarding: bool = True,
    load_use_stall: bool = True,
) -> SimulationResult:
    """Run ``instructions`` through the 5-stage pipeline.

    Parameters
    ----------
    instructions:
        The parsed program (``Instruction`` objects, ids ``0..N-1``).
    max_cycles:
        Safety limit on recorded cycles (defaults to ``MAX_CYCLES`` = 1000).
    processor / engine:
        Optional injection points used by the tests (e.g. a ``FakeEngine``).
        In production both are created here.
    initial_memory:
        ``(byte address, value)`` pairs from ``.word`` directives.  They are
        written before the first cycle, so the program sees them from cycle 1.
    forwarding:
        When False, MEM/WB -> EX forwarding is disabled and the pipeline
        inserts data-hazard stalls until the producer finishes WB.
    load_use_stall:
        When False, a load-use pair is not stalled (and the load in MEM is not
        forwarded), so EX uses the stale value read in ID.

    Raises
    ------
    SimulationError
        When a component fails (unaligned address, ...) or the program does
        not finish within ``max_cycles`` cycles.
    """
    if processor is None:
        processor = Processor()
    if initial_memory:
        for address, value in initial_memory:
            processor.store(int(address), int(value))
    if engine is None:
        engine = CycleEngine(
            processor,
            list(instructions),
            forwarding=forwarding,
            load_use_stall=load_use_stall,
        )

    history = SimulationHistory()
    state = PipelineState()

    while True:
        state = engine.step(state)

        # The final, completely empty cycle is not part of the timeline.
        if engine.is_finished(state):
            break

        if history.total_cycles() >= max_cycles:
            raise SimulationError(
                f"Simulation did not finish within {max_cycles} cycles"
            )

        history.record(state, processor)
        _move_stall_to_previous_cycle(history)

    cycles = history.get_history()
    final = processor.snapshot()

    return SimulationResult(
        history=cycles,
        total_cycles=len(cycles),
        stall_count=sum(1 for cycle in cycles if cycle["stall"] is not None),
        forward_count=sum(len(cycle["forwards"]) for cycle in cycles),
        final_state={
            "registers": dict(final["registers"]),
            "memory": dict(final["memory"]),
        },
    )
