"""Assembly parser: text -> list of Instruction, or a list of errors.

Owner: M2.  Usage::

    result = parse(code)
    if result.success:
        result.instructions   # List[Instruction]
    else:
        result.errors         # List[ParseError] (line + message), all of them
"""

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .instruction import (
    BRANCH_OPCODES,
    IMMEDIATE_MAX,
    IMMEDIATE_MIN,
    MAX_INSTRUCTIONS,
    R_TYPE_OPCODES,
    REGISTER_COUNT,
    SHIFT_OPCODES,
    SUPPORTED_OPCODES,
    Instruction,
)

# Expected operand count per opcode.
_OPERAND_COUNT = {
    **{op: 3 for op in R_TYPE_OPCODES},
    **{op: 3 for op in BRANCH_OPCODES},
    **{op: 3 for op in SHIFT_OPCODES},
    "ADDI": 3,
    "XORI": 3,
    "LW": 2,
    "SW": 2,
    "NOP": 0,
}

_SHIFT_MIN = 0
_SHIFT_MAX = 31

# ``.word`` values may be written as signed or unsigned 32-bit integers.
_DATA_VALUE_MIN = -(2 ** 31)
_DATA_VALUE_MAX = 2 ** 32 - 1
_DATA_ADDRESS_MAX = 4092
_DATA_WORD_SIZE = 4

_REGISTER_RE = re.compile(r"[Rr](0|[1-9][0-9]*)")
_IMMEDIATE_RE = re.compile(r"([+-]?)(0[xX][0-9a-fA-F]+|[0-9]+)")
_MEMORY_RE = re.compile(r"(.*)\((.*)\)")
_LABEL_RE = re.compile(r"([A-Za-z_]\w*)\s*:\s*(.*)")
_IDENT_RE = re.compile(r"[A-Za-z_]\w*")


@dataclass(frozen=True)
class ParseError:
    """One parse error. ``line`` is 1-based, or None for whole-program errors."""

    line: Optional[int]
    message: str

    def to_dict(self) -> Dict[str, Any]:
        return {"line": self.line, "message": self.message}


@dataclass
class ParseResult:
    success: bool
    instructions: List[Instruction] = field(default_factory=list)
    errors: List[ParseError] = field(default_factory=list)
    # ``.word`` initializations as (byte address, value), in source order.
    data: List[tuple[int, int]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "instructions": [i.to_dict() for i in self.instructions],
            "errors": [e.to_dict() for e in self.errors],
            "data": [
                {"address": address, "value": value}
                for address, value in self.data
            ],
        }


class _LineError(Exception):
    """Internal: a problem found while parsing a single line."""


# --------------------------------------------------------------------------
# Token helpers
# --------------------------------------------------------------------------
def _strip_comment(line: str) -> str:
    """Remove a trailing comment started by '#' or ';'."""
    cut = len(line)
    for marker in ("#", ";"):
        idx = line.find(marker)
        if idx != -1:
            cut = min(cut, idx)
    return line[:cut]


def _parse_register(token: str) -> str:
    match = _REGISTER_RE.fullmatch(token)
    if match is None or int(match.group(1)) >= REGISTER_COUNT:
        raise _LineError(f"Invalid register: {token.upper()}")
    return "R" + match.group(1)


def _parse_immediate(token: str) -> int:
    match = _IMMEDIATE_RE.fullmatch(token)
    if match is None:
        raise _LineError(f"Invalid immediate: {token}")
    sign, body = match.groups()
    try:
        value = int(body, 16) if body[:2] in ("0x", "0X") else int(body)
    except ValueError:  # absurdly long digit strings
        raise _LineError(
            f"Immediate out of range ({IMMEDIATE_MIN}..{IMMEDIATE_MAX}): {token[:20]}"
        )
    if sign == "-":
        value = -value
    if not IMMEDIATE_MIN <= value <= IMMEDIATE_MAX:
        raise _LineError(
            f"Immediate out of range ({IMMEDIATE_MIN}..{IMMEDIATE_MAX}): {token}"
        )
    return value


def _parse_shift_amount(token: str) -> int:
    """Parse a shift amount: an immediate in ``0..31``."""
    try:
        value = _parse_immediate(token)
    except _LineError:
        raise _LineError(
            f"Invalid shift amount: {token} (expected {_SHIFT_MIN}..{_SHIFT_MAX})"
        )
    if not _SHIFT_MIN <= value <= _SHIFT_MAX:
        raise _LineError(
            f"Invalid shift amount: {value} (expected {_SHIFT_MIN}..{_SHIFT_MAX})"
        )
    return value


