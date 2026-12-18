# owner: AI
"""Mapping validation, seeded simulation and comparison with the original code.

The assembly has no notion of "function arguments", so the LLM must say where
each parameter lives (a register, or an address in data memory) and where the
result is. We then:

1. pre-load those locations in a fresh ``Processor`` (the existing
   ``run_simulation(..., processor=...)`` hook, so core is untouched),
2. run the assembly through the real pipeline simulator,
3. compare the return register and every array region with what the original
   program produced in the sandbox.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core.alu import ALU
from ..core.errors import SimulationError
from ..core.instruction import Instruction
from ..core.pipeline import SimulationResult, run_simulation
from ..core.processor import Processor
from .config import MAX_ARRAY_LENGTH
from .sandbox import Case, ReferenceResult
from .support import Signature

import re

_REG = re.compile(r"[Rr]([0-9]|[12][0-9]|3[01])")


@dataclass(frozen=True)
class ArrayLoc:
    address: int
    length: int


@dataclass(frozen=True)
class Mapping:
    scalars: Dict[str, str]  # param -> "R3"
    arrays: Dict[str, ArrayLoc]
    ret: Optional[str]  # "R5" or None


@dataclass
class Outcome:
    passed: bool
    reason: Optional[str]
    cases_checked: int


def parse_mapping(data: Any, sig: Signature) -> Tuple[Optional[Mapping], List[str]]:
    """Validate the LLM's ``params`` / ``return`` description."""
    problems: List[str] = []
    if not isinstance(data, dict):
        return None, ["`params` and `return` are missing from the answer"]
    raw_params = data.get("params")
    if not isinstance(raw_params, dict):
        return None, ["`params` must be an object keyed by parameter name"]

    expected = {p.name for p in sig.params}
    if set(raw_params) != expected:
        problems.append(
            f"`params` must contain exactly {sorted(expected)}, got {sorted(raw_params)}"
        )

    scalars: Dict[str, str] = {}
    arrays: Dict[str, ArrayLoc] = {}
    used_regs: Dict[str, str] = {}
    for p in sig.params:
        loc = raw_params.get(p.name)
        if not isinstance(loc, dict):
            continue
        if p.kind == "scalar":
            reg = loc.get("reg")
            if not (isinstance(reg, str) and _REG.fullmatch(reg)) or reg.upper() == "R0":
                problems.append(f"scalar `{p.name}` needs {{\"reg\": \"R1\"..\"R31\"}}")
                continue
            reg = reg.upper()
            if reg in used_regs:
                problems.append(f"`{p.name}` and `{used_regs[reg]}` share register {reg}")
            used_regs[reg] = p.name
            scalars[p.name] = reg
        else:
            addr, length = loc.get("mem"), loc.get("length")
            if not (isinstance(addr, int) and not isinstance(addr, bool) and isinstance(length, int) and not isinstance(length, bool)):
                problems.append(f"array `{p.name}` needs {{\"mem\": <address>, \"length\": <n>}}")
                continue
            if addr % 4 != 0 or addr < 0:
                problems.append(f"array `{p.name}` address {addr} must be a non-negative multiple of 4")
                continue
            if not 1 <= length <= MAX_ARRAY_LENGTH:
                problems.append(f"array `{p.name}` length must be 1..{MAX_ARRAY_LENGTH}")
                continue
            if addr + 4 * (length - 1) > 4092:
                problems.append(f"array `{p.name}` does not fit in data memory (max address 4092)")
                continue
            if p.length_hint is not None and p.length_hint != length:
                problems.append(f"array `{p.name}` is declared with length {p.length_hint} in the source")
                continue
            arrays[p.name] = ArrayLoc(addr, length)

    spans = sorted((a.address, a.address + 4 * a.length, n) for n, a in arrays.items())
    for (s1, e1, n1), (s2, e2, n2) in zip(spans, spans[1:]):
        if s2 < e1:
            problems.append(f"arrays `{n1}` and `{n2}` overlap in memory")

    ret = data.get("return")
    ret_reg: Optional[str] = None
    if sig.returns_value:
        reg = ret.get("reg") if isinstance(ret, dict) else None
        if not (isinstance(reg, str) and _REG.fullmatch(reg)):
            problems.append("`return` must be {\"reg\": \"Rn\"} because the function returns a value")
        else:
            ret_reg = reg.upper()
    if problems:
        return None, problems
    return Mapping(scalars, arrays, ret_reg), []


def build_cases(sig: Signature, mapping: Mapping) -> List[Case]:
    """Deterministic inputs: zeros, ones, a fixed mix, random small, extremes."""
    rng = random.Random(20240601)
    extremes = [2**30, -(2**30), 2**31 - 1, -(2**31), 1, -1, 0]

    def fill(generator) -> Case:
        scalars = {n: generator() for n in mapping.scalars}
        arrays = {n: [generator() for _ in range(a.length)] for n, a in mapping.arrays.items()}
        return {"scalars": scalars, "arrays": arrays}

    fixed = iter(range(1, 10_000))
    ext = iter(extremes * 200)
    return [
        fill(lambda: 0),
        fill(lambda: 1),
        fill(lambda: (next(fixed) * 7) % 23 - 11),
        fill(lambda: rng.randint(-100, 100)),
        fill(lambda: rng.randint(-100, 100)),
        fill(lambda: rng.randint(-100, 100)),
        fill(lambda: next(ext)),
    ]


def seeded_processor(mapping: Mapping, case: Case) -> Processor:
    proc = Processor()
    for name, reg in mapping.scalars.items():
        proc.write_reg(reg, case["scalars"][name])
    for name, loc in mapping.arrays.items():
        for i, value in enumerate(case["arrays"][name]):
            proc.store(loc.address + 4 * i, value)
    return proc


def simulate(instructions: Sequence[Instruction], mapping: Mapping, case: Case) -> SimulationResult:
    return run_simulation(list(instructions), processor=seeded_processor(mapping, case))


def verify(
    instructions: Sequence[Instruction],
    mapping: Mapping,
    cases: Sequence[Case],
    expected: Sequence[ReferenceResult],
) -> Outcome:
    for index, (case, ref) in enumerate(zip(cases, expected), start=1):
        label = _describe_case(index, case)
        try:
            result = simulate(instructions, mapping, case)
        except SimulationError as exc:
            where = f" (line {exc.line})" if exc.line else ""
            return Outcome(False, f"{label}: the assembly failed in the simulator{where}: {exc}", index - 1)
        regs, memory = result.final_state["registers"], result.final_state["memory"]
        if mapping.ret is not None:
            want = ALU.wrap_32(ref.returned if ref.returned is not None else 0)
            got = regs[mapping.ret]
            if got != want:
                return Outcome(
                    False, f"{label}: the original returns {want} but {mapping.ret} holds {got}", index - 1
                )
        for name, loc in mapping.arrays.items():
            want_arr = [ALU.wrap_32(v) for v in ref.arrays[name]]
            got_arr = [memory.get(loc.address + 4 * i, 0) for i in range(loc.length)]
            if got_arr != want_arr:
                return Outcome(
                    False,
                    f"{label}: array `{name}` should end as {want_arr} but memory holds {got_arr}",
                    index - 1,
                )
    return Outcome(True, None, len(cases))


def _describe_case(index: int, case: Case) -> str:
    parts = [f"{k}={v}" for k, v in case["scalars"].items()]
    parts += [f"{k}={v}" for k, v in case["arrays"].items()]
    return f"Case {index} ({', '.join(parts) or 'no inputs'})"
