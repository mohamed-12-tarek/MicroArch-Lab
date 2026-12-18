
# Test Plan

Owner: M5 (hazard unit, history, runner, golden programs, end-to-end).
Run everything with:

```bash
cd backend
pytest                      # all tests
pytest --cov=app            # with coverage
```

## 1. Strategy

| Level | What is checked | Where |
|---|---|---|
| Unit | one component in isolation, with test doubles | `test_alu`, `test_registers`, `test_memory`, `test_control_unit`, `test_processor`, `test_instruction`, `test_parser`, `test_pipeline_state`, `test_hazard_unit`, `test_history` |
| Engine | one cycle at a time and whole small programs | `test_cycle_engine` |
| Runner | the `run_simulation` loop (with a `FakeEngine`) and real programs | `test_pipeline` |
| Golden | the eleven example programs against hand-computed numbers | `test_golden_programs`, `golden/expected_results.json` |
| Reference | 200 seeded random programs vs. a sequential interpreter | `test_golden_programs` |
| API / E2E | JSON contract, uploads, every example through HTTP | `test_api` (M1), `test_e2e` |

Rules: straight-line `cycles = N + 4 + stalls`; with branches
`cycles = executed + 4 + stalls + 2 x taken`; stalls come from Load-Use only;
forwarding priority is MEM over WB; `R0` is never forwarded and never changes.

## 2. Hazard unit (`test_hazard_unit`)

* **Stall:** no conflict, ALU in EX (forwarding, no stall), `LW` in EX (stall),
  `LW` in MEM or WB (no stall), `R0`, instruction without destination,
  `SW` storing a register that comes from a `LW` (stall).
* **Forwarding:** from MEM, from WB, MEM beats WB, `R0` not forwarded, no
  dependency, `LW` source in MEM raises an internal error.

## 3. History (`test_history`)

Snapshot shape, 32 registers, `forwards` always present (even empty),
snapshots independent from later state, stall structure.

## 4. Runner (`test_pipeline`)

* **Loop:** stops on `is_finished`, the last empty cycle is not recorded, empty
  program, each step receives the previous state, one processor snapshot per
  recorded cycle, counts taken from the history.
* **Stall marker:** the runner moves the stall flag to the cycle where the
  hazard first appears (`docs/api-contract.md`: cycle 5 for `load_use.asm`).
* **Limit:** 1000 cycles by default; exactly the limit is accepted, one more
  raises `SimulationError("Simulation did not finish within N cycles")`.
* **Real programs:** the formula, forwarding chains, memory, `NOP`/`R0`,
  32-bit wrap.
* **Branches:** taken / not-taken timing (two flushed cycles), IF/ID squash,
  backward loops, signed `BLT`/`BGE`, branch operands forwarded, target
  `instruction_count` ends the program, infinite loop hits the 1000-cycle
  limit.
* **`XOR` / shifts:** ALU results incl. sign behaviour of `SRA` and unsigned
  `SRL`, immediate shift amount 0..31, shift operands forwarded.
* **Directives:** `.word` data written before cycle 1, data labels as memory
  offsets, `.text`/`.data` separation enforced.
* **Errors:** unaligned / out-of-range / negative address -> `SimulationError`
  with the source line.
* **Service:** `engine == "real"`, response shape, error response.

## 5. Golden programs

| Program | Cycles | Stalls | Forwards | Result |
|---|---|---|---|---|
| `basic.asm` | 7 | 0 | 2 | R1=10 R2=20 R3=30 |
| `independent.asm` | 9 | 0 | 0 | R1..R5 = 1..5 |
| `arithmetic.asm` | 10 | 0 | 3 | R3=22 R4=2 R5=8 R6=14 |
| `memory.asm` | 8 | 0 | 3 | R3=100, memory `{"8": 100}` |
| `load_use.asm` | 9 | 1 | 2 | R3=40, memory `{"0": 40}` |
| `forwarding.asm` | 8 | 0 | 3 | R1=1 R2=2 R3=4 R4=8 |
| `branches.asm` | 30 | 0 | 7 | R2=15 R3=15 (4 taken branches) |
| `directives.asm` | 8 | 0 | 1 | R1=10 R2=20 R3=30, memory `{"0": 10, "4": 20}` |
| `nop_and_r0.asm` | 8 | 0 | 0 | R2=7 |
| `error_unsupported_opcode.asm` | - | - | - | parse error, line 2 |
| `error_memory_alignment.asm` | - | - | - | simulation error, line 2 |

The numbers were computed by hand from the rules above, then confirmed by
running the simulator. In the two error programs the comments are placed
after the code so the failing instruction really is on line 2.

## 6. Reference comparison

200 programs from a fixed seed (`20260528`), 5..25 instructions, mixing
`ADD SUB AND OR ADDI LW SW NOP`, using `R0` as a destination too, and forcing
`LW` followed by a reader of its result. Each program runs on the pipeline and
on a one-instruction-at-a-time interpreter. Required to match:

* final registers and final memory;
* stall count (= adjacent `LW` -> reader pairs);
* forward count (independent timing model);
* `total_cycles == N + 4 + stalls` (the random programs are straight-line;
  branch programs are covered by the dedicated tests above).

## 7. End-to-end (`test_e2e`)

Every file in `examples/` through `POST /api/simulate` and
`POST /api/simulate/upload`: golden numbers, identical results for both entry
points, history shape in every cycle, stall and forward details, error
responses (HTTP 200, `success: false`, line and type).

## 8. Exit criteria

* all numbers in section 5 match;
* the 200-program comparison is green;
* `pytest` has zero failures, `test-report.md` is up to date.
