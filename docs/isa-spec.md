<!-- owner: M2 -->
# ISA Specification

MicroArch Lab executes a deliberately small, teaching-oriented subset of a
32-bit RISC instruction set. There is **no machine-code encoding**: a program is
plain text, one instruction per line, and the simulator models what the
pipeline *does* (stages, stalls, forwarding) rather than a bit-level ISA.

Every rule below is enforced by the code, not just described:

| Rule | Enforced in |
|---|---|
| text → instructions, every error collected | `app/core/parser.py` (M2) |
| instruction fields, limits | `app/core/instruction.py` (M2) |
| arithmetic, 32-bit wrap | `app/core/alu.py` (M3) |
| register file, `R0` | `app/core/registers.py` (M3) |
| data memory, alignment | `app/core/memory.py` (M3) |
| per-opcode control signals | `app/core/control_unit.py` (M3) |
| stage-by-stage timing | `app/simulator/cycle_engine.py` (M4) |
| load-use stall, forwarding | `app/core/hazard_unit.py` (M5) |

## 1. Architectural state

| Resource | Size | Rules |
|---|---|---|
| Registers | 32 × 32-bit, `R0`–`R31` | `R0` is hard-wired to `0`: writes are ignored and it is never forwarded |
| Data memory | 1024 words, byte addresses `0`–`4092` | word-aligned and sparse; unwritten words read as `0` |
| Arithmetic | 32-bit two's complement | every result wraps to `-2^31 … 2^31-1` |
| Registers / memory at start | all zero | memory contains only the words that were written |

Registers and memory are byte-addressable in the ISA sense but only whole words
are ever accessed, so every address must be a multiple of 4.

## 2. Program format

```text
program   := statement*
statement := opcode operands? comment?
comment   := ('#' | ';') any text
```

| Rule | Detail |
|---|---|
| One instruction per line | blank lines and comment-only lines are ignored (they still count for line numbers) |
| Case | mnemonics and register names are case-insensitive and normalized to upper case: `add r1, r0, 2` ≡ `ADD R1, R0, 2` |
| Separators | operands are separated by commas; whitespace around them is optional |
| Comments | start with `#` or `;` and run to the end of the line |
| Encoding | UTF-8; a leading byte-order mark is tolerated |
| Length | at most **200** statements (`MAX_INSTRUCTIONS`); an empty program is an error |
| Errors | **all** bad lines are reported, at most one error per line |

## 3. Operands

### Registers

```text
R0 … R31          (also accepted as r0 … r31)
```

Formally `[Rr](0|[1-9][0-9]*)` plus a range check, so `R01` and `R32` are both
rejected.

### Immediates

```text
[+|-] decimal         e.g.  10, -4, +7
[+|-] 0x hexadecimal  e.g.  0x1F, -0x10
```

Range: **-32768 … 32767** inclusive, after applying the sign.

### Memory operands

```text
offset(base)          e.g.  0(R0), 4(R2), -4(R5)
```

`offset` is an immediate (same range as above) and `base` is a register. The
offset may not be empty: `(R2)` is rejected.

## 4. Instruction set

| Mnemonic | Form | Operation |
|---|---|---|
| `ADD` | `ADD rd, rs1, rs2` | `rd ← wrap32(rs1 + rs2)` |
| `SUB` | `SUB rd, rs1, rs2` | `rd ← wrap32(rs1 - rs2)` |
| `AND` | `AND rd, rs1, rs2` | `rd ← wrap32(rs1 & rs2)` |
| `OR` | `OR rd, rs1, rs2` | `rd ← wrap32(rs1 \| rs2)` |
| `ADDI` | `ADDI rd, rs1, imm` | `rd ← wrap32(rs1 + imm)` |
| `LW` | `LW rd, imm(rs1)` | `rd ← mem[wrap32(rs1 + imm)]` |
| `SW` | `SW rs2, imm(rs1)` | `mem[wrap32(rs1 + imm)] ← rs2` |
| `NOP` | `NOP` | does nothing, but still occupies the pipeline for five cycles |

`wrap32` keeps the low 32 bits and interprets them as a signed two's-complement
integer, exactly like a 32-bit register.

### Field mapping

The JSON response exposes the decoded fields (`instruction_id`, `opcode`, `rd`,
`rs1`, `rs2`, `immediate`, `line_number`, `raw`, `text`):

| Opcode | `rd` | `rs1` | `rs2` | `immediate` |
|---|---|---|---|---|
| `ADD` `SUB` `AND` `OR` | destination | first source | second source | – |
| `ADDI` | destination | first source | – | addend |
| `LW` | destination | base register | – | offset |
| `SW` | – | base register | value register | offset |
| `NOP` | – | – | – | – |

`SW` and `NOP` write no register (`destination_register()` returns `None`).

## 5. Data memory

* Address = `wrap32(base + offset)`, then validated.
* Valid addresses are **0 … 4092** and must be a multiple of 4.
* An invalid address aborts the simulation with a `simulation` error naming the
  instruction's source line; it is not silently ignored.
* Storage is sparse: a program that never writes memory reports `"memory": {}`,
  and only written words appear in the cycle snapshots.
