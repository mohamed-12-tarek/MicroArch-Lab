# Test Report

Date: 2026-12-18 — `pytest` run from `backend/`, `vitest` run from `frontend/`.
Both suites run on every push in `.github/workflows/ci.yml`
(Python 3.11 / Node 20 on CI; also verified locally on Python 3.14 and Node 24).

```bash
cd backend  && python -m pytest -q
cd frontend && npm test
```

## 1. Result

| Suite | Command | Result |
|---|---|---|
| Backend | `python -m pytest -q` | **826 passed, 1 skipped (POSIX-only resource-limit test on Windows), 0 failed** |
| Frontend | `npm test` | **84 passed in 16 files, 0 failed** |
| Production build | `npm run build` | ✅ `vite build` succeeds |

The only skipped test is a POSIX-only resource-limit test in
`tests/ai/test_sandbox.py` (Windows has no `resource` module); it runs on the
Ubuntu CI runner. Nothing is marked `xfail`. The previous "1 skipped"
placeholder-check test was removed when the real engine was merged; a missing
runner is now covered by two normal tests instead (see §6).

## 2. Backend tests per file

| File | Owner | Tests |
|---|---|---|
| `test_alu.py` | M3 | 18 |
| `test_registers.py` | M3 | 9 |
| `test_memory.py` | M3 | 8 |
| `test_control_unit.py` | M3 | 22 |
| `test_processor.py` | M3 | 12 |
| `test_instruction.py` | M2 | 38 |
| `test_parser.py` | M2 | 85 |
| `test_pipeline_state.py` | M4 | 9 |
| `test_cycle_engine.py` | M4 | 54 |
| `test_hazard_unit.py` | M5 | 19 |
| `test_history.py` | M5 | 14 |
| `test_pipeline.py` | M5 | 70 |
| `test_golden_programs.py` | M5 | 234 (incl. 200 random programs) |
| `test_e2e.py` | M5 | 46 |
| `test_pipeline_options.py` | M5 | 9 |
| `test_api.py` | M1 | 49 |
| `ai/test_api.py` | AI | 12 |
| `ai/test_llm_and_config.py` | AI | 19 |
| `ai/test_pipeline.py` | AI | 37 |
| `ai/test_sandbox.py` | AI | 9 (1 skipped on Windows) |
| `ai/test_scheduler.py` | AI | 18 |
| `ai/test_support.py` | AI | 36 |
| **Total** | | **827 (826 passed, 1 skipped)** |

## 3. Frontend tests per file

| File | Owner | Tests |
|---|---|---|
| `__tests__/simulationApi.test.js` | M7 | 12 |
| `__tests__/useSimulation.test.js` | M7 | 8 |
| `__tests__/Simulator.test.jsx` | M7 | 6 |
| `__tests__/Simulator.mockmode.test.jsx` | M7 | 3 |
| `__tests__/aiCompilerApi.test.js` | M7 | 7 |
| `components/__tests__/AiCompilerPanel.test.jsx` | M7 | 9 |
| `components/__tests__/AssemblyEditor.test.jsx` | M7 | 4 |
| `components/__tests__/ErrorPanel.test.jsx` | M7 | 3 |
| `components/__tests__/FileUpload.test.jsx` | M7 | 5 |
| `components/__tests__/CycleControls.test.jsx` | M6 | 3 |
| `components/__tests__/MemoryViewer.test.jsx` | M6 | 3 |
| `components/__tests__/PipelineDiagram.test.jsx` | M6 | 4 |
| `components/__tests__/PipelineRow.test.jsx` | M6 | 3 |
| `components/__tests__/RegisterViewer.test.jsx` | M6 | 3 |
| `utils/__tests__/timeline.test.js` | M6 | 8 |
| `utils/__tests__/explain.test.js` | M6 | 3 |
| **Total** | | **84** |

The M6 suites used to be excluded in `vite.config.js` while the components were
stubs; they are real tests now and run in CI.

## 4. Golden programs

All eleven example programs match `backend/tests/golden/expected_results.json`
(cycles, stalls, forwards, registers, memory, error line and type), both through
the runner and through the two API endpoints.

