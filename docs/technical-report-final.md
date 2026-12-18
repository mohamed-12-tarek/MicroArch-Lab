# MicroArch Lab — Technical Report

*As of 2026-12-20 · Computer Organization · Dept. of Computer & Systems Engineering*

## 1. Abstract / Project Definition

**Problem definition.** Computer organization courses teach a classic five-stage RISC pipeline (IF, ID, EX, MEM, WB), but the timing rules stay hidden in static diagrams. A student can draw five boxes on paper and still not see why a load followed by its consumer costs one extra cycle, which stage supplies a forwarded operand, or which two instructions a taken branch discards.

**Proposed solution.** MicroArch Lab is a web-based, cycle-accurate teaching simulator for a small five-stage RISC pipeline. The user writes assembly in a browser editor, loads one of eleven reference programs, or uploads a `.asm` file. A Python backend parses the program, executes it one clock cycle at a time in an immutable cycle engine, and records one snapshot per cycle: the instruction in each stage, every forwarded operand, every stall, all 32 registers, written data memory, branch decisions and flushed instructions. A React frontend renders that record as a pipeline timeline, a "Why this cycle?" explanation, and live register and memory viewers. Two switches turn forwarding and the load-use stall on or off so that the hidden rules become visible in the classroom. An optional AI compiler translates a small Python or C function into assembly for this ISA and verifies the result against the real simulator before it is shown to the user [1].

**Delivered result.** The finished system implements 17 instruction mnemonics, 32 × 32-bit registers, 1024 words of aligned data memory and four HTTP endpoints. It passes 826 backend tests (1 POSIX-only test skipped on Windows), 84 frontend tests, 11 hand-computed golden programs, a comparison of 200 seeded random programs with a sequential interpreter, and a 92% statement coverage measurement. Ten integration defects were found and fixed.

## 2. Motivation

Pipelining is easy to draw as five boxes on a slide, but hard to see in operation [1], [2]. When a program runs, the real questions are about timing: why does a load followed by its consumer cost one extra cycle; did a forwarded value come from MEM or WB; which two instructions does a taken branch flush; and why does the distance to the branch target not change the cost? Static diagrams rarely answer these questions, and full instruction-set simulators often show the final register values without explaining the cycle-by-cycle timing of the pipeline.

The course project asks each team to apply the techniques discussed in class to a real engineering system. MicroArch Lab addresses that goal in a focused way: the processor logic is deterministic, the output is one snapshot per clock cycle, and the interface lets the student step, rewind and replay a program while reading the reason for every cycle. Turning forwarding or the load-use stall off shows the stalls that forwarding normally hides, or why a stale value produces a wrong answer on purpose. This makes the lab useful for self-study, for classroom demonstration and for grading, because every count can be checked by hand against the timing rules.

The project also gives the team practical experience in layered software engineering: a pure Python processor core, a FastAPI service with a single response contract, a React interface that only renders data, a test suite with golden and reference comparisons, and an optional AI compiler that is verified by the simulator instead of being trusted.

## 3. Background and Related Work

**What is known in the literature.** Patterson and Hennessy describe the five-stage RISC pipeline, data hazards, forwarding paths and control hazards in the standard computer organization and design text [1]. Hennessy and Patterson give the wider quantitative treatment of pipeline performance and instruction-level parallelism [2], while Tanenbaum and Austin place the pipeline inside the layered view of computer organization [3]. The teaching model used here follows these texts: one instruction enters per cycle, a load-use pair costs one stall cycle, forwarding from MEM or WB resolves the other data dependencies, and a taken branch resolved in EX costs two flush cycles [1].

**Educational simulators.** Several mature tools support assembly teaching. Ripes is a graphical RISC-V processor simulator and assembly editor with visual datapath and pipeline models; it was presented at the WCAE 2021 workshop and is distributed as an open-source project [4], [8]. MARS is a Java-based MIPS simulator and IDE introduced by Vollmar and Sanderson at SIGCSE 2006 [5]. RARS is its RISC-V successor and provides assembly, simulation and debugging for RV32 and RV64 [6]. Venus is a browser-based RV32IM simulator built for education with single-step, undo and breakpoints [7]. All four are mature, widely used and support larger real ISAs than the small teaching ISA used here.

**Gap addressed by this project.** The comparison below shows that the existing tools focus on assembly programming, a full ISA, or datapath visualization. MicroArch Lab deliberately narrows the scope to one thing: cycle-accurate explanation of a five-stage pipeline. Every cycle is recorded, every stall and forward is attached to the instruction that caused it, the explanation card names the rule that fired, and the hazard switches let the user isolate that rule. It also runs fully in a browser with a one-shape API contract and an optional AI compiler whose output is verified by the same simulator, so an instructor can demonstrate both the rule and its failure mode.

| Tool | ISA | Main focus | Cycle-accurate pipeline view | Hazard controls | Platform |
|---|---|---|---|---|---|
| MicroArch Lab (this project) | Small 17-op RISC | Per-cycle timing, explanation, hazard visibility | Yes: one snapshot per cycle, every stall/forward | Forwarding and load-use switches | Web: React + FastAPI |
| Ripes [4], [8] | RISC-V (RV32/RV64) | Visual processor and datapath models | Yes, including a 5-stage pipeline model | Visual processor configuration | C++/Qt desktop and web build |
| MARS [5] | MIPS | Assembly IDE, execution and debugging | No cycle-level hazard explanation | None | Java desktop GUI |
| RARS [6] | RISC-V (RV32/RV64) | Assembly, simulation, debugging | Basic pipeline visualization | None | Java desktop (JAR) |
| Venus [7] | RISC-V (RV32IM) | Step-by-step assembly debugging | No forwarding/stall timeline | None | Web browser |

**What the literature and tools do not replace.** The references define the timing rules and show that visual simulators improve learning, but none of the compared tools records a per-cycle explanation aimed at a small hand-checkable example set, nor do they verify an AI-generated assembly program against the simulator before showing it. MicroArch Lab does not attempt to replace Ripes, MARS, RARS or Venus; it complements them as a focused lab for the pipeline chapter. Online sources were accessed on December 20, 2026 [4], [6], [7], [8].

## 4. Introduction

Pipelining is easy to draw as five boxes on a slide, but hard to see in
operation [1], [2]. When a program runs, the real questions are about timing: why does a
load followed by its consumer cost one extra cycle; did a forwarded value come
from MEM or WB; which two instructions does a taken branch flush; and why does
the distance to the branch target not change the cost? Static diagrams rarely
answer these questions. MicroArch Lab answers them by recording every cycle and
letting the user step through the record and read an explanation of each cycle.

The project follows the pipeline and hazard model of the standard texts [1], [2], [3].
The project has one clear rule: the Python backend owns all processor logic, and
the browser only renders the data it receives. The core is deterministic, so
the same program always produces the same history, stalls, forwards and final
state. Invalid assembly is a normal result with a clear error list, not a
server failure. The optional AI compiler sits on top of this core and never
changes it.

| Goal | How it is met |
|---|---|
| Correct timing | An immutable cycle engine with exact stall, forwarding and branch rules |
| Visibility | One snapshot per cycle, a timeline table and a "Why this cycle?" card |
| Clear failures | All parse errors collected; simulation errors carry the source line |
| Determinism | No LLM or randomness in the core; same input gives the same output |
| Clean boundaries | One-way dependencies; the UI computes no processor behaviour |
| Safe optional AI | The compiler is additive, key-protected and gated by simulator verification |
| Testability | Pure components, injection hooks for fakes, golden files and CI |

The main figures of the finished project are below.

| Dimension | Value |
|---|---|
| Pipeline stages | 5 — IF, ID, EX, MEM, WB |
| Instruction mnemonics | 17 |
| Registers | 32 × 32-bit, `R0` hard-wired to 0 |
| Data memory | 1024 words, byte addresses 0–4092, step 4 |
| API endpoints | 4 (`/api/health`, `/api/simulate`, `/api/simulate/upload`, `/api/ai/compile`) |
| Reference programs | 11 (9 valid + 2 error programs) |
| Backend tests | 826 passed, 1 skipped (POSIX-only resource-limit test on Windows) |
| Frontend tests | 84 passed in 16 files |
| Golden programs | 11, hand-computed then confirmed by the engine |
| Reference comparison | 200 seeded random programs vs. a sequential interpreter |
| Statement coverage | 92% of 996 statements (75 missed) |
| Defects found and resolved | 10 |
| LLM providers | Gemini, Groq, NVIDIA NIM |
| Production build | `vite build` succeeds |

The project deliberately does not model machine-code encoding, caches, branch
prediction, multi-cycle operations or out-of-order execution. The backend is
stateless: there is no database and there are no user accounts. The AI sandbox
is an isolated process with limits, not a container (see §6).

## 5. System Architecture

**Runtime.** The system is two processes in development: a FastAPI backend on
port `8000` and a Vite dev server on port `5173`. The dev server proxies every
`/api/*` request to the backend, so the browser only ever talks to one URL.

```text
 User (editor / .asm upload)
           │  HTTP: JSON or multipart
           ▼
 React UI (Vite dev server, port 5173)
           │  /api/* proxied to 127.0.0.1:8000
           ▼
 FastAPI (uvicorn, port 8000)
   routes.py ──▶ service.py
                   ├── parse(code)  ──▶ Instruction[] + initial .word data
                   └── run_simulation(instructions, forwarding, load_use_stall)
                         ├── CycleEngine.step(state)      (one clock cycle)
                         │     ├── hazard_unit             stall / forwarding source
                         │     ├── ControlUnit             signals per opcode
                         │     ├── ALU                     → 32-bit wrap
                         │     ├── RegisterFile           R0..R31, R0 constant
                         │     └── DataMemory             aligned sparse words
                         └── SimulationHistory             one snapshot per cycle
                   ▼
            SimulationResponse (JSON)
           │
           ▼
 React UI renders history — no processor arithmetic
```

