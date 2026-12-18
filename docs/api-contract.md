<!-- owner: M1 -->
# API Contract

The single source of truth for the JSON exchanged between the React app (M6/M7)
and the Python backend (M1/M2/M4/M5). **If you need a new field, change this
file first and tell the team.**

Base URL in development: `http://127.0.0.1:8000` · interactive docs: `/docs`

---

## 1. Endpoints

| Method | Path | Body | Success |
|---|---|---|---|
| `GET` | `/api/health` | – | `200` |
| `POST` | `/api/simulate` | `{"code": "..."}` | `200` |
| `POST` | `/api/simulate/upload` | `multipart/form-data`, field `file` | `200` |
| `POST` | `/api/ai/compile` | `{"source_code": "...", "language": "python" \| "c"}` | `200` — see [§8](#8-ai-compiler-post-apiaicompile) |

### `GET /api/health`

```json
{
  "status": "ok",
  "version": "1.0.0",
  "engine": "real",
  "endpoints": ["/api/health", "/api/simulate", "/api/simulate/upload", "/api/ai/compile"]
}
```

`engine` is `"real"` now that M5's `run_simulation` is part of the repository.
A checkout where `app/core/pipeline.py` cannot be imported reports
`"unavailable"`; the API never fabricates a timeline.

### `POST /api/simulate`

```json
{ "code": "ADDI R1, R0, 10\nADDI R2, R0, 20\nADD R3, R1, R2", "forwarding": true, "load_use_stall": true }
```

* `code` is **required**. Missing or non-string → `422`.
* Maximum length: 100 000 characters → `422`.
* Empty code is **not** a `422`; it returns `success: false` with
  `"Program is empty"`.
* `forwarding` (optional, default `true`): when `false`, MEM/WB → EX forwarding is off and data hazards stall the pipeline until the producer reaches WB (same results, more cycles).
* `load_use_stall` (optional, default `true`): when `false`, a load-use pair is not stalled and the load in MEM is not forwarded, so EX uses the stale value (the result can be wrong).

### `POST /api/simulate/upload`

`multipart/form-data` with one field named `file`. Optional query parameters
`forwarding` and `load_use_stall` (booleans, same meaning as above).

| Case | Status |
|---|---|
| `.asm` (case-insensitive) ≤ 100 KB, UTF-8 | `200` |
| any other extension | `400` |
| more than `102400` bytes | `413` |
| not valid UTF-8 | `400` |
| no `file` field | `422` |

A UTF-8 BOM is accepted. Comments (`#`, `;`) and blank lines are fine.

---

## 2. Response shape

`/api/simulate` and `/api/simulate/upload` return the **same object** for
success and failure, so the frontend never has to branch on which keys exist.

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

| Field | Type | Meaning |
|---|---|---|
| `success` | bool | `false` ⇒ `errors` is non-empty and `history` is empty |
| `total_cycles` | int | Straight-line `N + 4 + stalls`; with branches `executed + 4 + stalls + 2 × taken`. Equals `len(history)` |
| `stall_count` | int | Load-Use stalls (the only kind) |
| `forward_count` | int | Sum of `len(cycle.forwards)` |
| `instructions` | array | The parsed program (see §3) |
| `history` | array | One entry per cycle, `cycle` is 1-based (see §4) |
| `final_state` | object | `registers` + `memory` after the last cycle |
| `errors` | array | See §5 |
| `warnings` | array of strings | Non-fatal notices (usually empty) |
| `engine` | `"real"` \| `"unavailable"` | Which implementation answered |

### Important: invalid assembly is still HTTP 200

Parse and simulation errors are a **normal result**, not an HTTP failure:

```json
{
  "success": false,
  "total_cycles": 0,
  "stall_count": 0,
  "forward_count": 0,
  "instructions": [],
  "history": [],
  "final_state": { "registers": {}, "memory": {} },
  "errors": [
    { "line": 2, "message": "Unsupported instruction: MULT", "type": "parse" }
  ],
  "warnings": [],
  "engine": "real"
}
```

Only *transport* problems use a non-200 status: `400` (file type / encoding),
`413` (file size), `422` (bad request body).

---

## 3. `instructions[]`

```json
{
  "instruction_id": 2,
  "opcode": "ADD",
  "rd": "R3",
  "rs1": "R1",
  "rs2": "R2",
  "immediate": null,
  "line_number": 3,
  "raw": "ADD  R3, R1, R2",
  "text": "ADD R3, R1, R2"
}
```

* `instruction_id` starts at `0` and is the **row key** in the UI. Two identical
  instructions must stay two different rows.
* `line_number` is 1-based and counts blank/comment lines.
* `rd` is `null` for `SW`, `NOP` and the four branches.
* For `BEQ` / `BNE` / `BLT` / `BGE`, `rs1` and `rs2` are the compared registers
  and `immediate` is the absolute target instruction index (labels are resolved
  by the parser, so the API never sees them).
* For `XORI`, `immediate` is the XOR constant; for `SLL` / `SRL` / `SRA`,
  `immediate` is the shift amount (`0..31`).

---

## 4. `history[]` — one entry per cycle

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
  "registers": { "R0": 0, "R1": 40, "...": 0 },
  "memory": { "0": 40 },
  "completed": 1,
  "stall": null,
  "branch": null,
  "flushed": []
}
```

* `stages` always has **all five keys**; `null` means the stage is empty
  (bubble) during that cycle.
* `registers` always contains **all 32 registers** `R0..R31` (a snapshot, not a
  reference). `R0` is always `0`.
* `memory` only contains addresses that were written (by `SW` or `.word`);
  JSON keys are strings.
* `completed` = how many instructions have finished WB so far.
* `forwards` is **always present**, even when empty. Shape is fixed:

  ```json
  { "register": "R1", "from_stage": "MEM", "from_instruction": 0, "to_instruction": 2 }
  ```

  `from_stage` is `"MEM"` or `"WB"`. `from_instruction` / `to_instruction` are
  `instruction_id`s. `R0` is never forwarded.
* `stall` is `null` except on the cycle where the pipeline froze:

  ```json
  {
    "instruction_id": 3,
    "register": "R2",
    "reason": "Load-use hazard on R2: instruction 2 (LW R2, 0(R0)) is in EX"
  }
  ```

  On that cycle the instruction in `ID` has `"stalled": true`, `IF` is frozen
  and `EX` receives a bubble on the next cycle.
* `branch` is `null` except on the cycle where a branch is evaluated in EX:

  ```json
  { "instruction_id": 4, "text": "BNE R1, R0, 2", "taken": true, "target": 2 }
  ```

* `flushed` is always present. When a taken branch squashes the younger
  instructions, it lists them:

  ```json
  [ { "stage": "ID", "instruction_id": 5, "text": "ADDI R3, R2, 0" } ]
  ```

  The UI uses `branch` and `flushed` (with `stall`, `forwards`, register and
  memory changes) to build the *Why this cycle?* explanation.

### Worked example — `basic.asm` (7 cycles)

```
cycle:   1    2    3    4    5    6    7
I0      IF   ID   EX   MEM  WB
I1           IF   ID   EX   MEM  WB
I2                IF   ID   EX   MEM  WB
                          ^ C5: forwards R1 (WB, I0) and R2 (MEM, I1) into I2
