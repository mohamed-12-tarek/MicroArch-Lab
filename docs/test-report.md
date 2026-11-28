
# Test Report

Date: 2026-11-28 - run from `backend/` with Python 3.12, `pytest`.

## Result

**566 passed, 1 skipped, 0 failed.**

The skipped test is M1's placeholder-mode check, which only applies while the
real engine is not connected.

## Tests per file

| File | Owner | Tests |
|---|---|---|
| `test_alu.py` | M3 | 9 |
| `test_registers.py` | M3 | 9 |
| `test_memory.py` | M3 | 8 |
| `test_control_unit.py` | M3 | 12 |
| `test_processor.py` | M3 | 12 |
| `test_instruction.py` | M2 | 20 |
| `test_parser.py` | M2 | 45 |
| `test_pipeline_state.py` | M4 | 9 |
| `test_cycle_engine.py` | M4 | 42 |
| `test_hazard_unit.py` | M5 | 19 |
| `test_history.py` | M5 | 14 |
| `test_pipeline.py` | M5 | 63 |
| `test_golden_programs.py` | M5 | 228 (incl. 200 random programs) |
| `test_e2e.py` | M5 | 38 |
| `test_api.py` | M1 | 39 (1 skipped) |
| **Total** | | **567** |

## Golden programs

All nine example programs match `tests/golden/expected_results.json`
(cycles, stalls, forwards, registers, memory, error line and type), through the
runner and through both API endpoints.

| Program | Cycles | Stalls | Forwards |
|---|---|---|---|
| `basic.asm` | 7 | 0 | 2 |
| `independent.asm` | 9 | 0 | 0 |
| `arithmetic.asm` | 10 | 0 | 3 |
| `memory.asm` | 8 | 0 | 3 |
| `load_use.asm` | 9 | 1 | 2 |
| `forwarding.asm` | 8 | 0 | 3 |
| `nop_and_r0.asm` | 8 | 0 | 0 |

## Reference comparison

200 of 200 random programs match the sequential interpreter on final
registers and memory, and match the independent timing model on stalls,
forwards and `N + 4 + stalls`.

Sensitivity check: with the Load-Use stall disabled, or with MEM forwarding
disabled, or with WB forwarding disabled, the golden/reference tests fail, so
the comparison does detect broken hazard logic.

## Coverage (`pytest --cov=app`)

Total **91%**. `hazard_unit.py`, `pipeline.py`, `parser.py`, `instruction.py`,
`alu.py`, `registers.py`, `memory.py`, `control_unit.py` and `processor.py`
are at 100%; `history.py` 95%; `cycle_engine.py` 84%; `service.py` 74%
(defensive normalization branches).

## Defects found and resolved

| # | Finding | Resolution |
|---|---|---|
| 1 | The engine marks a Load-Use stall on the held cycle (cycle 6 of `load_use.asm`), the API contract and mock fixture mark it on cycle 5. | The runner moves the marker back one cycle; engine untouched, `test_api` green. |
| 2 | `load_use.asm` header and content were outdated (12 cycles, 4 stalls). | Rewritten: 9 cycles, 1 stall. |
| 3 | `forwarding.asm` was missing; other example headers had old numbers. | Added / corrected. |
| 4 | Error examples reported line 4 because of the header comments. | Comments moved after the code; the error is on line 2. |

## Open items

None blocking. Frontend tests (`vitest`) are outside this report.