**Request lifecycle.** A user presses Run (or Ctrl/Cmd + Enter), picks an
example, uploads a `.asm` file, or sends assembly from the AI panel. The API
validates the request with Pydantic and calls `service.simulate_code(code)`,
which calls `parse(code)`. If parsing fails, every bad line is returned in
`errors[]` with `success: false`, HTTP 200 and an empty `history`. Otherwise the
runner repeatedly calls `engine.step(state)`, stops when the pipeline is empty,
and records one snapshot per cycle; the final completely empty cycle is not
recorded. The service normalizes the result into `SimulationResponse` (all 32
registers, `forwards` always present, string memory keys, totals and final
state), and React stores it in `useSimulation`. Stepping in the UI only changes
an index into the returned `history` array.

**Layers and module map.** The code is split into layers with a strict
dependency direction: `routes → service → {parser, runner} → {engine,
components}`. Nothing below `service.py` imports FastAPI, and nothing in
`frontend/` computes cycles, stalls or forwarding.

| Layer | Key files | Responsibility | Rule |
|---|---|---|---|
| HTTP | `app/main.py`, `app/api/routes.py`, `app/ai/routes.py` | Translate HTTP to service calls; CORS; error handler | No business logic |
| Orchestration | `app/api/service.py` | Parse → run → normalize; only module importing parser and runner | Tolerant adapters; no fabricated data |
| Contract | `app/schemas/*.py` | Pydantic request/response models | One shape for success and failure |
| Errors | `app/core/errors.py` | Shared exceptions and limits | Every failure maps to the documented error JSON |
| Parsing | `app/core/instruction.py`, `app/core/parser.py` | Text → `Instruction[]`, initial data, all errors | All bad lines reported |
| Components | `app/core/{alu,registers,memory,control_unit,processor}.py` | Pure processor building blocks | No pipeline knowledge |
| Engine | `app/simulator/{pipeline_state,cycle_engine}.py` | `step(state) → new state`, never mutates input | One stage per cycle, maximum |
| Hazards / runner | `app/core/hazard_unit.py`, `app/simulator/history.py`, `app/core/pipeline.py` | Stall detection, forwarding source, snapshots, run loop | Stall is load-use only |
| AI compiler | `app/ai/*.py` | Pre-check, translation, sandbox reference, verification, reordering | On top of the core; never changes it |
| UI | `frontend/src/**` | Editor, run panel, AI panel, timeline, explanation, viewers | Display only |

```text
.github/workflows/ci.yml       CI: backend pytest + frontend vitest + production build
backend/
  app/
    main.py                    FastAPI app, CORS, error handlers
    api/{routes,service}.py    endpoints + orchestration
    schemas/*.py               Pydantic request/response models
    core/                      errors, instruction, parser, ALU, registers,
                               memory, control unit, processor, hazard unit, runner
    simulator/                 pipeline_state, cycle_engine, history
    ai/                        config, errors, llm_client, prompts, pipeline,
                               routes, sandbox, scheduler, support, verify
  tests/                       one test module per component + golden programs
  tests/ai/                    AI compiler tests (fakes, no real key)
docs/                          architecture, API contract, ISA spec, test plan/report, this report
examples/*.asm                 eleven reference programs
frontend/src/
  pages/Simulator.jsx          page composition
  components/                  10 React components
  hooks/useSimulation.js       state + playback
  services/                    simulationApi.js, aiCompilerApi.js
  utils/                       timeline.js, explain.js, snapshot.js, readFileText.js
  constants/examples.js        the 11 programs mirrored in the editor
  mocks/*.json                 fixtures byte-equal to live API responses
  dev/PipelinePlayground.jsx   mock-data component harness
  styles/                      theme.css, app.css, ai-panel.css
```

**Contracts between layers.** `service.py` accepts a runner result as a
dataclass, dict or Pydantic model with `history` (required) and optional
`total_cycles`, `stall_count`, `forward_count` and `final_state`; each cycle may
be a dict, dataclass or object with `to_dict()`. The hazard unit's
`detect_hazard(id, ex)` returns `(should_stall, message)`, and
`resolve_forwarding(ex, mem, wb)` returns
`{register: {"from_stage": "MEM"|"WB", "from_instruction": id}}`. The runner is
imported defensively: a complete checkout reports `engine: "real"` on
`/api/health`, while a broken checkout reports `"unavailable"` and answers
`success: false` instead of inventing a timeline. `docs/isa-spec.md` defines the
ISA, `docs/api-contract.md` defines the JSON shape, and
`backend/tests/golden/expected_results.json` is the source of truth for expected
numbers.

## 6. Instruction Set and Processor Components

**Program format.** A program is plain text, one instruction per line, with no
machine-code encoding. Blank and comment-only lines are ignored but still count
for line numbers. Mnemonics, register names and directives are case-insensitive
and normalized to upper case. Operands are separated by commas. Comments start
with `#` or `;` and run to the end of the line. Input is UTF-8 and a leading
byte-order mark is tolerated. A label (`name:`) names the next instruction in
`.text` or the next word in `.data`; it may share a line, is case-sensitive, must
be unique across both sections, and does not count toward the 200-instruction
limit. An empty program is an error. All bad lines are reported, at most one
error per line.

**Sections and directives.** `.text` selects the instruction section (the
default), `.data` selects the data section, and `.word v1, v2, ...` is allowed
only in `.data`. Each `.word` value occupies its own 32-bit word, in order, at
consecutive addresses from `0` (`0, 4, 8, ...`). Values may be signed or
unsigned 32-bit literals in decimal or hex (`-2147483648 .. 4294967295`) and are
stored as their low 32 bits, so the data section holds at most 1024 words. A
`.data` label names the byte address of the next word and can be a memory offset
(`LW R1, values(R0)`); a `.text` label names the next instruction index and can
be a branch target. The two kinds are not interchangeable. Data words are
written to memory before cycle 1, so every instruction sees them and they appear
in the first snapshot. Instructions are only allowed in `.text` and `.word` only
in `.data`.

```text
.data
first:  .word 10
second: .word 20

.text
LW  R1, first(R0)     # loads 10
LW  R2, second(R0)    # loads 20
ADD R3, R1, R2        # R3 = 30
```

**Operands and instruction set.** Registers are `R0`–`R31` (also `r0`–`r31`);
`R01` and `R32` are rejected. Immediates are decimal or `0x` hex with an optional
sign, in the range `-32768 … 32767`. A memory operand is `offset(base)`: the
offset is an immediate or a `.data` label, the base is a register, and an empty
offset such as `(R2)` is rejected. A branch target is a label, a 0-based
instruction index, or `instruction_count` (which means "leave the program"); it
is absolute, not PC-relative, and must lie in `0 … instruction_count`.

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
| `BEQ` | `BEQ rs1, rs2, target` | Branch if `rs1 == rs2` |
| `BNE` | `BNE rs1, rs2, target` | Branch if `rs1 != rs2` |
| `BLT` | `BLT rs1, rs2, target` | Branch if `rs1 < rs2` (signed) |
| `BGE` | `BGE rs1, rs2, target` | Branch if `rs1 >= rs2` (signed) |
| `NOP` | `NOP` | Does nothing, but still occupies the pipeline for five cycles |

`wrap32` keeps the low 32 bits and interprets them as a signed two's-complement
integer. `shamt` is an immediate in `0..31` and is rejected at parse time
otherwise. The JSON response exposes the decoded fields (`instruction_id`,
`opcode`, `rd`, `rs1`, `rs2`, `immediate`, `line_number`, `raw`, `text`); `SW`,
`NOP` and all four branches have no `rd`, and a branch stores its target in
`immediate`.

| Limit | Value |
|---|---|
| Instructions per program | 200 (`MAX_INSTRUCTIONS`) |
| Immediate range | -32768 … 32767 |
| Shift amount | 0 … 31 |
| `.word` values | -2147483648 … 4294967295 |
| Data section | 1024 words (4096 bytes) |
| Data-memory addresses | 0 … 4092, step 4 |
| Recorded cycles before giving up | 1000 (`MAX_CYCLES`) |
| `/api/simulate` body | 100 000 characters |
| Uploaded file | 100 KB |

**Processor components.** The core is five pure modules that know nothing about
pipeline stages, cycles or hazards; the engine composes them. The ALU has a
static `wrap_32` (low 32 bits, signed) and `execute(operation, a, b)` for `ADD`,
`SUB`, `AND`, `OR`, `XOR`, `SLL`, `SRL`, `SRA`. `SRL` treats the input as
unsigned, `SRA` keeps the sign, `SLL` shifts left and wraps, and a shift outside
`0..31` raises a clear error. The register file holds 32 registers, all zero at
construction; `R0` ignores writes and is never forwarded; every write wraps to
32 bits and names are case-insensitive. Data memory is a sparse map from aligned
byte address to word: valid addresses are `0 … 4092` in steps of 4, unwritten
words read as `0`, `SW` stores the low 32 bits, `LW` sign-extends, and a bad
address raises `Unaligned memory address: 2 (must be a multiple of 4)` or
`Memory address out of range: 4096 (valid range 0..4092)`.

```python
ALU.wrap_32(2147483647 + 1)   # -2147483648
alu = ALU()
alu.execute("ADD", 10, 20)    # 30
alu.execute("SUB", 10, 20)    # -10
alu.execute("XOR", 12, 10)    # 6
alu.execute("SRA", -8, 1)     # -4
alu.execute("SRL", -1, 1)     # 2147483647
```

The control unit decodes an instruction into a frozen `ControlSignals` object
with `alu_op`, `alu_src`, `reg_write`, `mem_read`, `mem_write`, `mem_to_reg` and
`branch`.

