<h1 align="center">MicroArch Lab</h1>

<p align="center">
  <b>A cycle-accurate simulator for a 5-stage RISC pipeline</b><br>
  <code>IF → ID → EX → MEM → WB</code> — hazard detection, data forwarding, branch flushing,
  per-cycle explanations, and an optional AI compiler verified by the simulator itself.
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white">
  <img alt="React" src="https://img.shields.io/badge/React-61DAFB?logo=react&logoColor=black">
  <img alt="Tests" src="https://img.shields.io/badge/tests-826%20backend%20%7C%2084%20frontend-brightgreen">
  <img alt="Coverage" src="https://img.shields.io/badge/coverage-92%25-yellowgreen">
  <img alt="CI" src="https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white">
  <img alt="License" src="https://img.shields.io/badge/License-Apache%202.0-blue">
</p>

---

<p align="center">
  <img width="2560" height="1280" alt="cover" src="https://github.com/user-attachments/assets/db02620c-ebde-46c6-b114-279e8bd738b0" />
</p>

## Overview

**MicroArch Lab** is an educational tool for understanding how a pipelined processor executes instructions.
You write (or upload) a small assembly program, and the simulator returns **one snapshot per clock cycle**:

- which instruction sits in each pipeline stage,
- every value that was **forwarded** between stages,
- when and why the pipeline **stalled** (load-use hazard) or **flushed** (taken branch),
- the state of all **32 registers** and the **data memory**.

The React front end renders that data as a pipeline timeline, a cycle explanation card, and live register and memory viewers.
The back end owns all processor logic; the UI is display-only.

## Highlights

- **17 instruction mnemonics** — ALU, shifts, loads/stores, conditional branches, `NOP`, plus labels and `.data` / `.word` directives.
- **Pipeline switches** — toggle **Forwarding** and **Load-use stall** live to expose the hidden timing rules in class.
- **"Why this cycle?"** — every cycle explains its stalls, forwarded operands, branch decisions, flushes and write-backs.
- **Optional AI compiler** — turns one Python or C function into assembly for this ISA, then checks it against the real parser, simulator and sandboxed original code.
- **Deterministic core** — pure Python engine, one immutable snapshot per cycle, shared response contract between backend and frontend.
- **Verified hard** — 826 backend tests, 84 frontend tests, 11 hand-checked golden programs, 200 seeded random programs compared with a reference interpreter, and 92% statement coverage.

## Interface

![MicroArch Lab simulator](docs/screenshots/simulator.png)

The UI uses a warm "engineering paper" palette: burgundy ink for primary
actions, orange for the active cycle and focus states, and green for forwarded
values and freshly written registers.

| Pipeline timeline | Registers and memory |
|---|---|
| ![Pipeline timeline](docs/screenshots/pipeline-timeline.png) | ![Registers](docs/screenshots/registers.png) |
| ![Simulator overview](docs/screenshots/simulator-overview.png) | ![Memory](docs/screenshots/memory.png) |