```

### Worked example — `load_use.asm` (9 cycles, 1 stall)

```
cycle:   1    2    3    4    5    6    7    8    9
I0      IF   ID   EX   MEM  WB
I1           IF   ID   EX   MEM  WB
I2                IF   ID   EX   MEM  WB
I3                     IF   ID*  ID   EX   MEM  WB
                             ^ C5: stall; C7: R2 forwarded from WB (I2)
```

---

## 5. `errors[]`

```json
{ "line": 2, "message": "Unsupported instruction: MULT", "type": "parse" }
```

| `type` | Who raises it | `line` |
|---|---|---|
| `parse` | M2 parser | the bad source line |
| `simulation` | M3 / M4 / M5 (`SimulationError`) | the instruction's line |
| `request` | M1 (bad upload) | `null` |
| `internal` | a bug in the simulator | `null` |
| `unsupported` | AI compiler: source uses something the ISA cannot express | `null` |
| `translation` | AI compiler: no valid assembly after all attempts | `null` |
| `verification` | AI compiler: the assembly does not match the original program, or the original could not be run | `null` |

All parse errors are collected — three bad lines give three entries.

Message strings are fixed by `02_M2.md`, e.g.:

```text
Unsupported instruction: MULT
Invalid operand count for ADD: expected 3, got 2
Invalid register: R32
Invalid immediate: abc
Immediate out of range (-32768..32767): 40000
Program is empty
```

The frontend renders them as `Line 2: Unsupported instruction: MULT` and falls
back to the bare message when `line` is `null`.

---

## 6. Mock fixtures (`frontend/src/mocks/`)

Used by the frontend in `VITE_USE_MOCK=true` mode and by M6/M7 tests. Each
fixture is the **exact JSON the real API returns** for a small program;
`backend/tests/test_api.py` re-runs those programs and fails if a fixture
drifts from the engine.

| File | Program | Cycles | Stalls | Forwards |
|---|---|---|---|---|
| `simulate-success.json` | `basic.asm` | 7 | 0 | 2 (C5: R1←WB, R2←MEM) |
| `simulate-load-use.json` | `load_use.asm` | 9 | 1 (C5, R2) | 2 |
| `simulate-memory.json` | `memory.asm` | 8 | 0 | 3, memory `{"8": 100}` |
| `simulate-error.json` | `MULT` on line 2 | 0 | 0 | 0 |

---

## 7. Internal contract for M4 / M5

`app/api/service.py` calls exactly one function:

```python
run_simulation(instructions: list[Instruction]) -> SimulationResult
```

`SimulationResult` may be a dataclass, a dict or a pydantic model. The service
accepts any of these fields:

| Field | Required | Notes |
|---|---|---|
| `history` | yes | list of cycle objects; each may be a dict, a dataclass or have `to_dict()` |
| `total_cycles` | no | defaults to `len(history)` |
| `stall_count` | no | defaults to cycles where `stall` is not `None` |
| `forward_count` | no | defaults to the sum of `len(cycle.forwards)` |
| `final_state` | no | `{"registers": {...}, "memory": {...}}`; defaults to the last cycle |

Each cycle object should provide `cycle`, `stages` (dict of `IF/ID/EX/MEM/WB`,
each `None` or a slot with `instruction_id` + `text` + `stalled`), `forwards`,
`registers`, `memory`, `completed` and `stall`.

**Errors:** raise `app.core.errors.SimulationError("message", instruction=instr)`
from the engine so the response carries the source line. Never let a raw
`ValueError` escape — the service will report it as `internal` without a line.

**Cycle limit:** stop after `MAX_CYCLES = 1000` and raise a `SimulationError`.

**Hazard unit:** `detect_hazard(id_instruction, ex_instruction)` currently
returns `(should_stall, message)` and `resolve_forwarding(ex, mem, wb)` returns
`{register: {"from_stage": ..., "from_instruction": ...}}`. M4 must consume that
shape (see `docs/architecture.md` §Known integration points to watch).

---

## 8. AI Compiler: `POST /api/ai/compile`

Owner: `AI` (`backend/app/ai/`). It sits **on top of** the deterministic parser
and simulator and never changes them. `/api/health` is unchanged.

### Request

```json
{ "source_code": "def f(arr):\n    s = 0\n    for i in range(3):\n        s = s + arr[i]\n    return s",
  "language": "python" }