| Instruction group | ALU | Second operand | Reg write | Memory |
|---|---|---|---|---|
| `ADD` `SUB` `AND` `OR` `XOR` | op | register | yes | – |
| `ADDI` `XORI` | ADD / XOR | immediate | yes | – |
| `SLL` `SRL` `SRA` | shift | immediate | yes | – |
| `LW` | ADD | immediate | yes | read |
| `SW` | ADD | immediate | – | write |
| `BEQ` `BNE` `BLT` `BGE` | – | – | – | branch |
| `NOP` | – | – | – | – |

`LW` and `SW` reuse the ALU to compute `base + offset`; `mem_to_reg` separates a
loaded word from an ALU result; branches use their own compare logic in EX and
write no register. The `Processor` façade owns one of each component and exposes
exactly seven methods: `write_reg`, `read_reg`, `alu_execute`, `store`, `load`,
`decode` and `snapshot`. `snapshot()` returns copies, so a recorded cycle never
changes when later cycles write state. Unit tests for the components: ALU 18,
registers 9, memory 8, control unit 22, processor 12.

## 7. Pipeline Engine and Timing

**State.** `StageSlot` carries one instruction through the pipeline: the
`instruction`, the source values `rs1_value`/`rs2_value`, the `alu_result`, the
`write_value` (the ALU result, or the loaded word for `LW`), and the branch
fields `branch_target`/`branch_taken`. `PipelineState` holds `IF`, `ID`, `EX`,
`MEM`, `WB` (each a `StageSlot` or `None`), the `pc` of the next instruction to
fetch, the current cycle's `forwards`, the stall flag and reason, and the
explanation metadata `branch` and `flushed`. `copy()` returns an independent
state, and `is_empty()` is true when all five stages are empty.

**One cycle.** `step(state)` returns a new `PipelineState` and never mutates its
input. It first detects hazards on the current state: normal mode uses
`detect_hazard(ID, EX)` and stalls only for load-use; with forwarding off it uses
`detect_data_hazard(ID, EX, MEM)` and stalls until the producer reaches WB; with
the load-use stall off, nothing stalls. It then moves instructions. On a stall,
IF and ID are copied unchanged, EX becomes a bubble (`None`), and older
instructions still move forward. Otherwise it fetches the instruction at `pc`
into IF, moves IF → ID and ID → EX, and always moves EX → MEM and MEM → WB. It
then executes the stages in a fixed order: WB writes the instruction in the new
WB first; ID reads registers after that write; forwarding is resolved and
applied for EX; EX runs the ALU operation or branch comparison; a branch outcome
is recorded and, if taken, ID and IF are squashed and `pc` is set to the target;
finally MEM reads or writes data memory. Every component error becomes a
`SimulationError` with the instruction's source line. Forwards collected in EX
become `new_state.forwards`.

The order of WB-before-ID matters. Writing the new WB (not the previous cycle's
WB) means a consumer three instructions behind its producer still sees the
value: it is too late for ID to read and too old for forwarding, which covers
MEM and WB only.

| Stage | Work performed | State carried forward |
|---|---|---|
| IF | Create a slot for the instruction at `pc`; increment `pc` | `instruction` |
| ID | Read `rs1`/`rs2` from the register file after WB writes | `rs1_value`, `rs2_value` |
| EX | Resolve forwarding, run the ALU or branch compare, compute address | `alu_result`, `write_value`, branch fields |
| MEM | `LW` reads memory into `write_value`; `SW` writes `rs2_value` | `write_value` |
| WB | Write `write_value` to `rd` unless `rd` is `R0` or `reg_write` is false | – |

**Timing rules.** An instruction advances at most one stage per cycle, and at
most one instruction starts per cycle. Straight-line code with `N` instructions
and `S` load-use stalls takes `N + 4 + S` cycles. With branches,
`total_cycles = executed + 4 + S + 2 × T`, where `executed` counts instructions
that reach WB and `T` is the number of taken branches. `total_cycles` always
equals `len(history)`. A program still running after 1000 recorded cycles raises
`SimulationError("Simulation did not finish within N cycles")`.

**Data hazards.** A load-use stall happens only when `LW` is in EX and the
instruction in ID reads its destination (ignoring `R0`). It costs exactly one
cycle: ID holds, IF freezes, EX receives a bubble, and the value arrives from WB
one cycle later through forwarding. The message is
`Load-use hazard on R2: instruction 2 (LW R2, 0(R0)) is in EX`, and the stall is
reported on the cycle where it first becomes visible. Everything else is
handled by forwarding: MEM wins over WB, `R0` is never forwarded, `SW`'s stored
value register is forwarded like any other source, and a `LW` in MEM needed by
EX is impossible in normal mode (the hazard unit raises an internal error if it
happens). Each applied forward is recorded as
`{"register", "from_stage", "from_instruction", "to_instruction"}`.

The two switches expose the hidden rules. With `forwarding: false`, data hazards
stall ID until the producer writes back; results stay correct but cycles and
stalls grow (`basic.asm` goes from 7 cycles, 0 stalls and 2 forwards to 9
cycles, 2 stalls and 0 forwards, with `R3 = 30`). With `load_use_stall: false`,
the stall and the load's EX forwarding are both disabled, so the consumer reads a
stale value; `load_use.asm` finishes with `R3 = 0` instead of `40`, on purpose.

**Control hazards.** A branch is resolved in EX by comparing the two 32-bit
register values directly, which keeps signed `BLT`/`BGE` correct even when
`SUB` would overflow. Until then, IF has already fetched the two following
instructions. A not-taken branch costs nothing. A taken branch squashes the
instructions in ID and IF (reported in `flushed[]`), empties those stages and
sets `pc` to the target, so it costs exactly two cycles whatever the distance.
Branch operands are forwarded like ALU operands, a branch writes no register,
and a loop that never ends is stopped by the 1000-cycle limit.

**History recording.** `run_simulation` loops `engine.step(state)` until
`is_finished(state)` is true, without recording the final empty cycle. Each
snapshot contains the 1-based `cycle`; `stages` (five keys, each `null` or
`{instruction_id, text, stalled}`); `forwards` (always present); `registers`
(all 32, deep-copied); `memory` (written words only); `completed` (instructions
that have reached WB); `stall` (`{instruction_id, register, reason}` or `null`);
`branch` (`{instruction_id, text, taken, target}` or `null`); and `flushed`
(instructions squashed by a taken branch). The engine flags a stall on the held
cycle, while the API contract flags it on the cycle where the hazard first
becomes visible (the `LW` is in EX). The runner's
`_move_stall_to_previous_cycle` moves the marker one recorded cycle back, but
only when the previous cycle really holds the stalled instruction in ID. The
engine and its tests stay untouched, and the output matches the contract (cycle
5 for `load_use.asm`). `run_simulation` also accepts `processor`, `engine` and
`max_cycles` for test injection, and `initial_memory` writes `.word` data before
cycle 1.

**Worked timelines.** `load_use.asm` has four instructions and takes 9 cycles
with 1 stall and 2 forwards:

```text
cycle:   1    2    3    4    5    6    7    8    9
I0      IF   ID   EX   MEM  WB
I1           IF   ID   EX   MEM  WB
I2                IF   ID   EX   MEM  WB
I3                     IF   ID*  ID   EX   MEM  WB
                            ^ C5: I3 waits in ID while I2 is in EX
```

In cycle 4, `SW` in EX receives `R1` from `ADDI` in MEM. In cycle 5, `LW` is in
EX and `ADD` in ID needs `R2`, so a bubble enters EX. In cycle 6, `ADD` holds in
ID; in cycle 7 it enters EX with `R2` forwarded from WB. The final state is
`R1 = R2 = R3 = 40` and `memory = {"0": 40}`. `basic.asm` takes 7 cycles with a
forward of `R1` from WB and `R2` from MEM in cycle 5. `branches.asm` executes 18
instructions with 4 taken branches: `18 + 4 fill + 2 × 4 flush = 30` cycles,
with `R2 = R3 = 15`. `directives.asm` loads memory `{0: 10, 4: 20}` before
cycle 1, uses a `NOP` to avoid a load-use stall, and finishes in 8 cycles with
one forward and `R1 = 10`, `R2 = 20`, `R3 = 30`.

![Pipeline timeline and cycle explanation for load_use.asm at cycle 5](screenshots/pipeline-timeline.png)

*Figure 4.1 — Screenshot of the running app: the pipeline timeline and the
"Why this cycle?" card at cycle 5 of `load_use.asm`. `ID*` marks the stalled
`ADD`, `FWD` badges mark forwarded operands, and the explanation names the
load-use hazard, the write-back and the memory write.*

![Register file at cycle 9 of load_use.asm](screenshots/registers.png)

*Figure 4.2 — The register viewer at cycle 9 of `load_use.asm`: `R1`, `R2` and
`R3` hold 40, `R3` is marked `Δ` because it was written in that cycle, and `R0`
stays 0 (`CONST`).*

![Data memory at cycle 5 of load_use.asm](screenshots/memory.png)

*Figure 4.3 — The memory viewer at cycle 5 of `load_use.asm`: address 0 holds
40 after `SW`, marked `UPDATED`; unwritten addresses are not listed.*

## 8. API and Frontend

**Endpoints.** The API has four endpoints, and interactive documentation lives
at `/docs` (Swagger UI) and `/redoc`.

| Method | Path | Body | Success |
|---|---|---|---|
| `GET` | `/api/health` | – | `200` |
| `POST` | `/api/simulate` | `{"code": "...", "forwarding"?: bool, "load_use_stall"?: bool}` | `200` |
| `POST` | `/api/simulate/upload` | `multipart/form-data`, field `file`, optional query booleans | `200` |
| `POST` | `/api/ai/compile` | `{"source_code": "...", "language": "python" \| "c"}` | `200` |