def _parse_data_value(token: str) -> int:
    """Parse a ``.word`` value as a signed or unsigned 32-bit integer."""
    match = _IMMEDIATE_RE.fullmatch(token)
    if match is None:
        raise _LineError(f"Invalid data value: {token}")
    sign, body = match.groups()
    try:
        value = int(body, 16) if body[:2] in ("0x", "0X") else int(body)
    except ValueError:  # absurdly long digit strings
        raise _LineError(
            f"Data value out of range ({_DATA_VALUE_MIN}..{_DATA_VALUE_MAX}): "
            f"{token[:20]}"
        )
    if sign == "-":
        value = -value
    if not _DATA_VALUE_MIN <= value <= _DATA_VALUE_MAX:
        raise _LineError(
            f"Data value out of range ({_DATA_VALUE_MIN}..{_DATA_VALUE_MAX}): {token}"
        )
    return value


def _parse_memory_operand(token: str, data_labels: Dict[str, int]):
    """Parse ``offset(register)`` -> (immediate, register).

    ``offset`` may be an immediate or the name of a label defined in ``.data``,
    which resolves to that word's byte address.
    """
    match = _MEMORY_RE.fullmatch(token)
    offset = match.group(1).strip() if match else ""
    if match is None or offset == "":
        raise _LineError(
            f"Invalid memory operand: {token} (expected offset(register), e.g. 4(R2))"
        )
    if _IDENT_RE.fullmatch(offset):
        if offset not in data_labels:
            raise _LineError(f"Unknown data label: {offset}")
        immediate = data_labels[offset]
    else:
        immediate = _parse_immediate(offset)
    register = _parse_register(match.group(2).strip())
    return immediate, register


def _parse_branch_target(
    token: str,
    text_labels: Dict[str, int],
    data_labels: Dict[str, int],
    instruction_count: int,
) -> int:
    """Resolve a branch target: a text label or an absolute instruction index.

    The target is *not* PC-relative: ``BEQ R1, R2, 4`` jumps to instruction 4
    (the ``instruction_id`` shown in the timeline).  ``instruction_count`` is a
    valid target too and means "leave the program" (the fetch stage wraps up).
    """
    if _IDENT_RE.fullmatch(token):
        if token in text_labels:
            return text_labels[token]
        if token in data_labels:
            raise _LineError(f"Data label cannot be a branch target: {token}")
        raise _LineError(f"Unknown label: {token}")

    try:
        value = _parse_immediate(token)
    except _LineError:
        raise _LineError(
            f"Invalid branch target: {token} (expected a label or a 0-based instruction index)"
        )

    if not 0 <= value <= instruction_count:
        raise _LineError(
            f"Branch target out of range (0..{instruction_count}): {value}"
        )
    return value


# --------------------------------------------------------------------------
# Line parsing
# --------------------------------------------------------------------------
def _parse_line(
    content: str,
    line_number: int,
    instruction_id: int,
    text_labels: Dict[str, int],
    data_labels: Dict[str, int],
    instruction_count: int,
) -> Instruction:
    """Parse one non-empty, comment-free line. Raises _LineError on problems."""
    parts = content.split(None, 1)
    opcode = parts[0].upper()

    if opcode not in SUPPORTED_OPCODES:
        raise _LineError(f"Unsupported instruction: {opcode}")

    rest = parts[1].strip() if len(parts) > 1 else ""
    operands = [o.strip() for o in rest.split(",")] if rest else []

    expected = _OPERAND_COUNT[opcode]
    if len(operands) != expected:
        raise _LineError(
            f"Invalid operand count for {opcode}: expected {expected}, got {len(operands)}"
        )
    if any(o == "" for o in operands):
        raise _LineError(f"Empty operand in {opcode}")

    common = dict(opcode=opcode, line_number=line_number, raw=content,
                  instruction_id=instruction_id)

    if opcode in R_TYPE_OPCODES:
        return Instruction(
            rd=_parse_register(operands[0]),
            rs1=_parse_register(operands[1]),
            rs2=_parse_register(operands[2]),
            **common,
        )
    if opcode in ("ADDI", "XORI"):
        return Instruction(
            rd=_parse_register(operands[0]),
            rs1=_parse_register(operands[1]),
            immediate=_parse_immediate(operands[2]),
            **common,
        )
    if opcode in SHIFT_OPCODES:
        return Instruction(
            rd=_parse_register(operands[0]),
            rs1=_parse_register(operands[1]),
            immediate=_parse_shift_amount(operands[2]),
            **common,
        )
    if opcode == "LW":
        rd = _parse_register(operands[0])
        immediate, base = _parse_memory_operand(operands[1], data_labels)
        return Instruction(rd=rd, rs1=base, immediate=immediate, **common)
    if opcode == "SW":
        value = _parse_register(operands[0])
        immediate, base = _parse_memory_operand(operands[1], data_labels)
        return Instruction(rs2=value, rs1=base, immediate=immediate, **common)
    if opcode in BRANCH_OPCODES:
        return Instruction(
            rs1=_parse_register(operands[0]),
            rs2=_parse_register(operands[1]),
            immediate=_parse_branch_target(
                operands[2], text_labels, data_labels, instruction_count
            ),
            **common,
        )
    return Instruction(**common)  # NOP


