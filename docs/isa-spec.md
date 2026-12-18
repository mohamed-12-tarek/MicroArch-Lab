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
| Registers / memory at start | all zero, then `.word` data is loaded | memory contains only the words that were written (by `.word` or `SW`) |

Registers and memory are byte-addressable in the ISA sense but only whole words
are ever accessed, so every address must be a multiple of 4.

## 2. Program format

```text
program   := statement*
statement := label* opcode operands? comment? | label | directive operands? comment?
label     := identifier ':'
directive := '.text' | '.data' | '.word' value (',' value)*
comment   := ('#' | ';') any text
```

| Rule | Detail |
|---|---|
| One instruction per line | blank lines and comment-only lines are ignored (they still count for line numbers) |
| Case | mnemonics, register names and directives are case-insensitive and normalized to upper case: `add r1, r0, 2` ≡ `ADD R1, R0, 2` |
| Separators | operands are separated by commas; whitespace around them is optional |
| Comments | start with `#` or `;` and run to the end of the line |
| Encoding | UTF-8; a leading byte-order mark is tolerated |
| Labels | `name:` names the next instruction (in `.text`) or the next word (in `.data`); a label may stand alone or share a line (`loop: ADD ...`). Labels are case-sensitive, must be unique across both sections, and do **not** count toward the 200-instruction limit |
| Length | at most **200** instructions (`MAX_INSTRUCTIONS`) in `.text`; an empty program (no instructions and no `.word` data) is an error |
| Errors | **all** bad lines are reported, at most one error per line |

### Directives and sections

| Directive | Allowed in | Meaning |
|---|---|---|
| `.text` | anywhere | select the instruction section (this is the default) |
| `.data` | anywhere | select the data section |
| `.word v1, v2, ...` | `.data` only | store each value in its own 32-bit word, in order |

* `.word` values may be signed or unsigned 32-bit literals, decimal or
  hexadecimal: `-1`, `0xFFFFFFFF`, `42`. The accepted range is
  `-2147483648 .. 4294967295`; a value is stored as its low 32 bits.
* Words are placed at consecutive addresses starting at `0` (`0, 4, 8, ...`),
  so the data section may hold at most **1024** words (addresses `0..4092`).
* A label in `.data` names the **byte address** of the next word and can be
  used as a memory offset: `LW R1, values(R0)`. A label in `.text` names the
  next instruction index and can be used as a branch target, but the two kinds
  are not interchangeable.
* The words are written to memory **before cycle 1**, so every instruction
  sees them, and they appear in the first cycle snapshot.
* Instructions are only allowed in `.text`; `.word` is only allowed in
  `.data`. Both restrictions are parse errors.

```text
.data
first:  .word 10
second: .word 20

.text
LW  R1, first(R0)     # loads 10
LW  R2, second(R0)    # loads 20
ADD R3, R1, R2        # R3 = 30
```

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