`GET /api/health` returns `{"status": "ok", "version": "1.0.0", "engine":
"real", "endpoints": ["/api/health", "/api/simulate", "/api/simulate/upload",
"/api/ai/compile"]}`. `engine` is `"real"` when the runner is importable and
`"unavailable"` otherwise. On `POST /api/simulate`, `code` is required and
limited to 100 000 characters; empty code returns `success: false` with
`Program is empty`, not a `422`. `forwarding` and `load_use_stall` default to
`true`. On upload, an `.asm` file (case-insensitive) up to 100 KB in UTF-8
returns `200`; another extension or invalid UTF-8 returns `400`; more than
102 400 bytes returns `413`; a missing `file` field returns `422`. A UTF-8 BOM is
accepted, and uploads are read in 64 KB chunks and rejected as soon as the limit
is exceeded.

**Response shape.** `/api/simulate` and `/api/simulate/upload` return the same
object for success and failure, so the frontend never branches on missing keys.

```json
{
  "success": true,
  "total_cycles": 7,
  "stall_count": 0,
  "forward_count": 2,
  "instructions": [],
  "history": [],
  "final_state": { "registers": {}, "memory": {} },
  "errors": [],
  "warnings": [],
  "engine": "real"
}
```

`success` is `false` only with a non-empty `errors[]` and empty `history`.
`total_cycles` equals `len(history)`; `stall_count` counts load-use stalls;
`forward_count` sums `len(cycle.forwards)`; `instructions[]` holds
`instruction_id`, `opcode`, `rd`, `rs1`, `rs2`, `immediate`, `line_number`, `raw`
and `text`; `final_state` holds the registers and memory after the last cycle;
and `engine` is `"real"` or `"unavailable"`. Every `history[]` entry contains
`cycle`, `stages` (all five keys, `null` for a bubble), `forwards`, `registers`
(all 32), `memory` (string keys, written words only), `completed`, `stall`,
`branch` and `flushed`, as in the example below.

```json
{
  "cycle": 5,
  "stages": {
    "IF":  { "instruction_id": 3, "text": "ADD R3, R2, R0", "stalled": false },
    "ID":  null,
    "EX":  { "instruction_id": 2, "text": "LW R2, 0(R0)", "stalled": false },
    "MEM": { "instruction_id": 1, "text": "SW R1, 0(R0)", "stalled": false },
    "WB":  { "instruction_id": 0, "text": "ADDI R1, R0, 40", "stalled": false }
  },
  "forwards": [
    { "register": "R1", "from_stage": "MEM", "from_instruction": 0, "to_instruction": 1 }
  ],
  "registers": { "R0": 0, "...": 0 },
  "memory": { "0": 40 },
  "completed": 1,
  "stall": null,
  "branch": null,
  "flushed": []
}
```

**Errors and HTTP status.** Invalid assembly is a normal HTTP 200 result with
`success: false`, because it is a user outcome, not a transport failure. Only
transport or configuration problems use other statuses: `422` for a malformed
body or missing upload, `400` for a bad extension or encoding, `413` for a large
upload, `502` when an LLM provider fails, and `503` when the LLM or a C compiler
is not available. Every error item has `{line, message, type}`; parse errors
collect every bad line, and simulation errors carry the source line.

The shared error hierarchy is `MicroArchError` at the base, with
`SimulationError` (and its `HazardError`/`MemoryAccessError` subclasses),
`InternalSimulationError`, and `RequestError` with `UnsupportedFileTypeError`
(`400`), `FileTooLargeError` (`413`) and `InvalidFileEncodingError` (`400`). AI
errors derive from the same base (`LLMNotConfiguredError` 503,
`LLMUpstreamError` 502, `ReferenceError_` 422, `ToolchainUnavailable` 503).
`main.py` registers one handler for `MicroArchError`, so every layer returns the
same `{"detail", "type"}` shape. The service tolerates dataclasses, dicts and
Pydantic models, always returns all 32 registers, forces `R0` to `0`, converts
memory keys to strings, fills missing totals from history, turns unexpected
exceptions into `internal` errors without a traceback, and enforces the
1000-cycle limit as a second guard.

**Mock fixtures.** Four captured responses in `frontend/src/mocks/` let the UI
run offline: `simulate-success.json` (`basic.asm`, 7 cycles, 2 forwards),
`simulate-load-use.json` (`load_use.asm`, 9 cycles, 1 stall in C5 on R2),
`simulate-memory.json` (`memory.asm`, 8 cycles, memory `{"8": 100}`) and
`simulate-error.json` (`MULT` on line 2). A backend test re-runs the four
programs and asserts that each fixture equals the live API response, and each
fixture also validates against the Pydantic response model, so mock mode cannot
drift from the engine.

**Frontend.** The UI is React 18.3 built with Vite 6, tested with Vitest 2,
jsdom and Testing Library, styled with plain CSS (`theme.css`, `app.css`,
`ai-panel.css`) and using native `fetch` with `AbortController` timeouts. The
page (`Simulator.jsx`) is arranged in one column: a header with the stage chips
`IF → ID → EX → MEM → WB`; an editor row with `AssemblyEditor` (line numbers,
inline error markers, "Load example" dropdown) beside the run panel (Run button,
Ctrl/Cmd+Enter hint, upload, Forwarding and Load-use stall switches, engine
status, instruction count, cycles, stalls, forwards); the AI Compiler panel;
the error panel; the timeline area with `CycleControls` (Reset, Back, Play/Pause,
Step, range slider, "Cycle x / y"), `PipelineDiagram` (timeline table, legend,
stall banner, forward banner) and `CycleExplanation` ("Why this cycle?"); the
bottom row with `RegisterViewer` (32 registers, `R0` marked `const`, changed
cells marked Δ) and `MemoryViewer` (numeric sort, `updated` badge); and a footer
with the cycle formula `total_cycles = executed + 4 + stalls + 2 × taken`.

![MicroArch Lab simulator with load_use.asm loaded and run](screenshots/simulator-overview.png)

*Figure 5.1 — The simulator page after running `load_use.asm`: the editor, the
run panel (4 instructions, 9 cycles, 1 stall, 2 forwards), the two pipeline
switches and the stage strip `IF → ID → EX → MEM → WB`.*

| Component | Responsibility |
|---|---|
| `AssemblyEditor` | Monospace editor with synchronized line numbers; error lines highlighted; 11 built-in examples |
| `FileUpload` | Client-side `.asm` validation before upload; rejects wrong extension and files over 100 KB |
| `ErrorPanel` | Renders `Line N: message`, or the bare message when `line` is `null`; hidden when there are no errors |
| `AiCompilerPanel` | Language selector, source input, Compile button, verdict, before/after cycles and stalls, assembly, "Run in simulator", hazard notes; never shows assembly on failure |
| `CycleControls` | Reset, Back, Play/Pause, Step and range slider; disabled states at the boundaries |
| `PipelineDiagram` | Timeline table with legend, stall/forward banners, clickable cycle headers and horizontal scroll |
| `PipelineRow` | Stage cell, `STALL` tag, `FWD`/`FWD×n` badge and detailed tooltip |
| `CycleExplanation` | Explains one cycle with tagged items: Stall, Forward, Branch, WB, Memory, Note |
| `RegisterViewer` | 32-register grid; highlights changed registers; marks `R0` constant |
| `MemoryViewer` | Written memory table sorted by address; highlights updated rows |

The `useSimulation` hook holds the code, result, errors, current cycle, playing
state, speed (default 500 ms), loading flag and the two switches. On success it
stores the result, clears errors and selects cycle 1; on failure it clears the
result, stores the errors and selects cycle 0. `runCode` and `runFile` send the
current switch values; a file run also puts the file text into the editor.
`step`, `back`, `reset`, `play`, `pause` and `selectCycle` only change the cycle
index, clamped to `1..totalCycles` (or `0` when there is no result), and
playback stops automatically at the last cycle. Ctrl/Cmd + Enter runs the
program from anywhere on the page.

`simulationApi.js` never throws: network errors, timeouts (10 s), non-OK
responses and invalid JSON become a standard request error. `simulateCode`
posts JSON to `/api/simulate`; `simulateFile` posts `FormData` to
`/api/simulate/upload` with the switches as query parameters. In mock mode
(`VITE_USE_MOCK=true`) a simple text heuristic picks the fixture: `MULT` gets the
error, `LW` + `ADD` gets load-use, `LW`/`SW` gets memory, otherwise basic.
`aiCompilerApi.js` uses a 120 s timeout (the backend may make up to 6 LLM calls)
and maps `422` to a specific message, `502`/`503` to the backend detail, and
other failures to a generic message; it forces `assembly: null` whenever
`success` is not true. The utilities are `timeline.js` (`buildTimeline` keys
rows by `instruction_id` and attaches forwards to the EX cell; `diffState`
compares two snapshots), `explain.js` (turns a snapshot into tagged explanation
items for stalls, forwards, branches, write-backs and memory writes, with a "No
hazard this cycle" fallback), `snapshot.js` (`snapshotAt` returns a full
zero-filled 32-register snapshot) and `readFileText.js` (never throws).

The visual language is a warm "engineering paper" palette: burgundy ink for
primary actions, orange for the active cycle and focus states, and green for
forwarded values and fresh register writes. State is never shown by colour alone:
a stalled cell shows `ID*` and a `STALL` tag, a forwarded cell shows a `FWD`
badge and a tooltip, a changed register shows `Δ`, and an updated memory row
shows an `updated` badge. Regions carry `aria-label`s, the current cycle uses
`aria-current="step"`, banners use `role="status"`, errors use `role="alert"`,
the run button documents `aria-keyshortcuts="Control+Enter"`, and the AI output
is an `aria-live="polite"` region. The frontend suite has 84 tests in 16 files,
and the production build succeeds (191.82 kB JS, 32.25 kB CSS).