def parse(code: str) -> ParseResult:
    """Parse assembly source text.

    * Comments start with ``#`` or ``;``. Blank lines are ignored.
    * A line may start with one or more labels (``loop:`` or ``loop: ADD ...``);
      a label names the next instruction and does not count as an instruction.
    * ``.text`` (the default) holds instructions, ``.data`` holds ``.word``
      values.  A label in ``.data`` names the address of the next word.
    * Branch targets are labels or absolute, 0-based instruction indexes.
    * Memory offsets may use a ``.data`` label instead of a numeric offset.
    * At most one error is reported per line (the first one found), but errors
      from ALL lines are collected.
    * On any error, ``success`` is False and ``instructions`` is empty.

    Labels are collected in a first pass so a reference may point at a label
    that is defined later in the file (forward branch/label).
    """
    if not isinstance(code, str):
        code = ""
    code = code.lstrip("\ufeff")  # tolerate a UTF-8 BOM

    errors: List[ParseError] = []
    text_labels: Dict[str, int] = {}
    data_labels: Dict[str, int] = {}
    entries: List[tuple[int, str, int]] = []  # (line_number, content, id)
    data: List[tuple[int, int]] = []  # (byte address, value)
    instruction_count = 0
    data_cursor = 0
    section = "text"

    for line_number, line in enumerate(code.splitlines(), start=1):
        content = _strip_comment(line).strip()
        if not content:
            continue

        # Peel off leading labels; the remainder is an instruction or directive.
        while True:
            match = _LABEL_RE.fullmatch(content)
            if match is None:
                break
            name, content = match.group(1), match.group(2).strip()
            if name in text_labels or name in data_labels:
                errors.append(ParseError(line_number, f"Duplicate label: {name}"))
            elif section == "text":
                text_labels[name] = instruction_count
            else:
                data_labels[name] = data_cursor
            if not content:
                break

        if not content:
            continue

        if content.startswith("."):
            parts = content.split(None, 1)
            directive = parts[0].upper()
            rest = parts[1].strip() if len(parts) > 1 else ""
            operands = [o.strip() for o in rest.split(",")] if rest else []

            if directive in (".TEXT", ".DATA"):
                if rest:
                    errors.append(ParseError(
                        line_number, f"Directive {directive} takes no operands"
                    ))
                else:
                    section = "text" if directive == ".TEXT" else "data"
                continue

            if directive != ".WORD":
                errors.append(ParseError(
                    line_number, f"Unsupported directive: {directive}"
                ))
                continue

            if section != "data":
                errors.append(ParseError(
                    line_number, ".word is only allowed in the .data section"
                ))
                continue
            if not operands:
                errors.append(ParseError(
                    line_number,
                    "Invalid operand count for .word: expected at least 1, got 0",
                ))
                continue
            if any(operand == "" for operand in operands):
                errors.append(ParseError(line_number, "Empty .word value"))
                continue

            for operand in operands:
                try:
                    value = _parse_data_value(operand)
                except _LineError as exc:
                    errors.append(ParseError(line_number, str(exc)))
                    break
                if data_cursor > _DATA_ADDRESS_MAX:
                    errors.append(ParseError(
                        line_number,
                        "Data section too large: maximum 1024 words "
                        f"(addresses 0..{_DATA_ADDRESS_MAX})",
                    ))
                    break
                data.append((data_cursor, value))
                data_cursor += _DATA_WORD_SIZE
            continue

        if section != "text":
            errors.append(ParseError(
                line_number, "Instructions are only allowed in the .text section"
            ))
            continue

        entries.append((line_number, content, instruction_count))
        instruction_count += 1
        if instruction_count == MAX_INSTRUCTIONS + 1:
            errors.append(ParseError(
                line_number,
                f"Program too long: maximum {MAX_INSTRUCTIONS} instructions",
            ))

    instructions: List[Instruction] = []
    for line_number, content, instruction_id in entries:
        try:
            instructions.append(
                _parse_line(
                    content,
                    line_number,
                    instruction_id,
                    text_labels,
                    data_labels,
                    instruction_count,
                )
            )
        except _LineError as exc:
            errors.append(ParseError(line_number, str(exc)))

    if not entries and not data and not errors:
        errors.append(ParseError(None, "Program is empty"))

    if errors:
        return ParseResult(success=False, instructions=[], errors=errors)
    return ParseResult(
        success=True,
        instructions=instructions,
        errors=[],
        data=data,
    )