```

| Field | Rules |
|---|---|
| `source_code` | string, ≤ 4000 characters. **Exactly one function** and nothing else at top level. |
| `language` | `"python"` or `"c"` (case-insensitive). Anything else → `422`. |

Parameters are ints (scalars) or int arrays (Python: a parameter that is
indexed; C: `int *a` / `int a[N]`). The function may return an int and/or modify
arrays in place.

### Response (HTTP 200)

Like `/api/simulate`, a program that cannot be compiled is a **normal result**
(`success: false` + `errors[]`), not an HTTP error.

```json
{
  "success": true,
  "language": "python",
  "assembly": "ADDI R5, R0, 0\nLW R2, 0(R0)\nLW R3, 4(R0)\nLW R4, 8(R0)\nADD R5, R5, R2\nADD R5, R5, R3\nADD R5, R5, R4",
  "cycles_before": 14,
  "cycles_after": 11,
  "stalls_before": 3,
  "stalls_after": 0,
  "optimized": true,
  "hazards": [
    { "kind": "load-use", "register": "R2",
      "load": "LW R2, 0(R0)", "consumer": "ADD R5, R5, R2", "resolved": true,
      "explanation": "`ADD R5, R5, R2` read R2 right after `LW R2, 0(R0)`, which costs one stall cycle. Independent instructions were moved between them, so the value is forwarded without stalling." },
    { "kind": "forwarding", "register": null, "load": null, "consumer": null, "resolved": true,
      "explanation": "2 other dependent read(s) were served by forwarding (MEM→EX or WB→EX) and cost no stall." }
  ],
  "verification": { "status": "passed", "reason": null, "cases_checked": 7 },
  "attempts": 1,
  "errors": [],
  "warnings": []
}
```

| Field | Meaning |
|---|---|
| `success` | `true` only when `assembly` is returned (`verification.status` is `passed` or `unverified`). |
| `assembly` | Normalised program text (one instruction per line). **`null` unless `success`**: a program that failed verification is never returned. |
| `cycles_*`, `stalls_*` | From the real simulator. *before* = the verified translation, *after* = the returned program. `null` when no assembly. |
| `optimized` | `true` if a reordering was accepted. |
| `hazards[]` | Computed from the program (not LLM text). `load-use` entries say whether the stall was `resolved`; one `forwarding` entry counts stall-free dependent reads. |
| `verification.status` | `passed` · `failed` · `unverified` (original could not be executed, e.g. no `gcc` on the server; `reason` says why). `null` if the pipeline stopped earlier. |
| `verification.cases_checked` | Cases that matched. On `failed` it is how many passed before the first mismatch. |
| `attempts` | LLM translation attempts used (1 + repairs, max 4). |
| `errors[]` | Same shape as §5; types `unsupported`, `translation`, `verification`, `parse`. |
| `warnings[]` | Non-fatal notes, e.g. a rejected reordering attempt or a skipped verification. |

`HazardNote.register` may be `null`.

### Pipeline (what the endpoint does)

1. **Pre-check** (no LLM call, no API key needed): reject constructs the ISA cannot express, with a message listing what is supported (`errors[].type = "unsupported"`).
2. **Translate** with the LLM (ISA spec + `examples/*.asm` + code). The model also says where each parameter lives (register or memory address) and where the result is. It may use `XOR`/`XORI`, `SLL`/`SRL`/`SRA` (constant shift amount), and branches `BEQ`/`BNE`/`BLT`/`BGE` with labels for `if`/`else`, comparisons and `while` loops.
3. **Parse** with the real parser; parser / simulator / mapping errors go back to the LLM, **up to 3 repairs** after the first answer. `.data`/`.word` directives in the generated assembly are rejected with a repair message (parameters are preloaded, constants are built with instructions).
4. **Verify**: run the original code in a sandbox on 7 deterministic inputs (zeros, ones, mixed, random, 32-bit extremes), pre-load the same values into the simulator, compare the return register and every array. Mismatch → `verification.status = "failed"`, no assembly.
5. **Reorder** (only for straight-line programs with load-use stalls; skipped when the program has branches): the LLM proposes an order as a list of indexes. It is accepted only if it keeps every register/memory dependence, has strictly fewer stalls, and still verifies. Otherwise the unreordered, verified program is returned.

### Non-200 statuses

| Status | When |
|---|---|
| `422` | malformed body, unknown `language`, `source_code` > 4000 chars |
| `502` | the LLM provider failed or timed out (`{"detail", "type"}`) |
| `503` | LLM not configured (`MICROARCH_LLM_PROVIDER`, `GEMINI_API_KEY`/`GROQ_API_KEY`, `MICROARCH_LLM_MODEL`) |

### Environment variables

Secrets live in the environment only; they are never returned, logged or committed.

| Variable | Notes |
|---|---|
| `MICROARCH_LLM_PROVIDER` | `gemini`, `groq` or `nvidia` (NVIDIA NIM, OpenAI-compatible) |
| `MICROARCH_LLM_MODEL` | required; model names change often, so there is no default |
| `GEMINI_API_KEY` / `GROQ_API_KEY` / `NVIDIA_API_KEY` | for the chosen provider |
| `MICROARCH_LLM_TIMEOUT` | seconds per LLM call, default 60 |