## 9. AI Compiler

**Purpose and supported subset.** The AI Compiler (`backend/app/ai/`) turns one
small Python or C function into assembly for this ISA and proves the translation
with the simulator. It is optional: without an LLM key `/api/ai/compile` returns
`503`, while the rest of the tool works normally. The core parser and simulator
are never modified; the AI package imports them. Python input must be a single
`def`; parameters are inputs and `return` is the output; type annotations are
ignored. C input is token-checked and may include `<stdint.h>` only.

| Supported | Not supported (clear message, no guessing) |
|---|---|
| One function; `int` scalars and `int` arrays as parameters | Several functions, globals, helper calls, recursion |
| `+`, `-`, `&`, `\|`, `^`, assignments, `+= -= &= \|= ^=`, unary `-`, `<<`/`>>` by a constant 0..31 | `*`, `/`, `%`, `~`, shifts by a variable or ≥ 32, floats, strings |
| `if`/`else`, comparisons `== != < <= > >=`, `while` (branches + labels) | `and`/`or`, ternary, `goto`, `switch` |
| Python `for i in range(CONSTANT)` / C `for (i = 0; i < CONSTANT; i++)`, **unrolled** (≤ 64 iterations per loop; nested product ≤ 128) | `for` loops whose bound is not a constant |
| Arrays up to 32 elements; the whole program must fit in 200 instructions | Pointers, local arrays, `.data`/`.word` in generated assembly |

**Pipeline.** The endpoint runs a fixed sequence:

```text
source_code ──▶ pre-check (support.analyze)
                 │  rejects unsupported constructs without an LLM call
                 ▼
              C compile probe (check_c_compiles, when gcc/cc exists)
                 ▼
              LLM translate (JSON: assembly + params + return)
                 ▼
              real parser (parse) ── errors back to the LLM, ≤ 3 repairs
                 ▼
              mapping validation (verify.parse_mapping)
                 ▼
              build 7 deterministic cases (verify.build_cases)
                 ▼
              run ORIGINAL code in sandbox (sandbox.run_reference)
                 ▼
              simulate assembly + compare registers/memory (verify.verify)
                 ▼
              reorder for straight-line code (scheduler.propose_schedule)
                 ▼
              re-verify ──▶ AICompileResponse
```

The pre-check is static AST analysis for Python and token checking for C; it
rejects anything outside the subset (`UnsupportedConstruct`) with a message
listing what is supported and what is not, before any model call, so unsupported
input is rejected even with no API key. When a C compiler exists, the original C
source is compiled with `gcc`/`cc` in syntax-only mode against a generated
harness, and a compile error becomes a `parse` error; if no compiler exists, the
probe is skipped and verification later marks the result `unverified`.

Translation uses a system prompt that includes the full `docs/isa-spec.md` and
the valid `examples/*.asm` programs, read at request time so the prompt cannot
drift from the docs. The model returns one JSON object:

```json
{
  "assembly": "ADDI R2, R1, 1\nADD R3, R2, R2",
  "params": { "a": { "reg": "R1" }, "arr": { "mem": 0, "length": 4 } },
  "return": { "reg": "R3" }
}
```

It may use every ISA instruction, including branches and shifts, and must say
where each parameter lives (a register, or a memory address with length) and
where the result is. `.data`/`.word` in generated assembly is rejected with a
repair message because parameters are preloaded and constants are built with
instructions. The real parser then checks the assembly; parse, mapping and
simulator errors are fed back to the model as a repair message, up to 3 repairs
after the first answer (4 attempts maximum).

The original program runs in a restricted sandbox on 7 deterministic inputs: all
zeros; all ones; a fixed mixed sequence `(n × 7) % 23 − 11`; three seeded random
cases (`random.Random(20240601)`, integers in −100..100); and 32-bit extremes
(`2^30`, `−2^30`, `2^31 − 1`, `−2^31`, `1`, `−1`, `0`). The same values are
preloaded into a fresh `Processor` (scalars in registers, arrays in data memory
at the declared addresses), the assembly runs through the real pipeline
simulator, and the final register and every array region are compared with
32-bit wrap-around. A mismatch fails verification and no assembly is returned.
For straight-line programs with load-use stalls, the LLM then proposes an order
(a permutation of instruction indexes); it never rewrites instructions in this
step, and the order is accepted only if it keeps every dependence, has strictly
fewer stalls and still verifies. Branch programs skip reordering with a warning;
otherwise the unreordered verified program is returned.

**Providers and secrets.** The compiler supports Gemini, Groq and NVIDIA NIM.
Configuration comes from the environment or `backend/.env` (loaded with
`override=False` so real environment variables win): `MICROARCH_LLM_PROVIDER`
(`gemini`, `groq` or `nvidia`), `MICROARCH_LLM_MODEL` (required; no built-in
default), `GEMINI_API_KEY` / `GROQ_API_KEY` / `NVIDIA_API_KEY`, and
`MICROARCH_LLM_TIMEOUT` (default 60 s). Gemini sends `x-goog-api-key`; Groq and
NVIDIA use `Authorization: Bearer`. Keys are never put in URLs, logged,
returned or written to disk, and are redacted from provider error text. HTTP 429
(rate limit) and 503 (provider overloaded) are retried twice with a 4 s × attempt
delay, respecting a numeric `Retry-After` capped at 15 s. `LazyLLMClient` reads
configuration on first use, so pre-check rejections still answer without a key.
Provider failures become `502`; missing configuration becomes `503`.

**Sandbox.** The original program is protected in layers. Python AST nodes are
allowlisted: no imports, no calls except `range`, no attribute access, no nested
functions or classes, no strings or floats, and shifts only by constants 0..31.
C is token-checked: no pointer dereference or address-of, no local arrays, no
strings, no division or modulo, no `&&`/`||`/`!`, no `do`/`switch`/`goto`, no
`++`/`--`, and no preprocessor beyond `<stdint.h>`. Python runs in a separate
isolated interpreter (`sys.executable -I`) with a temp working directory, a
cleaned environment (`PATH=/usr/bin:/bin` on POSIX; `SYSTEMROOT`, `PATH`, `TEMP`
and `TMP` on Windows), and `__builtins__` reduced to `range`. Before user code
runs, the child sets POSIX limits: `RLIMIT_AS` 256 MB, `RLIMIT_CPU` timeout + 1 s,
`RLIMIT_FSIZE` 1 MB; the parent enforces a 5 s wall-clock timeout. The C path is
compiled with `-std=c11 -O0 -fwrapv -w` and launched through the same limited
launcher. This is not a container: there is no network or filesystem namespace,
and on Windows only the timeout applies. If the endpoint is exposed publicly,
run the backend in a container without network access and rate-limit it, because
one request can make up to 6 LLM calls.

**Verification and reordering.** `parse_mapping` checks parameter names, unique
scalar registers (`R1..R31`, never `R0`), array addresses (non-negative
multiples of 4, length 1..32, inside 0..4092, matching a declared C length) and
non-overlapping arrays; a returning function needs a return register. `verify`
runs every case through `run_simulation` with a seeded `Processor`, compares the
wrapped return value and every array element, and reports the first mismatch
with its case label and how many cases passed before it (`cases_checked`). The
status is `passed`, `failed` or `unverified` (the original could not be run, for
example when no C compiler exists; the assembly is still returned, clearly
labelled). Assembly that fails verification is never returned.

The reordering scheduler has deterministic safety checks: RAW, WAR and WAW edges
on registers (`R0` ignored), plus memory order when two memory instructions may
alias (at least one is `SW`; unknown means "may alias"). The proposed order must
be a permutation of `0..N−1` that preserves every edge. The LLM receives the
program, the load-use pairs and the ordering constraints, and replies with
`{"order": [...]}`; up to 2 attempts are allowed. Each candidate is re-parsed,
simulated and, when the reference was verified, verified again. Acceptance
requires strictly fewer stalls and identical results. Hazard notes are computed
from the program, not written by the LLM: one `load-use` note per adjacent pair
(resolved or not) and one `forwarding` note counting stall-free dependent reads.

**Response.** The response contains `success` (true only when `assembly` is
returned with a `passed` or `unverified` status), `language`, `assembly`
(always `null` unless `success`), `cycles_before`/`cycles_after`,
`stalls_before`/`stalls_after` (from the real simulator), `optimized`,
`hazards[]` (`kind`, `register`, `load`, `consumer`, `resolved`, `explanation`),
`verification` (`{status, reason, cases_checked}` or `null`), `attempts` (1 +
repairs, max 4), `errors[]` and `warnings[]`. The AI test suite has 131 tests
(130 passed, 1 skipped): API 12, LLM/config 19, pipeline 37, sandbox 9 (1
skipped), scheduler 18 and support 36. The tests use a fake LLM client and HTTP
handlers, so CI never needs a real key.

## 10. Evaluation Method

**Evaluation method.** The project is evaluated at six levels, each with a clear pass condition: (1) unit tests per pure component with fixed expected values; (2) engine tests on one cycle at a time and on small whole programs; (3) golden programs whose cycles, stalls, forwards and final state are computed by hand from the timing rules and then confirmed by the engine; (4) a reference comparison in which 200 seeded random programs run both on the pipeline and on a one-instruction-at-a-time interpreter and must match on registers, memory, stalls, forwards and the formula `total_cycles = N + 4 + stalls`; (5) sensitivity checks that disable forwarding or the load-use stall and require the golden tests to fail; and (6) frontend tests, the production build and CI that run all checks on every push. The AI compiler adds a seventh check: each generated program is simulated on seven deterministic inputs and compared with the original Python or C function before any assembly is returned. The results follow.

