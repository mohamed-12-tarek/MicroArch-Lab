# owner: AI
"""Reordering to remove load-use stalls, with a deterministic safety net.

Reordering is only attempted for straight-line programs (no branches), so "can
these two instructions swap?" reduces to data dependences:

* RAW / WAR / WAW on registers (``R0`` never counts: it reads 0 and ignores writes)
* memory: two accesses conflict when at least one is a ``SW`` and they may
  touch the same word (see :func:`_may_alias`; unknown means "may alias")

The LLM only proposes an **order** (a permutation of indexes). It never writes
instructions during this step, so it cannot change their meaning, and
:func:`validate_order` rejects any order that breaks a dependence.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from ..core.instruction import Instruction
from ..core.parser import parse
from .config import MAX_SCHEDULE_ATTEMPTS
from .llm_client import LLMClient
from .prompts import SCHEDULER_SYSTEM, extract_json


def _reads(instr: Instruction) -> List[str]:
    return [r for r in instr.source_registers() if r != "R0"]


def _writes(instr: Instruction) -> Optional[str]:
    dest = instr.destination_register()
    return dest if dest and dest != "R0" else None


def _is_mem(instr: Instruction) -> bool:
    return instr.opcode in ("LW", "SW")


def _may_alias(instrs: Sequence[Instruction], i: int, j: int) -> bool:
    a, b = instrs[i], instrs[j]
    if a.rs1 != b.rs1 or a.immediate == b.immediate:
        return True
    base = a.rs1
    if base == "R0":
        return False  # R0 is always 0, so different offsets are different words
    if _writes(a) == base:
        return True  # a changes the base register j will use
    return any(_writes(instrs[k]) == base for k in range(i + 1, j))


def dependency_edges(instrs: Sequence[Instruction]) -> List[Tuple[int, int, str]]:
    """Pairs (i, j), i < j, that must keep their relative order, with the reason."""
    edges: List[Tuple[int, int, str]] = []
    for i in range(len(instrs)):
        wi, ri = _writes(instrs[i]), set(_reads(instrs[i]))
        for j in range(i + 1, len(instrs)):
            wj, rj = _writes(instrs[j]), set(_reads(instrs[j]))
            reason = None
            if wi and wi in rj:
                reason = f"RAW on {wi}"
            elif wj and wj in ri:
                reason = f"WAR on {wj}"
            elif wi and wi == wj:
                reason = f"WAW on {wi}"
            elif (
                _is_mem(instrs[i])
                and _is_mem(instrs[j])
                and "SW" in (instrs[i].opcode, instrs[j].opcode)
                and _may_alias(instrs, i, j)
            ):
                reason = "memory order"
            if reason:
                edges.append((i, j, reason))
    return edges


def validate_order(instrs: Sequence[Instruction], order: Any) -> List[str]:
    """Return a list of problems; empty means ``order`` is a safe permutation."""
    n = len(instrs)
    if not isinstance(order, list) or not all(isinstance(x, int) and not isinstance(x, bool) for x in order):
        return ["`order` must be a list of integers"]
    if sorted(order) != list(range(n)):
        return [f"`order` must be a permutation of 0..{n - 1} using every index exactly once"]
    position = {old: new for new, old in enumerate(order)}
    problems = []
    for i, j, reason in dependency_edges(instrs):
        if position[i] >= position[j]:
            problems.append(f"instruction {i} must stay before {j} ({reason})")
    return problems


def load_use_pairs(instrs: Sequence[Instruction]) -> List[Tuple[int, int, str]]:
    """(load index, consumer index, register) for each adjacent load-use pair."""
    pairs = []
    for k in range(len(instrs) - 1):
        load = instrs[k]
        dest = _writes(load) if load.opcode == "LW" else None
        if dest and dest in _reads(instrs[k + 1]):
            pairs.append((k, k + 1, dest))
    return pairs


def assembly_text(instrs: Sequence[Instruction], order: Optional[Sequence[int]] = None) -> str:
    seq = [instrs[i] for i in (order if order is not None else range(len(instrs)))]
    return "\n".join(i.text for i in seq)


def describe_hazards(
    before: Sequence[Instruction],
    order: Sequence[int],
    forward_count: int,
) -> List[Dict[str, Any]]:
    """Plain-language notes, computed from the program (not written by the LLM)."""
    position = {old: new for new, old in enumerate(order)}
    notes: List[Dict[str, Any]] = []
    for load, use, reg in load_use_pairs(before):
        resolved = position[use] != position[load] + 1
        notes.append(
            {
                "kind": "load-use",
                "register": reg,
                "load": before[load].text,
                "consumer": before[use].text,
                "resolved": resolved,
                "explanation": (
                    f"`{before[use].text}` read {reg} right after `{before[load].text}`, which "
                    "costs one stall cycle. "
                    + (
                        "Independent instructions were moved between them, so the value is "
                        "forwarded without stalling."
                        if resolved
                        else "No valid reordering separated them, so the stall remains."
                    )
                ),
            }
        )
    if forward_count:
        notes.append(
            {
                "kind": "forwarding",
                "register": None,
                "load": None,
                "consumer": None,
                "resolved": True,
                "explanation": (
                    f"{forward_count} other dependent read(s) were served by forwarding "
                    "(MEM→EX or WB→EX) and cost no stall."
                ),
            }
        )
    return notes


@dataclass
class Schedule:
    order: List[int]
    instructions: List[Instruction]


def propose_schedule(
    llm: LLMClient,
    instrs: Sequence[Instruction],
    accept: Callable[[List[Instruction]], Optional[str]],
) -> Tuple[Optional[Schedule], List[str]]:
    """Ask the LLM for an order, up to MAX_SCHEDULE_ATTEMPTS times.

    ``accept(candidate)`` returns a problem string (not better, failed
    verification, ...) or None when the candidate is fine.
    Returns ``(schedule or None, warnings)``.
    """
    listing = "\n".join(f"{i}: {ins.text}" for i, ins in enumerate(instrs))
    pairs = "\n".join(
        f"- instruction {u} reads {reg} loaded by instruction {l}" for l, u, reg in load_use_pairs(instrs)
    )
    edges = dependency_edges(instrs)
    shown = "\n".join(f"- {i} before {j} ({why})" for i, j, why in edges[:300])
    first = (
        f"Program ({len(instrs)} instructions):\n{listing}\n\n"
        f"Load-use stalls to remove:\n{pairs}\n\n"
        f"Ordering constraints (every one must hold):\n{shown or '- none'}\n"
        + ("- (list truncated; the rest is checked automatically)\n" if len(edges) > 300 else "")
        + '\nReply with JSON only: {"order": [..]}'
    )
    messages = [{"role": "user", "content": first}]
    warnings: List[str] = []
    for attempt in range(1, MAX_SCHEDULE_ATTEMPTS + 1):
        reply = llm.complete(SCHEDULER_SYSTEM, messages)
        problem: Optional[str] = None
        try:
            order = extract_json(reply).get("order")
        except ValueError:
            order, problem = None, "The reply was not valid JSON."
        if problem is None:
            issues = validate_order(instrs, order)
            if issues:
                problem = "Invalid order: " + "; ".join(issues[:5])
        if problem is None:
            reparsed = parse(assembly_text(instrs, order))
            if not reparsed.success:  # cannot happen for a permutation, but never trust
                problem = "The reordered program does not parse."
            else:
                problem = accept(reparsed.instructions)
                if problem is None:
                    return Schedule(list(order), reparsed.instructions), warnings
        warnings.append(f"Reordering attempt {attempt} rejected: {problem}")
        messages += [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": f"That order was rejected. {problem}\nReply with corrected JSON only."},
        ]
    return None, warnings