| Program | Cycles | Stalls | Forwards |
|---|---|---|---|
| `basic.asm` | 7 | 0 | 2 |
| `independent.asm` | 9 | 0 | 0 |
| `forwarding.asm` | 8 | 0 | 3 |
| `arithmetic.asm` | 10 | 0 | 3 |
| `memory.asm` | 8 | 0 | 3 |
| `load_use.asm` | 9 | 1 | 2 |
| `branches.asm` | 30 | 0 | 7 |
| `directives.asm` | 8 | 0 | 1 |
| `nop_and_r0.asm` | 8 | 0 | 0 |
| `error_unsupported_opcode.asm` | – | – | – (parse error, line 2) |
| `error_memory_alignment.asm` | – | – | – (simulation error, line 2) |

`test_api.py` additionally asserts that every fixture in `frontend/src/mocks/`
is **byte-for-byte** the response the live engine produces for the matching
example program, so the mock mode can never drift from the real engine.

## 5. Reference comparison

200 of 200 random programs match the sequential interpreter on final registers
and memory, and match the independent timing model on stalls, forwards and
`N + 4 + stalls`.

Sensitivity check: with the load-use stall disabled, or with MEM forwarding
disabled, or with WB forwarding disabled, the golden/reference tests fail, so the
comparison does detect broken hazard logic.

## 6. Coverage (`pytest --cov=app`)

Total **92%** (996 statements, 75 missed).

| Module | Cover |
|---|---|
| `api/routes.py`, `core/{alu,control_unit,hazard_unit,instruction,memory,parser,pipeline,processor,registers}.py`, `simulator/pipeline_state.py`, `schemas/simulation.py` | 100% |
| `core/errors.py`, `schemas/instruction.py` | 97% / 97% |
| `main.py` | 97% |
| `simulator/history.py` | 95% |
| `simulator/cycle_engine.py` | 84% |
| `api/service.py` | 80% (defensive normalization branches) |

The uncovered lines are defensive paths: error fallbacks that only fire on a
broken checkout, and `service.py`'s normalization branches for malformed input
that the schema already rejects.

## 7. Defects found and resolved

| # | Finding | Resolution |
|---|---|---|
| 1 | Engine flags a load-use stall on the held cycle (cycle 6 of `load_use.asm`), the contract flags it on cycle 5. | Runner moves the marker back one cycle; engine untouched. |
| 2 | `load_use.asm` header and content were outdated (12 cycles, 4 stalls). | Rewritten: 9 cycles, 1 stall. |
| 3 | `forwarding.asm` was missing; other example headers had old numbers. | Added / corrected. |
| 4 | Error examples reported line 4 because of the header comments. | Comments moved after the code; the error is on line 2. |
| 5 | The CI workflow used `hashFiles()` in a job-level `if`, which GitHub rejects, so **no** workflow run could start. | Guard removed; the frontend job always runs. |
| 6 | `test_cycle_engine.py` / `test_pipeline_state.py` imported `simulator.*`, so pytest aborted during collection and the backend job could never pass. | Imports use `app.simulator.*`. |
| 7 | `service.py` still returned a fabricated `N + 4` timeline after the real runner was merged. | Placeholder removed: a missing runner answers `success: false` with `engine: "unavailable"`, and `/api/health` reports `real` / `unavailable`. |
| 8 | `frontend/src/mocks/simulate-success.json` and `simulate-memory.json` used the pre-engine shape, and the "memory" fixture actually held the load-use program. | Regenerated from the live API; a backend test keeps them identical. |
| 9 | `selectMock()` never returned `simulate-load-use.json`, so load-use programs got the 8-cycle memory fixture. | Load-use programs (a load whose value is read) get the 9-cycle fixture. |
| 10 | The page started at cycle index 0 while the controls show 1-based cycles, so the label was one cycle ahead of the snapshot on screen. | `useSimulation` starts at cycle 1 after a run/reset, matching the controls and the timeline highlight. |

## 8. Open items

None blocking.

* Dev-dependency advisories (`vitest` 2.x → 5.x, dev-only, no runtime impact)
  require a breaking major upgrade and are tracked separately.
* `docs/isa-spec.md` is complete and pinned by the parser/engine tests listed in
  its §10.