**Strategy and results (2026-12-20).** Tests run at every level: unit tests per
component with test doubles; engine tests one cycle at a time and on whole small
programs; runner tests with a `FakeEngine` and real programs; golden tests for
the 11 examples against hand-computed numbers; a reference comparison of 200
seeded random programs against a sequential interpreter; API and end-to-end
tests through HTTP; AI tests for pre-check, repairs, verification, reordering,
sandbox and config; and 16 frontend Vitest files.

| Suite | Command | Result |
|---|---|---|
| Backend | `cd backend && python -m pytest -q` | **826 passed, 1 skipped (POSIX-only resource-limit test on Windows), 0 failed** |
| Frontend | `cd frontend && npm test` | **84 passed in 16 files, 0 failed** |
| Production build | `cd frontend && npm run build` | **succeeds** (`vite build`, 191.82 kB JS / 32.25 kB CSS) |

The skipped test is `tests/ai/test_sandbox.py`'s POSIX resource-limit test
(Windows has no `resource` module); it runs on the Ubuntu CI runner. Nothing is
marked `xfail`.

**Backend tests per file.**

| File | Area | Tests |
|---|---|---|
| `test_alu.py` | ALU | 18 |
| `test_registers.py` | Register file | 9 |
| `test_memory.py` | Data memory | 8 |
| `test_control_unit.py` | Control unit | 22 |
| `test_processor.py` | Processor façade | 12 |
| `test_instruction.py` | Instruction model | 38 |
| `test_parser.py` | Parser | 85 |
| `test_pipeline_state.py` | Pipeline state | 9 |
| `test_cycle_engine.py` | Cycle engine | 54 |
| `test_hazard_unit.py` | Hazard unit | 19 |
| `test_history.py` | History recorder | 14 |
| `test_pipeline.py` | Runner | 70 |
| `test_golden_programs.py` | Golden + 200 random programs | 234 |
| `test_e2e.py` | End-to-end API | 46 |
| `test_pipeline_options.py` | Switches | 9 |
| `test_api.py` | API + fixtures | 49 |
| `ai/test_api.py` | AI endpoint | 12 |
| `ai/test_llm_and_config.py` | LLM client/config | 19 |
| `ai/test_pipeline.py` | AI compile pipeline | 37 |
| `ai/test_sandbox.py` | Sandbox | 9 (1 skipped on Windows) |
| `ai/test_scheduler.py` | Reordering | 18 |
| `ai/test_support.py` | Pre-check/signature | 36 |
| **Total** | | **827 (826 passed, 1 skipped)** |

**Frontend tests per file.**

| File | Area | Tests |
|---|---|---|
| `__tests__/simulationApi.test.js` | Simulation API client | 12 |
| `__tests__/useSimulation.test.js` | Simulator hook | 8 |
| `__tests__/Simulator.test.jsx` | Page flow | 6 |
| `__tests__/Simulator.mockmode.test.jsx` | Page in mock mode | 3 |
| `__tests__/aiCompilerApi.test.js` | AI API client | 7 |
| `components/__tests__/AiCompilerPanel.test.jsx` | AI panel | 9 |
| `components/__tests__/AssemblyEditor.test.jsx` | Editor | 4 |
| `components/__tests__/ErrorPanel.test.jsx` | Error panel | 3 |
| `components/__tests__/FileUpload.test.jsx` | Upload | 5 |
| `components/__tests__/CycleControls.test.jsx` | Cycle controls | 3 |
| `components/__tests__/MemoryViewer.test.jsx` | Memory viewer | 3 |
| `components/__tests__/PipelineDiagram.test.jsx` | Pipeline diagram | 4 |
| `components/__tests__/PipelineRow.test.jsx` | Pipeline row | 3 |
| `components/__tests__/RegisterViewer.test.jsx` | Register viewer | 3 |
| `utils/__tests__/timeline.test.js` | Timeline/diff | 8 |
| `utils/__tests__/explain.test.js` | Explanation | 3 |
| **Total** | | **84** |

**Golden programs.** All eleven examples match
`backend/tests/golden/expected_results.json` through the runner and both API
endpoints. The two error programs return `success: false` with the failing line.

| Program | Cycles | Stalls | Forwards | Final result |
|---|---|---|---|---|
| `basic.asm` | 7 | 0 | 2 | R1=10, R2=20, R3=30 |
| `independent.asm` | 9 | 0 | 0 | R1..R5 = 1..5 |
| `forwarding.asm` | 8 | 0 | 3 | R1=1, R2=2, R3=4, R4=8 |
| `arithmetic.asm` | 10 | 0 | 3 | R3=22, R4=2, R5=8, R6=14 |
| `memory.asm` | 8 | 0 | 3 | R3=100, memory `{"8": 100}` |
| `load_use.asm` | 9 | 1 | 2 | R3=40, memory `{"0": 40}` |
| `branches.asm` | 30 | 0 | 7 | R2=R3=15 (4 taken branches) |
| `directives.asm` | 8 | 0 | 1 | R1=10, R2=20, R3=30, memory `{"0": 10, "4": 20}` |
| `nop_and_r0.asm` | 8 | 0 | 0 | R2=7 |
| `error_unsupported_opcode.asm` | – | – | – | parse error, line 2 |
| `error_memory_alignment.asm` | – | – | – | simulation error, line 2 |

**Reference comparison and sensitivity.** The 200 reference programs come from
fixed seed `20260528`, are 5–25 instructions long, mix `ADD`, `SUB`, `AND`, `OR`,
`ADDI`, `LW`, `SW` and `NOP`, use `R0` as a destination too, and force an `LW`
followed by a reader of its result. Each program runs on the pipeline and on a
one-instruction-at-a-time interpreter; final registers and memory, stall count,
forward count and `total_cycles == N + 4 + stalls` must all match. All 200
match. With the load-use stall disabled, or with MEM or WB forwarding disabled,
the golden/reference tests fail, so the comparison detects broken hazard logic.

**Coverage.** `pytest --cov=app` reports 92% of 996 statements (75 missed).
Routes, ALU, control unit, hazard unit, instruction, memory, parser, runner,
processor, registers, pipeline state and the simulation schema are at 100%;
`core/errors.py` and `schemas/instruction.py` are at 97%; `main.py` is at 97%;
history is at 95%; the cycle engine is at 84%; and `service.py` is at 80%, with
the gaps being defensive normalization branches and fallbacks that only fire on a
broken checkout.

**Defects found and resolved.** Ten defects were found during integration and
fixed:

| # | Finding | Resolution |
|---|---|---|
| 1 | Engine flagged a load-use stall on the held cycle (cycle 6 of `load_use.asm`), while the contract flags cycle 5 | Runner moves the marker one cycle back; engine untouched |
| 2 | `load_use.asm` header/content outdated (12 cycles, 4 stalls) | Rewritten: 9 cycles, 1 stall |
| 3 | `forwarding.asm` missing; other example headers had old numbers | Added/corrected |
| 4 | Error examples reported line 4 because of header comments | Comments moved after the code; error is on line 2 |
| 5 | CI workflow used `hashFiles()` in a job-level `if`, which GitHub rejects, so no run could start | Guard removed; frontend job always runs |
| 6 | Engine tests imported `simulator.*`, so pytest aborted during collection | Imports use `app.simulator.*` |
| 7 | `service.py` returned a fabricated `N + 4` timeline after the real runner was merged | Placeholder removed; missing runner answers `success: false`, `engine: "unavailable"` |
| 8 | Frontend mocks used the pre-engine shape; the "memory" fixture held the load-use program | Regenerated from the live API; a backend test keeps them identical |
| 9 | `selectMock()` never returned `simulate-load-use.json`, so load-use programs got the 8-cycle memory fixture | Load-use programs get the 9-cycle fixture |
| 10 | Page started at cycle index 0 while controls show 1-based cycles | `useSimulation` starts at cycle 1 after a run/reset |

**CI and results.** The GitHub Actions workflow runs on every push, on pull
requests to `main` and on manual dispatch, with read-only contents permission and
a concurrency group per ref. The backend job (Ubuntu, Python 3.11, 10-minute
timeout) installs from `backend/requirements.txt` with a pip cache and runs
`python -m pytest -q`; the frontend job (Ubuntu, Node 20, 15-minute timeout)
installs with `npm ci` using the lockfile cache, runs `npm test` and
`npm run build`. The golden numbers and fixture equality tests catch contract
drift automatically, and the build step catches broken imports or JSX.

**Results summary.** The finished project has a 17-instruction, 5-stage
pipeline with 32 registers and 1024-word aligned memory; four API endpoints with
one response shape and typed errors; ten React components with timeline,
explanation, viewers, example loader, upload, error panel, AI panel and offline
mock mode; 826 backend tests and 84 frontend tests passing, 11 golden programs,
200 reference programs, 92% coverage and 10 resolved defects; and CI that runs
all of it on every push.

## 11. Inputs and Outputs

This section describes the design inputs, code inputs and simulation inputs and outputs, including the control signals that the processor components exchange.

**User inputs.**

| Input | Format | Limits and rules |
|---|---|---|
| Assembly program | Plain text, one instruction per line; `.text`, `.data`, `.word`, labels, `#` or `;` comments | Up to 200 instructions, 1024 data words, UTF-8, optional BOM |
| API request | `POST /api/simulate` with `{"code": "...", "forwarding": bool, "load_use_stall": bool}` | Body up to 100 000 characters; both switches default to `true` |
| Uploaded file | `POST /api/simulate/upload`, multipart field `file` | `.asm` extension, up to 100 KB, UTF-8 |
| AI compiler source | `POST /api/ai/compile` with `{"source_code": "...", "language": "python" \| "c"}` | One function; supported subset described in §9; up to 4000 characters |
| Program examples | Eleven `.asm` files in `examples/` | Nine valid programs and two error programs |