* `SW` stores the low 32 bits; `LW` sign-extends the stored word.

## 6. Pipeline execution

Every instruction goes through the same five stages, one stage per cycle:

| Stage | What happens |
|---|---|
| **IF** | the next instruction is fetched (program order) |
| **ID** | operands are decoded and source registers are read |
| **EX** | ALU operation, or address calculation for `LW` / `SW` |
| **MEM** | `LW` reads data memory, `SW` writes it |
| **WB** | the result is written back to `rd` (`R0` writes are dropped) |

* An instruction advances **at most one stage per cycle**; at most one
  instruction starts per cycle.
* With `N` instructions and `S` load-use stalls:
  `total_cycles = N + 4 + S`.
* The timeline stops as soon as the pipeline is empty; that trailing empty
  cycle is not reported, so the last snapshot shows the final instruction in
  `WB` with `IF`–`MEM` already empty.

### Hazards and forwarding

* **Only** load-use hazards stall. The stall is detected when `LW` is in `EX`
  and the instruction in `ID` reads that `LW`'s destination. It costs
  **exactly one cycle**: `ID` holds, `IF` freezes, `EX` receives a bubble, and
  the loaded value arrives one cycle later through forwarding.
* Everything else is resolved by forwarding, without stalling: `MEM → EX` has
  priority over `WB → EX`; `R0` is never a forwarding source; `SW`'s value
  register is forwarded like any other source.
* In the response the stall is reported on the cycle where it first becomes
  visible (the `LW` is in `EX`), with `stall.instruction_id`, the register and
  the message.

## 7. Errors

Parse errors are data (`success: false`, `type: "parse"`) and never stop the
parser before all lines are checked:

| Message |
|---|
| `Program is empty` |
| `Program too long: maximum 200 instructions` |
| `Unsupported instruction: MULT` |
| `Invalid operand count for ADD: expected 3, got 2` |
| `Empty operand in ADD` |
| `Invalid register: R32` |
| `Invalid immediate: abc` |
| `Immediate out of range (-32768..32767): 40000` |
| `Invalid memory operand: 4 (expected offset(register), e.g. 4(R2))` |

Simulation errors also answer `success: false` (`type: "simulation"`) with the
source line:

| Message |
|---|
| `Unaligned memory address: 2 (must be a multiple of 4)` |
| `Memory address out of range: 4096 (valid range 0..4092)` |
| `Simulation did not finish within 1000 cycles` |

Transport problems with an upload are real HTTP errors (`type: "request"`):
not a `.asm` file (`400`), larger than 100 KB (`413`), or not valid UTF-8
(`400`). A request body longer than 100 000 characters is rejected by the
schema (`422`).

## 8. Limits

| Limit | Value | Constant |
|---|---|---|
| Instructions per program | 200 | `MAX_INSTRUCTIONS` |
| Immediate range | -32768 … 32767 | `IMMEDIATE_MIN` / `IMMEDIATE_MAX` |
| Data-memory addresses | 0 … 4092, step 4 | `DataMemory._validate_address` |
| Recorded cycles before giving up | 1000 | `MAX_CYCLES` |
| `/api/simulate` body | 100 000 characters | `MAX_SOURCE_CHARS` |
| Uploaded file | 100 KB | `MAX_FILE_SIZE_BYTES` |

## 9. Worked example

`examples/load_use.asm` — four instructions, one load-use stall, 9 cycles:

```text
ADDI R1, R0, 40
SW   R1, 0(R0)
LW   R2, 0(R0)
ADD  R3, R2, R2
```

```text
cycle:   1    2    3    4    5    6    7    8    9
I0      IF   ID   EX   MEM  WB
I1           IF   ID   EX   MEM  WB
I2                IF   ID   EX   MEM  WB
I3                     IF   ID*  ID   EX   MEM  WB
                            ^ C5: I3 waits in ID while I2 is in EX
```

* Cycles 1–4: normal filling of the pipeline; in cycle 4 the `SW` in `EX`
  receives `R1` from the `ADDI` in `MEM`.
* Cycle 5: `LW` is in `EX` and `ADD` (in `ID`) needs `R2` → stall; the marker
  is reported on this cycle.
* Cycle 6: `ADD` holds in `ID` while the bubble passes through `EX`.
* Cycle 7: `ADD` enters `EX` with `R2` forwarded from `WB`.
* Final state: `R1 = R2 = R3 = 40`, `memory = {"0": 40}`.

## 10. Tests that pin this document

| Area | Tests |
|---|---|
| operands, limits, messages | `backend/tests/test_instruction.py`, `test_parser.py` |
| arithmetic / wrap-around | `backend/tests/test_alu.py`, `test_processor.py` |
| `R0`, memory | `backend/tests/test_registers.py`, `test_memory.py` |
| timing, stall placement | `backend/tests/test_cycle_engine.py`, `test_pipeline.py` |
| every example program | `backend/tests/test_golden_programs.py`, `golden/expected_results.json` |

`backend/tests/golden/expected_results.json` is the source of truth for the
expected numbers; the `examples/*.asm` headers repeat them for readability.