`offset` is an immediate (same range as above) or the name of a label defined
in `.data` (which resolves to that word's byte address), and `base` is a
register. The offset may not be empty: `(R2)` is rejected. A text (instruction)
label is not a valid memory offset, and a data label is not a valid branch
target.

### Branch targets

```text
label                 e.g.  loop
instruction index     e.g.  4        (0-based, as shown in the timeline)
instruction_count     e.g.  7        (leaves the program)
```

A branch target is **absolute**, not PC-relative: `BEQ R1, R2, 4` jumps to
instruction 4. A label resolves to the instruction that follows it, so a
forward reference is allowed. The target must be in `0 … instruction_count`;
branching to `instruction_count` means "fall off the end" and is a clean way to
skip trailing code or exit early. A label defined at the end of the file also
resolves to `instruction_count`. A label defined in `.data` cannot be a branch
target.

## 4. Instruction set

| Mnemonic | Form | Operation |
|---|---|---|
| `ADD` | `ADD rd, rs1, rs2` | `rd ← wrap32(rs1 + rs2)` |
| `SUB` | `SUB rd, rs1, rs2` | `rd ← wrap32(rs1 - rs2)` |
| `AND` | `AND rd, rs1, rs2` | `rd ← wrap32(rs1 & rs2)` |
| `OR` | `OR rd, rs1, rs2` | `rd ← wrap32(rs1 \| rs2)` |
| `XOR` | `XOR rd, rs1, rs2` | `rd ← wrap32(rs1 ^ rs2)` |
| `ADDI` | `ADDI rd, rs1, imm` | `rd ← wrap32(rs1 + imm)` |
| `XORI` | `XORI rd, rs1, imm` | `rd ← wrap32(rs1 ^ imm)` |
| `SLL` | `SLL rd, rs1, shamt` | `rd ← wrap32(rs1 << shamt)` |
| `SRL` | `SRL rd, rs1, shamt` | `rd ← (rs1 as unsigned 32-bit) >> shamt` |
| `SRA` | `SRA rd, rs1, shamt` | `rd ← rs1 >> shamt` (arithmetic, sign-extending) |
| `LW` | `LW rd, imm(rs1)` | `rd ← mem[wrap32(rs1 + imm)]` |
| `SW` | `SW rs2, imm(rs1)` | `mem[wrap32(rs1 + imm)] ← rs2` |
| `BEQ` | `BEQ rs1, rs2, target` | branch to `target` if `rs1 == rs2` |
| `BNE` | `BNE rs1, rs2, target` | branch to `target` if `rs1 != rs2` |
| `BLT` | `BLT rs1, rs2, target` | branch to `target` if `rs1 < rs2` (signed) |
| `BGE` | `BGE rs1, rs2, target` | branch to `target` if `rs1 >= rs2` (signed) |
| `NOP` | `NOP` | does nothing, but still occupies the pipeline for five cycles |

`wrap32` keeps the low 32 bits and interprets them as a signed two's-complement
integer, exactly like a 32-bit register. The shift amount `shamt` is an
immediate and must be in **0..31**; it is rejected at parse time otherwise.
`SLL` shifts left and wraps to 32 bits, `SRL` treats `rs1` as unsigned,
`SRA` keeps the sign bit (arithmetic shift).

### Field mapping

The JSON response exposes the decoded fields (`instruction_id`, `opcode`, `rd`,
`rs1`, `rs2`, `immediate`, `line_number`, `raw`, `text`):

| Opcode | `rd` | `rs1` | `rs2` | `immediate` |
|---|---|---|---|---|
| `ADD` `SUB` `AND` `OR` `XOR` | destination | first source | second source | – |
| `ADDI` | destination | first source | – | addend |
| `XORI` | destination | first source | – | immediate |
| `SLL` `SRL` `SRA` | destination | first source | – | shift amount (0..31) |
| `LW` | destination | base register | – | offset |
| `SW` | – | base register | value register | offset |
| `BEQ` `BNE` `BLT` `BGE` | – | first source | second source | target (instruction index) |
| `NOP` | – | – | – | – |

`SW`, `NOP` and all four branches write no register
(`destination_register()` returns `None`). A branch stores its target in
`immediate`; `rd` is `None`.

## 5. Data memory

* Address = `wrap32(base + offset)`, then validated.
* Valid addresses are **0 … 4092** and must be a multiple of 4.
* An invalid address aborts the simulation with a `simulation` error naming the
  instruction's source line; it is not silently ignored.
* Storage is sparse: a program that never writes memory reports `"memory": {}`,
  and only written words appear in the cycle snapshots.
* `.word` values are written before cycle 1, so they count as written words and
  appear in every snapshot. A later `SW` may overwrite them.
* `SW` stores the low 32 bits; `LW` sign-extends the stored word.

## 6. Pipeline execution

Every instruction goes through the same five stages, one stage per cycle:

| Stage | What happens |
|---|---|
| **IF** | the next instruction is fetched from `PC`; a taken branch moves `PC` |
| **ID** | operands are decoded and source registers are read |
| **EX** | ALU operation, address calculation for `LW` / `SW`, or branch comparison |
| **MEM** | `LW` reads data memory, `SW` writes it |
| **WB** | the result is written back to `rd` (`R0` writes are dropped) |

* An instruction advances **at most one stage per cycle**; at most one
  instruction starts per cycle.
* Straight-line code with `N` instructions and `S` load-use stalls:
  `total_cycles = N + 4 + S`.
* With branches: `total_cycles = executed + 4 + S + 2 × T`, where `executed`
  is the number of instructions that actually reach `WB` (it can exceed `N`
  when a backward branch loops) and `T` is the number of **taken** branches.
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

### Control hazards (branches)

* A branch is resolved in **EX**, where its two operands are compared. Until
  then the fetch unit has already fetched the two following instructions.
* When the branch is **not taken**, nothing happens: the next instruction is
  already in `ID` and the pipeline continues normally.
* When the branch is **taken**, the instructions in `ID` and `IF` are wrong.
  Both are squashed (reported as empty stage slots for that cycle) and `PC` is
  set to the branch target, so the target is fetched in the next cycle. This
  costs **exactly two cycles** per taken branch, whatever the distance.
* A branch writes no register and never needs a load-use stall; its operands
  are forwarded from `MEM`/`WB` exactly like ALU operands.
* A loop that never terminates is stopped by the normal 1000-cycle limit.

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
| `Unknown label: nowhere` |
| `Duplicate label: loop` |
| `Invalid branch target: 4x (expected a label or a 0-based instruction index)` |
| `Branch target out of range (0..7): 9` |
| `Invalid shift amount: 32 (expected 0..31)` |
| `Unsupported directive: .ALIGN` |
| `Instructions are only allowed in the .text section` |
| `.word is only allowed in the .data section` |
| `Invalid operand count for .word: expected at least 1, got 0` |
| `Empty .word value` |
| `Invalid data value: abc` |
| `Data value out of range (-2147483648..4294967295): 4294967296` |
| `Data section too large: maximum 1024 words (addresses 0..4092)` |
| `Data label cannot be a branch target: values` |
| `Unknown data label: nope` |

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
| Shift amount | 0 … 31 | `_SHIFT_MIN` / `_SHIFT_MAX` |
| `.word` values | -2147483648 … 4294967295 | `_DATA_VALUE_MIN` / `_DATA_VALUE_MAX` |
| Data section | 1024 words (4096 bytes) | `_DATA_ADDRESS_MAX` |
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

`examples/branches.asm` — a counted loop; 18 instructions executed, 4 taken
branches, 30 cycles:

```text
ADDI R1, R0, 5       # counter
ADDI R2, R0, 0       # sum
loop:
ADD  R2, R2, R1
ADDI R1, R1, -1
BNE  R1, R0, loop    # taken 4 times, not taken on the last pass
ADDI R3, R2, 0
```

* The four times `BNE` falls through the program continues straight into
  `ADDI R3`; each time it is taken, `IF` and `ID` are flushed and the next
  cycle fetches `loop` again.
* 18 executed instructions (6 + 3 × 4) + 4 fill cycles + 2 × 4 flush cycles
  = **30 cycles**; no load-use stalls.
* Final state: `R2 = R3 = 15`, `R1 = 0`.

`examples/directives.asm` — data initialisation via `.word`; 4 instructions,
8 cycles:

```text
.data
first:  .word 10
second: .word 20

.text
LW  R1, first(R0)     # 10
LW  R2, second(R0)    # 20
NOP
ADD R3, R1, R2        # 30
```

* Before cycle 1 memory holds `{0: 10, 4: 20}`; the two data labels resolve to
  `0` and `4`.
* The `NOP` separates the second `LW` from `ADD`, so there is no load-use
  stall; the first `LW`'s value is forwarded to the second `LW`'s address
  calculation (one forward).
* Straight-line timing: `4 + 4 + 0 = 8` cycles.
* Final state: `R1 = 10`, `R2 = 20`, `R3 = 30`,
  `memory = {"0": 10, "4": 20}`.

## 10. Tests that pin this document

| Area | Tests |
|---|---|
| operands, limits, messages | `backend/tests/test_instruction.py`, `test_parser.py` |
| arithmetic / wrap-around | `backend/tests/test_alu.py`, `test_processor.py` |
| `R0`, memory | `backend/tests/test_registers.py`, `test_memory.py` |
| timing, stall placement | `backend/tests/test_cycle_engine.py`, `test_pipeline.py` |
| labels, branch targets, branch timing | `backend/tests/test_parser.py`, `test_cycle_engine.py` |
| directives, `.word` initial memory | `backend/tests/test_parser.py`, `test_pipeline.py` |
| `XOR`, `XORI`, shifts | `backend/tests/test_alu.py`, `test_control_unit.py`, `test_cycle_engine.py` |
| every example program | `backend/tests/test_golden_programs.py`, `golden/expected_results.json` |

`backend/tests/golden/expected_results.json` is the source of truth for the
expected numbers; the `examples/*.asm` headers repeat them for readability.