**Simulation outputs.** Every simulation response has the same keys for success and failure:

| Output field | Meaning |
|---|---|
| `success`, `errors[]`, `warnings[]` | `success` is false only with a non-empty `errors[]`; each error has `{line, message, type}` |
| `total_cycles`, `stall_count`, `forward_count` | Cycles recorded, load-use stalls, and total applied forwards |
| `instructions[]` | Decoded instructions: `instruction_id`, `opcode`, `rd`, `rs1`, `rs2`, `immediate`, `line_number`, `raw`, `text` |
| `history[]` | One snapshot per cycle: `stages` (IF, ID, EX, MEM, WB), `forwards`, 32 `registers`, written `memory`, `completed`, `stall`, `branch`, `flushed` |
| `final_state` | Registers and memory after the last cycle |
| `engine` | `"real"` when the runner is importable, `"unavailable"` otherwise |

**Control signals exchanged between components (code-level outputs).** The control unit decodes every instruction into a frozen `ControlSignals` object. The cycle engine consumes these signals together with the `ALU`, `RegisterFile`, `DataMemory` and `hazard_unit` outputs:

| Instruction group | `alu_op` | `alu_src` | `reg_write` | `mem_read` | `mem_write` | `mem_to_reg` | `branch` |
|---|---|---|---|---|---|---|---|
| `ADD` `SUB` `AND` `OR` `XOR` | operation | register | true | false | false | false | – |
| `ADDI` `XORI` | `ADD` / `XOR` | immediate | true | false | false | false | – |
| `SLL` `SRL` `SRA` | shift | immediate | true | false | false | false | – |
| `LW` | `ADD` | immediate | true | true | false | true | – |
| `SW` | `ADD` | immediate | false | false | true | false | – |
| `BEQ` `BNE` `BLT` `BGE` | – | – | false | false | false | false | mnemonic |
| `NOP` | – | – | false | false | false | false | – |

**Worked simulation input and output.** For `examples/load_use.asm` (`ADDI R1, R0, 40`; `SW R1, 0(R0)`; `LW R2, 0(R0)`; `ADD R3, R2, R0`) the simulator returns:

| Input / output item | Value |
|---|---|
| Input program | 4 instructions, no `.data` section |
| Switches | `forwarding: true`, `load_use_stall: true` |
| `total_cycles` | 9 |
| `stall_count` | 1 (cycle 5, register R2) |
| `forward_count` | 2 (R1 at cycle 4, R2 at cycle 7) |
| `final_state` registers | R1 = 40, R2 = 40, R3 = 40 |
| `final_state` memory | `{"0": 40}` |
| Cycle 5 snapshot stages | IF = ADD, ID = null (held), EX = LW, MEM = SW, WB = ADDI |

The same program with `load_use_stall: false` returns R3 = 0 instead of 40 on purpose, and with `forwarding: false` the dependent instructions wait in ID, so cycles and stalls increase while results stay correct. Figures 4.1–4.3 and 5.1 show the timeline, register viewer, memory viewer and full page for this input.

## 12. Deployment, Security and Limitations

**Running locally.** The project needs Python 3.11+ and Node 18+ (20 LTS
recommended). Start the backend in one terminal and the frontend in another:

```bash
# terminal 1
cd backend
python -m venv .venv
source .venv/bin/activate        # macOS / Linux / Git Bash
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000

# terminal 2
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`; the Vite dev server proxies `/api/*` to
`http://127.0.0.1:8000`. Swagger UI is at `http://127.0.0.1:8000/docs`, the
health check at `http://127.0.0.1:8000/api/health`, and API calls can also go
through `http://localhost:5173/api/...`. For the AI compiler, copy
`backend/.env.example` to `backend/.env` and set the provider, model and key;
without them the AI endpoint returns `503` and the rest works. `MICROARCH_CORS_ORIGINS`
overrides the default localhost origins. `VITE_USE_MOCK=true npm run dev` runs
the UI offline from the four fixtures. `npm run build` emits `dist/` and
`npm run preview` serves it on port `4173` while still proxying `/api`.

```bash
cd backend && python -m pytest -q
cd backend && python -m pytest --cov=app
cd frontend && npm test
cd frontend && npm run build

curl -X POST http://127.0.0.1:8000/api/simulate \
  -H "Content-Type: application/json" \
  -d '{"code": "ADDI R1, R0, 10\nADDI R2, R0, 20\nADD R3, R1, R2"}'

curl -X POST http://127.0.0.1:8000/api/simulate/upload -F "file=@examples/basic.asm"
```

Common fixes: if a port is already in use, stop the older `uvicorn` or run on
`--port 8001` and change the proxy target in `frontend/vite.config.js`; if the UI
says "Server connection failed or invalid request", start the backend first; if
`uvicorn` reports `ModuleNotFoundError: No module named 'app'`, run it from
`backend/`; and if npm reports missing `node_modules`, run `npm install` in
`frontend/`.

**Limits and security.** Inputs are bounded: 200 instructions per program, a
100 000-character request body, a 100 KB `.asm` upload, 1000 recorded cycles,
immediates in −32768..32767, shifts in 0..31, a 1024-word data section, a
4000-character AI source, 64 iterations per `for` loop (nested product 128),
arrays of at most 32 elements, a 5 s sandbox timeout, 256 MB of sandbox memory
on POSIX, a 20 s C compile timeout, a 10 s simulation timeout and a 120 s AI
timeout. The LLM call timeout defaults to 60 s and is configurable.

Secrets live in environment variables or the gitignored `backend/.env`, are
never committed, logged, returned or put in URLs, and are redacted from provider
error text. LLM 429/503 responses are retried twice with a bounded delay and
other failures map to `502`. The AI pre-check runs before any model call.
Reference execution uses an isolated interpreter, reduced builtins, a temp
working directory, a clean environment, a wall timeout, POSIX CPU/memory/file
limits, and a C token allowlist with fixed compiler flags. CORS allows localhost
origins on ports 5173 and 3000 plus any localhost port, and can be overridden.
Uploads check the extension, enforce the size limit in chunks and decode UTF-8
with BOM tolerance. Errors are typed; unexpected exceptions become `internal`
errors without a traceback. The frontend never throws from its API clients and
never displays assembly from a failed AI result. There are no third-party JS
runtime dependencies beyond React, and the Python requirements pin major ranges
with a comment explaining the FastAPI upper bound.

**Failure modes.** Invalid assembly returns HTTP 200 with `success: false` and
every bad line; an unaligned or out-of-range address returns a simulation error
with the source line; a non-terminating loop stops at 1000 cycles with a
`SimulationError`; a missing or broken runner reports `unavailable` and never
fabricates a timeline; a stopped backend shows "Server connection failed or
invalid request" in the error panel; a request timeout aborts after 10 s
(simulate) or 120 s (AI); a missing or unreachable LLM returns `503`/`502`
without affecting the simulator; and no C compiler makes the AI result
`unverified` with a reason while still returning the labelled assembly.

**Design decisions.** The table records the main trade-offs.

| Decision | Rationale | Trade-off |
|---|---|---|
| Plain-text ISA, no machine encoding | Keeps the focus on pipeline timing and error clarity | Not a bit-level CPU model |
| Immutable `step(state)` | Enables safe snapshots, testing and reasoning per cycle | Allocates a new state each cycle; irrelevant at this scale |
| Runner moves the stall marker back one cycle | Keeps the engine's natural "held cycle" flag while matching the API contract | One post-processing step in the runner, covered by tests |
| One response shape for success and failure | UI never branches on missing keys; errors are normal data | Slightly larger payloads; HTTP 200 for invalid assembly is deliberate |
| Display-only React | Prevents processor rules from drifting between two implementations | UI needs the backend (mock mode covers offline UI work) |
| Only load-use stalls in normal mode | Matches the teaching model: everything else is forwarded | Simplified hazard model compared with a real CPU |
| Taken branch costs exactly 2 cycles | Simple, predictable rule the timeline can explain | No branch prediction |
| Sparse data memory | Snapshots show only meaningful words; unwritten reads are still 0 | Memory size depends on writes, not a fixed 1024 words |
| 1000-cycle guard | Stops infinite loops without hanging the server | Very long legitimate loops are rejected |
| Golden JSON as source of truth | One place to change expected numbers; tests and docs pin to it | Must update examples and golden file together |
| AI on top, verified by the simulator | AI never changes the deterministic core; wrong assembly is never returned | Needs an LLM key and up to 6 calls; C verification needs gcc |
| Reordering only when it strictly helps | Avoids regressions and keeps the scheduler explainable | Skips branch programs by design |
| No database | Stateless backend; simple deployment and tests | No saved history between requests (by design) |

**Limitations and future work.** The ISA has no multiply, divide or modulo and
cannot combine conditions with `and`/`or`; the AI compiler rejects those
constructs with a clear message. The AI sandbox is process-level isolation, not a
container: limits apply only on POSIX and only the timeout applies on Windows.
Branch cost is fixed at two cycles, only load-use hazards stall, and C
verification depends on `gcc`/`cc`. Dev-only dependency advisories (`vitest` 2.x
to 5.x) are tracked separately and need a breaking major upgrade. The simulator
has no persistent storage or accounts. Possible next steps are optional teaching
extensions (branch prediction modes, a simple cache model, multi-cycle ALU
operations) behind the same switches, a containerized and rate-limited deployment
for the AI endpoint, timeline export (CSV/PNG), shareable program links, and an
upgrade of the frontend test toolchain.

## 13. Conclusion

MicroArch Lab turns the five-stage pipeline from a static diagram into a deterministic, inspectable system. The backend owns all processor rules, records one snapshot per clock cycle, and explains every stall, forward, branch flush and write-back; the React frontend renders that record without performing processor arithmetic. The optional AI compiler sits on top of the core and is accepted only after the real simulator verifies it.