> **In a hurry?** Jump to [How to run it](#how-to-run-it) — it is two terminals and two commands.

## How to run it

The project is **two processes**: the FastAPI back end on port `8000` and the
Vite dev server on port `5173`. The dev server proxies every `/api/*` request to
the back end, so the browser only ever talks to one URL.

### 1. Prerequisites

| Tool | Required | Check |
|---|---|---|
| Python | 3.11 or newer | `python --version` |
| Node.js | 18 or newer (20 LTS recommended) | `node --version` |
| npm | ships with Node | `npm --version` |

### 2. Start the back end — terminal 1

From the repository root:

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment with the line for your shell:

```bash
source .venv/bin/activate        # macOS / Linux / Git Bash
.venv\Scripts\Activate.ps1       # Windows PowerShell
.venv\Scripts\activate.bat       # Windows cmd
```

Then install the dependencies and start the server:

```bash
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

Wait for `Application startup complete.`, then check:

- Swagger UI → <http://127.0.0.1:8000/docs>
- Health check → <http://127.0.0.1:8000/api/health>

```json
{"status": "ok", "version": "1.0.0", "engine": "real", "endpoints": ["/api/health", "/api/simulate", "/api/simulate/upload", "/api/ai/compile"]}
```

`engine` is `real` when the pipeline runner is loaded. If it reports
`unavailable`, simulations answer `success: false` instead of inventing a
timeline.

### 3. Start the front end — terminal 2

From the repository root:

```bash
cd frontend
npm install        # first time only
npm run dev
```

Vite prints the URL — open <http://localhost:5173>.

### 4. Simulate something

1. Pick a program from **Load example** (or use **Upload .asm file**), or type
   assembly straight into the editor.
2. Click **Run** — the page calls `POST /api/simulate`.
3. Use **Back / Play / Pause / Step**, or click a cell in the timeline, to move
   between cycles. The pipeline diagram, the 32 registers and the data memory
   follow the selected cycle.
4. Read the **Why this cycle?** card to see which rule fired (forwarding, load-use
   stall, branch flush, write-back).
5. Every invalid line (e.g. `MULT`) shows up in the error panel with its line
   number, and nothing is simulated.

### Ports at a glance

| What | URL |
|---|---|
| Front end (Vite dev server) | <http://localhost:5173> |
| Back end (FastAPI) | <http://127.0.0.1:8000> |
| Swagger UI | <http://127.0.0.1:8000/docs> |
| Health check | <http://127.0.0.1:8000/api/health> |
| API through the dev server | <http://localhost:5173/api/...> |

### Run without the back end (mock mode)

Set `VITE_USE_MOCK=true` and the UI answers from the responses captured in
`frontend/src/mocks/` instead of calling the API — useful for working on the UI
offline.

```bash
cd frontend
VITE_USE_MOCK=true npm run dev
```

Windows PowerShell: `$env:VITE_USE_MOCK="true"; npm run dev`

Those fixtures are byte-for-byte copies of real engine responses (a backend
test fails if they ever drift), so mock mode shows the real cycle counts.

### Production build

```bash
cd frontend
npm run build      # emits dist/
npm run preview    # serves dist/ on http://localhost:4173, still proxying /api
```

### Run the tests

```bash
cd backend
python -m pytest -q
```

```bash
cd frontend
npm test
```

### Call the API directly

```bash
curl -X POST http://127.0.0.1:8000/api/simulate \
  -H "Content-Type: application/json" \
  -d '{"code": "ADDI R1, R0, 10\nADDI R2, R0, 20\nADD R3, R1, R2"}'

curl -X POST http://127.0.0.1:8000/api/simulate/upload -F "file=@examples/basic.asm"
```

### Troubleshooting

| Symptom | Fix |
|---|---|
| `[WinError 10013]` / `[WinError 10048]` / `Address already in use` | Another process (often an older `uvicorn`) holds the port. Stop it, or run `--port 8001` and change the proxy target in `frontend/vite.config.js`. |
| The UI says *Server connection failed or invalid request* | The back end is not running, or it is on a different port. Start terminal 1 first. |
| `ModuleNotFoundError: No module named 'app'` | `uvicorn` was started outside `backend/`. `cd backend` first. |
| `npm error` about a missing `node_modules` | Run `npm install` in `frontend/`. |
| AI Compiler answers `503` | No LLM key is configured. The simulator works normally; see [AI Compiler](#ai-compiler). |

## Features

- **5-stage pipeline** — IF, ID, EX, MEM, WB, one stage per cycle per instruction.
- **Data forwarding** — MEM → EX and WB → EX paths; MEM has priority over WB; `R0` is never forwarded.
- **Load-use hazard detection** — a single-cycle stall (bubble inserted into EX) when an instruction reads the destination of a `LW` still in EX.
- **Pipeline switches** — turn **Forwarding** off to see data-hazard stalls until WB, or turn **Load-use stall** off to see why the hazard check is needed (the result becomes wrong).
- **Cycle explanation** — a *Why this cycle?* card explains the selected cycle: stalls, forwarded values, branch decisions and flushed instructions, register write-backs and memory writes.
- **Branch support** — `BEQ` `BNE` `BLT` `BGE` with labels or instruction indexes; a taken branch flushes IF/ID and costs two cycles.
- **Extended ISA** — `XOR`, `XORI`, shifts (`SLL`, `SRL`, `SRA`), `.text` / `.data` sections, `.word` initial data and data labels.
- **Clear error reporting** — *every* invalid line is collected and returned with its line number, not just the first one.
- **`.asm` file upload** or direct code input through the REST API.
- **Interactive API docs** (Swagger UI) at `/docs`.
- **AI Compiler (optional)** — paste a Python or C function, get assembly for this ISA, checked by the simulator itself. Supports Gemini, Groq and NVIDIA NIM. See [AI Compiler](#ai-compiler).
- **Safe live demos** — mock fixtures with a contract test, 11 reference examples, and a documented five-minute demo script.
- **Tested** — unit tests per component, golden-program tests, 200-program reference comparison, API and end-to-end tests; CI on every push.

## Supported ISA

| Type | Instructions | Example |
|---|---|---|
| R-type | `ADD` `SUB` `AND` `OR` `XOR` | `ADD R3, R1, R2` |
| Immediate | `ADDI` `XORI` | `ADDI R1, R0, 10` |
| Shift | `SLL` `SRL` `SRA` | `SLL R3, R1, 2` |
| Load | `LW` | `LW R2, 4(R1)` |
| Store | `SW` | `SW R1, 4(R2)` |
| Branch | `BEQ` `BNE` `BLT` `BGE` | `BNE R1, R0, loop` |
| No-op | `NOP` | `NOP` |

- 17 instruction mnemonics, 32 registers `R0`–`R31`; `R0` is hard-wired to `0`.
- Immediates: `-32768 … 32767` (decimal or `0x` hex).
- Shift amounts are immediates in `0 … 31`; `SLL` shifts left (32-bit wrap), `SRL` is logical (unsigned), `SRA` is arithmetic (sign-preserving).
- 32-bit signed wrap-around arithmetic.
- Data memory: 1024 words, word-aligned addresses `0 … 4092`; unwritten words read as `0`.
- Comments start with `#` or `;`. Max 200 instructions per program.
- Labels (`loop:`) name the next instruction. A branch target is a label or a 0-based instruction index; `instruction_count` means "leave the program".
- `.text` / `.data` sections: `.word v1, v2, …` in `.data` initialises consecutive memory words before the first cycle, and a data label names that word's byte address (`LW R1, values(R0)`).
- `BLT` / `BGE` compare **signed** 32-bit values.

## Pipeline semantics

- An instruction advances **at most one stage per cycle**.
- A stall happens **only** for load-use: `LW` in EX and the instruction in ID reads its destination. It costs exactly **one cycle** — ID holds, IF freezes, EX gets a bubble, and the value is forwarded from WB one cycle later.
- A **taken branch** is resolved in EX. The two younger instructions (in ID and IF) are squashed and fetch restarts at the target, so every taken branch costs **two cycles**. A not-taken branch costs nothing.
- Straight-line programs: `N + 4 + stalls`. With branches: `executed + 4 + stalls + 2 × taken`. A backward branch can repeat instructions, so `executed` may be larger than `N`; a loop that never ends is stopped by the 1000-cycle limit.

Example — `examples/load_use.asm` (1 load-use stall):

```
cycle:   1    2    3    4    5    6    7    8    9
I0      IF   ID   EX   MEM  WB
I1           IF   ID   EX   MEM  WB
I2                IF   ID   EX   MEM  WB
I3                     IF   ID*  ID   EX   MEM  WB
                             ^ C5: stall; C7: R2 forwarded from WB
```

## Architecture

```mermaid
flowchart LR
    U["User<br/>editor / .asm file"] --> R["React UI"]
    R -->|"POST /api/simulate"| A["FastAPI routes"]
    A --> S["service.py<br/>orchestration"]
    S --> P["parser.py"]
    P --> I["Instruction[]"]
    I --> E["pipeline runner"]
    E --> C["cycle_engine.step"]
    C --> H["hazard_unit"]
    C --> K["ALU · Registers · Memory · Control"]
    E --> HY["history snapshots"]
    S --> J["SimulationResponse"]
    J --> R
```

Dependencies flow one way: `routes → service → {parser, runner} → {engine, components}`.
Nothing below `service.py` imports FastAPI, and nothing in `frontend/` computes cycles, stalls or forwarding.
See [`docs/architecture.md`](docs/architecture.md) for the full layer table and conventions.

## Project structure

```text
.github/workflows/ci.yml      CI: backend (pytest) + frontend (vitest + build)
backend/
  app/
    main.py                   FastAPI app, CORS, error handlers
    api/                      routes + orchestration service
    schemas/                  Pydantic request/response models
    core/                     parser, instruction model, ALU, registers, memory,
                              control unit, processor, hazard unit, errors
    simulator/                pipeline state, cycle engine, history
    ai/                       AI Compiler (LLM + sandbox + verification), on top of the core
  tests/                      one test module per component + golden programs
docs/                         architecture, API contract, ISA spec, test plan/report,
                              demo guide, Arabic guide, technical report, screenshots
examples/                     11 reference .asm programs (incl. two error cases)
frontend/src/                 React components, hooks, API client, mock fixtures
microarch-lab-technical-report.pdf      Final technical report (25 pages)
microarch-lab-presentation-complete.pptx Final presentation (35 slides)
microarch-lab-team-roadmap.pdf          Team cards and project roadmap
```

## API

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Status, version, and which engine answered (`real` / `unavailable`) |
| `POST` | `/api/simulate` | Simulate `{"code": "..."}` |
| `POST` | `/api/simulate/upload` | Simulate an uploaded `.asm` file (≤ 100 KB, UTF-8) |
| `POST` | `/api/ai/compile` | Compile `{"source_code", "language": "python"\|"c"}` to assembly and verify it (needs an LLM key) |

Invalid assembly is a **normal result** (HTTP 200, `success: false`, with an `errors[]` list), so the UI never has to branch on missing keys. Only transport problems use `400` / `413` / `422`.

Each response contains `total_cycles`, `stall_count`, `forward_count`, the parsed `instructions`, a per-cycle `history` (stages, forwards, registers, memory, stall info) and the `final_state`.
Full schema: [`docs/api-contract.md`](docs/api-contract.md).

## AI Compiler

Paste one Python or C function; the backend asks an LLM (Gemini, Groq or NVIDIA NIM) for assembly in **this** ISA, then checks the result with the real parser and simulator. The core simulator and parser are untouched and stay deterministic; the AI only runs on top of them.

```text
code ──▶ pre-check ──▶ LLM translate ──▶ parser ──(errors back to the LLM, ≤ 3 repairs)──▶
      run the ORIGINAL code in a sandbox  ◀── compare final registers / memory ──▶ simulator
      ──▶ reorder to remove load-use stalls (dependence-checked) ──▶ re-verify ──▶ result
```

The result has the final assembly, cycles and stalls before / after, a short explanation of each hazard, and `verification: passed | failed | unverified`. **Assembly that fails verification is never returned.** Rate-limited responses are retried with backoff. Full schema: [`docs/api-contract.md` §8](docs/api-contract.md).

### Configure (never commit keys)

The easiest way for local development is a `backend/.env` file (already in `.gitignore`):

```bash
cp backend/.env.example backend/.env   # then fill in the values
```

Or set the variables in the environment (they win over `.env`):

```bash
export MICROARCH_LLM_PROVIDER=nvidia        # or: gemini, groq
export NVIDIA_API_KEY=...                   # or GEMINI_API_KEY=... / GROQ_API_KEY=...
export MICROARCH_LLM_MODEL=<model id>       # required; model names and free-tier access change often
```

On Windows PowerShell use `Copy-Item backend\.env.example backend\.env` and `$env:NAME = "value"`. Without these the endpoint answers `503`; everything else keeps working, and programs the pre-check rejects still get their explanation without a key.

### What it can compile

The ISA has no multiply, divide or modulo, and `and`/`or` of conditions is not supported. Everything in the table below can be compiled.

| Supported | Not supported (clear message, no guessing) |
|---|---|
| one function; `int` scalars and `int` arrays as parameters | several functions, globals, helper calls, recursion |
| `+`, `-`, `&`, `\|`, `^`, assignments, `+= -= &= \|= ^=`, unary `-`, `<<`/`>>` by a constant 0..31 | `*`, `/`, `%`, `~`, shifts by a variable or ≥ 32, floats, strings |
| `if`/`else`, comparisons `== != < <= > >=`, `while` (branches + labels) | `and`/`or`, the ternary operator, `goto`, `switch` |
| `for i in range(CONSTANT)` / C `for (i = 0; i < CONSTANT; i++)`, **unrolled** (≤ 64 iterations per loop) | `for` loops whose bound is not a constant |
| arrays up to 32 elements; the program must fit in 200 instructions | pointers, local arrays, `.data`/`.word` in generated assembly |

Python input must be a single `def`; its parameters are the inputs and `return` is the output. Python type annotations are ignored.

### How "verified" is decided

The original code runs on 7 deterministic inputs (zeros, ones, a fixed mix, three random sets, 32-bit extremes). The same values are loaded into the simulator, and the return register plus every array must match, with 32-bit wrap-around. Programs with branches keep their branch labels as absolute targets. Reordering is skipped for programs with branches. For straight-line programs, a reordering is accepted only if it keeps every register and memory dependence, has strictly fewer stalls, and still verifies. Otherwise the unreordered, verified program is returned.

C is verified by compiling it with `gcc`/`cc` on the server. If there is no compiler the status is `unverified` (the assembly is still returned, clearly labelled).

### Security notes

- API keys come from environment variables; they are sent in a header (never in a URL), never logged and never returned.
- The original code runs in a separate, isolated interpreter / process with a wall-clock timeout, CPU and memory limits (POSIX), an empty environment and a temp directory. Python is restricted to an allowlisted subset (no imports, no calls except `range`); C is restricted to a token allowlist with only `<stdint.h>`.
- **This is not a container.** There is no network or filesystem namespace, and on Windows the CPU/memory limits are unavailable (only the timeout applies). If you expose the endpoint to the internet, run the backend in a container without network access and rate-limit the endpoint (each request makes up to 6 LLM calls).

## Example programs

| File | Demonstrates | Result |
|---|---|---|
| `branches.asm` | a counted loop with `BNE` | 30 cycles · 0 stalls · 7 forwards · `R2=R3=15` |
| `directives.asm` | `.data` / `.word` initial memory and data labels | 8 cycles · 0 stalls · 1 forward · memory `{"0": 10, "4": 20}` |
| `basic.asm` | simple dependent arithmetic with forwarding | 7 cycles · 2 forwards |
| `independent.asm` | no hazards and no forwarding | 9 cycles · 0 forwards |
| `forwarding.asm` | a chain of back-to-back dependencies | 8 cycles · 3 forwards |
| `arithmetic.asm` | chained ALU operations | 10 cycles · 3 forwards |
| `memory.asm` | `SW` then `LW` on the same address | 8 cycles · 3 forwards · memory `{"8": 100}` |
| `load_use.asm` | the load-use stall | 9 cycles · 1 stall · 2 forwards |
| `nop_and_r0.asm` | `NOP` and `R0` write-protection | 8 cycles · 0 forwards |
| `error_unsupported_opcode.asm` | parse error (`MULT` is not supported) | `success: false`, line 2 |
| `error_memory_alignment.asm` | simulation error (unaligned address) | `success: false`, line 2 |

Each example starts with a `# expected:` comment, and the whole set is checked
against `backend/tests/golden/expected_results.json` on every test run.

## Quality and verification

| Check | Result |
|---|---|
| Backend test suite (`pytest`) | **826 passed**, 1 skipped (POSIX-only limit test on Windows), 0 failed |
| Frontend test suite (`vitest`) | **84 passed** in 16 files, 0 failed |
| Hand-checked golden programs | **11** examples, all matching hand-computed cycles, stalls, forwards and final state |
| Random-program comparison | **200 / 200** seeded programs match a sequential reference interpreter |
| Statement coverage | **92%** (996 statements, 75 missed) |
| Integration defects found and fixed | **10** |

Full details: [`docs/test-report.md`](docs/test-report.md) and [`docs/test-plan.md`](docs/test-plan.md).

## Team

| Member | Role |
|---|---|
| Mohamed Tarek Ali Abd El-Azim | Team lead · backend API and integration · AI compiler · extended ISA · pipeline switches · cycle explanation · technical report, presentation and documentation |
| Mahmoud Tarek Hassan Abbas | Parser and instruction model |
| Ahmed Tharwat Salah Mohamed Mostafa | Processor components: ALU, registers, memory, control unit |
| Wateen Waleed Mohamed Bari Abd El-Fattah | Pipeline engine: state, cycle engine, stalls and errors |
| Islam Osama El-Sayed Mohamed | Hazard unit, history recorder, runner, golden and random verification |
| Ahmed Abdel-Fattah Abdel-Sadek Ibrahim El-Mallah | Visualization: timeline, pipeline diagram, register and memory viewers |
| Mohamed Ahmed Mohamed Zakaria Abu El-Anin | React interface: editor, upload, error panel, API client, simulator page |

## Project status

**Complete** — final version delivered for the Computer Organization term project, December 2026.

- [x] Assembly parser with full error collection
- [x] Instruction model, ALU, register file, data memory, control unit
- [x] Cycle engine and pipeline state
- [x] Hazard unit (load-use detection, forwarding resolution)
- [x] Extended ISA: `XOR` / `XORI`, shifts, branches with labels, `.data` / `.word` directives
- [x] Pipeline option switches (forwarding and load-use stall)
- [x] Per-cycle explanation ("Why this cycle?")
- [x] REST API, schemas, file upload, CI workflow
- [x] Front-end components (editor, pipeline diagram, register/memory viewers, controls, error panel)
- [x] Pipeline runner `run_simulation` (`backend/app/core/pipeline.py`)
- [x] Simulation history recorder (`backend/app/simulator/history.py`)
- [x] Golden expected results and 200-program reference comparison
- [x] Front-end page wiring (`Simulator.jsx` renders the real components)
- [x] Optional AI Compiler with simulator verification and three LLM providers
- [x] Technical report, presentation, team/roadmap sheet and demo guide

## Documentation

- [Technical report (PDF)](microarch-lab-technical-report.pdf) · [source Markdown](docs/technical-report-final.md)
- [Presentation (PPTX)](microarch-lab-presentation-complete.pptx)
- [Team and roadmap (PDF)](microarch-lab-team-roadmap.pdf)
- [Demo guide](docs/demo-guide.md) · [Arabic project guide](docs/project-guide-ar.md) ([PDF](docs/project-guide-ar.pdf))
- [Architecture](docs/architecture.md)
- [API contract](docs/api-contract.md)
- [ISA specification](docs/isa-spec.md)
- [Test plan](docs/test-plan.md) · [Test report](docs/test-report.md)

## Contributing

- Python 3.11+, type hints, `from __future__ import annotations`.
- Every source file starts with an `# owner: Mx` line — edit only the files you own, or coordinate with the owner.
- One branch per person, PR into `main`, reviewed by the next person in the chain.
- If you change a contract, update `docs/api-contract.md` in the same PR.

## License

Licensed under the [Apache License, Version 2.0](LICENSE).
