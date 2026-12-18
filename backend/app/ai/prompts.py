# owner: AI
"""Prompt construction. The ISA spec and example programs are read from the
repository at request time, so the prompt can never drift from the docs."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

from .support import Signature

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DOCS = _REPO_ROOT / "docs" / "isa-spec.md"
_EXAMPLES = _REPO_ROOT / "examples"

_FALLBACK_ISA = """Instructions: ADD/SUB/AND/OR/XOR rd, rs1, rs2 ; ADDI/XORI rd, rs1, imm (-32768..32767) ;
SLL/SRL/SRA rd, rs1, shamt (0..31) ; LW rd, imm(rs1) ; SW rs2, imm(rs1) ;
BEQ/BNE/BLT/BGE rs1, rs2, target ; NOP. Registers R0..R31 (R0 is always 0). 32-bit wrap-around.
Data memory: word addresses 0..4092, multiples of 4. Labels name an instruction or a data address."""


def _read(path: Path, fallback: str) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return fallback


def _examples_block() -> str:
    if not _EXAMPLES.is_dir():
        return "(examples not available)"
    chunks = []
    for path in sorted(_EXAMPLES.glob("*.asm")):
        if path.name.startswith("error_"):
            continue
        chunks.append(f"### {path.name}\n{path.read_text(encoding='utf-8').strip()}")
    return "\n\n".join(chunks)


def translation_system_prompt() -> str:
    return f"""You are the code generator of a compiler for a tiny teaching ISA. You translate one \
function into assembly for exactly this ISA.

=== ISA SPECIFICATION ===
{_read(_DOCS, _FALLBACK_ISA)}

=== EXAMPLE PROGRAMS (valid assembly) ===
{_examples_block()}

=== RULES ===
1. Use ONLY these mnemonics: ADD SUB AND OR XOR ADDI XORI SLL SRL SRA LW SW BEQ BNE BLT BGE NOP. \
No pseudo-instructions (no MOV, LI, MUL, NEG...). One instruction per line. Labels `name:` are allowed \
(put the label on its own line before the target instruction).
2. `for` loops with constant bounds are unrolled. `while` loops, `if`/`else` and comparisons use labels \
and branches. A branch target is a label or an absolute 0-based instruction index.
3. Comparisons: `a == b` -> BEQ, `a != b` -> BNE, `a < b` -> BLT, `a >= b` -> BGE. For `a > b` use \
BLT with the operands swapped; for `a <= b` use BGE with the operands swapped.
4. Shifts are by a constant 0..31: SLL rd, rs1, shamt (left), SRA rd, rs1, shamt (signed right). \
XOR rd, rs1, rs2 and XORI rd, rs1, imm compute the bitwise xor.
5. Constants: ADDI rd, R0, imm with imm in -32768..32767. Larger values must be built from ADDI, XORI \
and ADD (for example doubling with ADD rd, rd, rd).
6. Copy a register with ADD rd, rs, R0. Negate with SUB rd, R0, rs.
7. R0 is always 0. Use R1..R31 freely. Initialise every register you read that is not a parameter.
8. Data memory is addressed in bytes, multiples of 4, 0..4092. Element i of an array that starts at \
address A lives at A + 4*i. Use LW/SW with base R0 and a constant offset when the index is constant. \
Do NOT emit `.data`, `.text` or `.word` directives: parameters are preloaded and constants are built \
with instructions.
9. Parameters are preloaded for you, you decide where: a scalar parameter goes in a register; an array \
parameter goes at a base address with a length (the length must cover every index the code uses). \
Choose locations that do not collide. Registers holding parameters may be reused as temporaries.
10. At the end, the returned value must be in the return register, and arrays the function modifies \
must hold the final values in memory at their base address.
11. Correctness first. Straight-line programs may be reordered later for speed, so do not try to be \
clever.
12. Do not claim a program is unsupported unless it truly needs multiplication, division, modulo, \
`and`/`or` of conditions, or some other unsupported construct.

=== OUTPUT FORMAT ===
Reply with ONE JSON object and nothing else (no markdown fences):
{{"assembly": "ADDI R2, R1, 1\\nADD R3, R2, R2",
  "params": {{"a": {{"reg": "R1"}}, "arr": {{"mem": 0, "length": 4}}}},
  "return": {{"reg": "R3"}}}}
Use "return": null when the function returns nothing. If the program cannot be expressed:
{{"unsupported": "short reason"}}"""


SCHEDULER_SYSTEM = """You reorder the instructions of a straight-line program (no branches or \
labels) for a 5-stage RISC pipeline (IF ID EX MEM WB) with forwarding. The only stall is a load-use \
stall: an instruction that reads register X placed immediately after `LW X, ...` costs one cycle. \
Remove it by moving independent instructions between the LW and its consumer. You must not change, \
add or remove instructions: you only choose their order.

Reply with ONE JSON object and nothing else: {"order": [..]}
`order` lists the ORIGINAL instruction indexes in their new execution order. It must contain every \
index exactly once and satisfy every ordering constraint you are given."""


def translation_user_message(language: str, source: str, sig: Signature) -> str:
    return (
        f"Language: {language}\n"
        f"Signature: {sig.describe()}\n\n"
        f"Source:\n```\n{source.strip()}\n```\n\n"
        "Return the JSON object described in the system prompt."
    )


def repair_message(problems: List[str]) -> str:
    bullets = "\n".join(f"- {p}" for p in problems)
    return (
        "Your previous answer has problems:\n"
        f"{bullets}\n\n"
        "Fix them and reply with the complete corrected JSON object only."
    )


def extract_json(text: str) -> Dict[str, Any]:
    """Parse a JSON object out of a model reply (tolerates ``` fences and prose)."""
    cleaned = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text.strip(), flags=re.I)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object found")
    data = json.loads(cleaned[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("JSON root must be an object")
    return data