The evaluation supports the main claims. Eleven hand-computed golden programs match the engine through the runner and both API endpoints, 200 seeded random programs match a sequential interpreter, and the suite passes 826 backend tests and 84 frontend tests with 92% statement coverage. Sensitivity checks show that disabling forwarding or the load-use stall changes the expected results, so the tests detect broken hazard logic. Ten integration defects were found and corrected during the work.

The project meets the course requirements: it addresses a clear teaching need, has a documented layered design with inputs, outputs and control signals, includes app screenshots, defines an evaluation method with measured results, cites IEEE-format references inside the text, and provides the full code archive with a working local demo. Limitations are explicit: no machine-code encoding, no caches or branch prediction, only load-use stalls in normal mode, a stateless backend, and a process-level AI sandbox that is not a container. Natural next steps are optional branch-prediction and cache models behind the existing switches, timeline export, a containerized and rate-limited deployment for the AI endpoint, and an upgrade of the frontend test toolchain.

## 14. Deliverables

The project deliverables required by the course are listed below.

| Deliverable | Location / link | Notes |
|---|---|---|
| Complete technical report (PDF) | `microarch-lab-technical-report.pdf` (also `docs/`) | This document; cover page with all seven students, merged sections and IEEE references |
| PowerPoint presentation | `microarch-lab-presentation-complete.pptx` | 35 slides with speaker notes and fixed tables |
| All project code (zip) | `deliverables/microarch-lab.zip` | Backend, frontend, tests, examples, docs and screenshots; excludes `.git`, `node_modules`, caches and secrets |
| Demo on a real device | Local machine: FastAPI on `127.0.0.1:8000`, React UI on `http://localhost:5173` | Started and checked on Windows; steps are in §12 and in `docs/demo-guide.md` |
| App screenshots (multimedia) | `docs/screenshots/*.png` | Simulator overview, pipeline timeline, register viewer, memory viewer; embedded as Figures 4.1–4.3 and 5.1 |
| API documentation | `http://127.0.0.1:8000/docs` (Swagger UI) | Live interactive contract for the four endpoints |
| Source repository | `https://github.com/mohamed-12-tarek/MicroArch-Lab` | [Online; accessed Dec. 20, 2026] |

**Code archive contents.** The zip keeps the same directory layout as the repository: `backend/` (FastAPI app, core components, cycle engine, AI compiler, tests, golden files), `frontend/` (React 18 + Vite 6 source, mocks and tests), `examples/` (eleven reference programs), `docs/` (architecture, ISA, API contract, test plan/report, screenshots and this report) and `.github/workflows/ci.yml`. The archive excludes virtual environments, `node_modules`, `.git`, `__pycache__`, `.pytest_cache`, `dist` build output and `.env` files with keys, so it is safe to share and can be rebuilt with `pip install -r backend/requirements.txt` and `npm install`.

**Demo preparation.** The demo runs on a real device with two terminals: start the backend with `uvicorn app.main:app --port 8000` from `backend/`, then start the frontend with `npm run dev` from `frontend/` and open `http://localhost:5173`. The five-minute demo sequence is: load `load_use.asm` (9 cycles, stall marked at C5), turn `Load-use stall` off (R3 becomes 0), turn `Forwarding` off (stalls appear until WB), load `branches.asm` (taken branches flush IF and ID), and paste a small Python function into the AI Compiler to get verified assembly. `docs/demo-guide.md` records the same steps as a checklist for the live demo.

## 15. References

[1] D. A. Patterson and J. L. Hennessy, *Computer Organization and Design: The Hardware/Software Interface*, 5th ed. Waltham, MA, USA: Morgan Kaufmann, 2014.

[2] J. L. Hennessy and D. A. Patterson, *Computer Architecture: A Quantitative Approach*, 6th ed. Cambridge, MA, USA: Morgan Kaufmann, 2017.

[3] A. S. Tanenbaum and T. Austin, *Structured Computer Organization*, 6th ed. Upper Saddle River, NJ, USA: Pearson, 2013.

[4] M. B. Petersen, "Ripes: A Visual Computer Architecture Simulator," in *Proc. 2021 ACM/IEEE Workshop on Computer Architecture Education (WCAE)*, 2021, pp. 1–8, doi: 10.1109/WCAE53984.2021.9707149.

[5] K. Vollmar and P. Sanderson, "MARS: An education-oriented MIPS assembly language simulator," in *Proc. 37th SIGCSE Tech. Symp. Computer Science Education (SIGCSE '06)*, Houston, TX, USA, 2006, pp. 239–243, doi: 10.1145/1121341.1121415.

[6] B. Landers, "RARS: RISC-V Assembler and Runtime Simulator," GitHub repository, 2017. [Online]. Available: https://github.com/TheThirdOne/rars. [Accessed: Dec. 20, 2026].

[7] K. Vakil, "Venus: RISC-V instruction set simulator built for education," GitHub repository, 2017. [Online]. Available: https://github.com/kvakil/venus. [Accessed: Dec. 20, 2026].

[8] M. B. Petersen, "Ripes: A graphical processor simulator and assembly editor for the RISC-V ISA," GitHub repository, 2017. [Online]. Available: https://github.com/mortbopet/Ripes. [Accessed: Dec. 20, 2026].

## 16. Appendices

**Example programs.**

| File | Demonstrates | Result |
|---|---|---|
| `basic.asm` | Dependent arithmetic with forwarding | 7 cycles · 0 stalls · 2 forwards · R3=30 |
| `independent.asm` | No hazards, no forwarding | 9 cycles · 0 stalls · 0 forwards |
| `arithmetic.asm` | Chained ALU operations | 10 cycles · 0 stalls · 3 forwards |
| `memory.asm` | `SW` then `LW` on the same address | 8 cycles · 0 stalls · 3 forwards · memory `{"8": 100}` |
| `load_use.asm` | The load-use stall | 9 cycles · 1 stall · 2 forwards · R3=40 |
| `forwarding.asm` | A chain of back-to-back dependencies | 8 cycles · 0 stalls · 3 forwards |
| `branches.asm` | A counted loop with `BNE` | 30 cycles · 0 stalls · 7 forwards · R2=R3=15 |
| `directives.asm` | `.data`/`.word` initial memory and data labels | 8 cycles · 0 stalls · 1 forward · memory `{"0": 10, "4": 20}` |
| `nop_and_r0.asm` | `NOP` and `R0` write protection | 8 cycles · 0 stalls · 0 forwards · R2=7 |
| `error_unsupported_opcode.asm` | Parse error (`MULT`) | `success: false`, line 2 |
| `error_memory_alignment.asm` | Simulation error (unaligned address) | `success: false`, line 2 |

Each example starts with a `# expected:` comment; the set is checked against
`backend/tests/golden/expected_results.json` on every test run.

**Error message catalogue.** Parse errors (`success: false`, `type: "parse"`;
all bad lines collected): `Program is empty`; `Program too long: maximum 200
instructions`; `Unsupported instruction: MULT`; `Invalid operand count for ADD:
expected 3, got 2`; `Empty operand in ADD`; `Invalid register: R32`; `Invalid
immediate: abc`; `Immediate out of range (-32768..32767): 40000`; `Invalid memory
operand: 4 (expected offset(register), e.g. 4(R2))`; `Unknown label: nowhere`;
`Duplicate label: loop`; `Invalid branch target: 4x (expected a label or a 0-based
instruction index)`; `Branch target out of range (0..7): 9`; `Invalid shift amount:
32 (expected 0..31)`; `Unsupported directive: .ALIGN`; `Instructions are only
allowed in the .text section`; `.word is only allowed in the .data section`;
`Invalid operand count for .word: expected at least 1, got 0`; `Empty .word
value`; `Invalid data value: abc`; `Data value out of range
(-2147483648..4294967295): 4294967296`; `Data section too large: maximum 1024
words (addresses 0..4092)`; `Data label cannot be a branch target: values`;
`Unknown data label: nope`.

Simulation errors (`success: false`, `type: "simulation"`): `Unaligned memory
address: 2 (must be a multiple of 4)`; `Memory address out of range: 4096
(valid range 0..4092)`; `Simulation did not finish within 1000 cycles`.
Transport errors (`type: "request"`): wrong extension (`400`), file over 100 KB
(`413`), invalid UTF-8 (`400`), missing or malformed body (`422`).

**Glossary.**

| Term | Meaning |
|---|---|
| Stall | A cycle in which IF and ID hold while EX receives a bubble |
| Bubble | An empty pipeline slot (`None`) that carries no instruction |
| Forwarding | Sending a result from MEM or WB directly into EX before WB writes it |
| Load-use hazard | `LW` in EX followed by a reader of its destination in ID; the only normal-mode stall |
| Taken branch | A branch whose condition holds; squashes ID and IF and redirects fetch |
| Flush / squash | Discarding the two younger instructions after a taken branch |
| Golden program | An example whose expected cycles, stalls, forwards and final state are pinned |
| Fixture | A captured JSON response used by the frontend mock mode |
| Sandbox | Restricted execution of the original program for AI verification |

**Verification checklist.**

- [x] `cd backend && python -m pytest -q` → 826 passed, 1 skipped
- [x] `cd frontend && npm test` → 84 passed in 16 files
- [x] `cd frontend && npm run build` → succeeds
- [x] `GET /api/health` → `status: ok`, `engine: real`
- [x] `examples/*.asm` match `golden/expected_results.json`
- [x] Mock fixtures equal live API responses
- [x] `docs/isa-spec.md`, `docs/api-contract.md`, `docs/test-plan.md`, `docs/test-report.md` and this report are consistent with the code
