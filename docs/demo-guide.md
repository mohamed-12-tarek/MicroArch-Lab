# MicroArch Lab — Demo and Video Guide

This guide prepares the live demo on a real device and the project video.

## 1. Start the demo on a real device

Requirements: Python 3.11+ and Node 18+.

```bash
# Terminal 1 — backend
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000

# Terminal 2 — frontend
cd frontend
npm install
npm run dev
```

Open:

- App: <http://localhost:5173>
- API docs (Swagger UI): <http://127.0.0.1:8000/docs>
- Health check: <http://127.0.0.1:8000/api/health>

The AI Compiler is optional. Without a key it returns 503; the simulator works normally.

## 2. Five-minute demo script

1. Open the app. The example `load_use.asm` is ready or can be loaded from the example list.
2. Run it: 4 instructions, 9 cycles, 1 stall, 2 forwards. Step to cycle 5. Show that `LW` is in EX and `ADD` is held in ID (`ID*`), and read the "Why this cycle?" card.
3. Turn **Load-use stall** off, run again. R3 is 0 instead of 40 — the stale value is visible on purpose.
4. Turn **Load-use stall** back on and turn **Forwarding** off. Run again: cycles and stalls grow while the result stays correct (R3 = 40).
5. Load `branches.asm` and run. Show 30 cycles, 4 taken branches and the IF/ID flushes in the timeline.
6. Load `directives.asm`. Show that `.data`/`.word` values are in memory before cycle 1.
7. Upload `examples/error_unsupported_opcode.asm` (or type `MULT R3, R1, R2`). Show that the error panel reports line 2 with a clear message.
8. Paste a small Python function into the **AI Compiler** (for example `def add_one(a): return a + 1`). Compile. Show the verified assembly, the hazard notes, and "Run in simulator".
9. Briefly show `/docs` (Swagger UI) with the four endpoints, and the register and memory viewers.

## 3. Project video shot list

1. Title card: course, project title, team names.
2. Problem: five-stage pipeline and hidden hazards.
3. Live demo steps 1–8 above (screen recording with narration).
4. Evaluation summary: 826 backend tests, 84 frontend tests, 11 golden programs, 200 random programs, 92% coverage.
5. Closing: "Every cycle has a reason."

Submit the final video link through the submission form.
