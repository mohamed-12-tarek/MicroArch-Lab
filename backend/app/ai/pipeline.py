# owner: AI
"""The AI compile pipeline.

    pre-check -> LLM translate -> parse -> (errors back to LLM, <= 3 repairs)
      -> run original in sandbox -> simulate + compare -> reorder -> re-verify

Nothing is returned as "correct" unless the simulator's final registers/memory
match what the original program produced (or, with no C compiler installed, it
is explicitly labelled ``unverified``).
"""

from __future__ import annotations

from typing import Callable, List, Optional, Sequence

from ..core.errors import SimulationError
from ..core.instruction import BRANCH_OPCODES, Instruction
from ..core.parser import parse
from ..schemas.ai import AICompileResponse, HazardNote, VerificationModel
from ..schemas.instruction import ErrorItem
from .config import MAX_REPAIR_ATTEMPTS
from .errors import LLMUpstreamError, ReferenceError_, ToolchainUnavailable
from .llm_client import LLMClient
from .prompts import (
    extract_json,
    repair_message,
    translation_system_prompt,
    translation_user_message,
)
from .sandbox import Case, ReferenceResult, check_c_compiles, run_reference
from .scheduler import assembly_text, describe_hazards, load_use_pairs, propose_schedule
from .support import SUPPORTED_SUMMARY, Signature, UnsupportedConstruct, analyze
from .verify import Mapping, build_cases, parse_mapping, simulate, verify

ReferenceRunner = Callable[[Signature, Sequence[Case]], List[ReferenceResult]]


def _fail(language: str, kind: str, message: str, *, attempts: int = 0,
          verification: Optional[VerificationModel] = None, warnings: Optional[List[str]] = None
          ) -> AICompileResponse:
    return AICompileResponse(
        success=False,
        language=language,
        attempts=attempts,
        verification=verification,
        errors=[ErrorItem(line=None, message=message, type=kind)],
        warnings=warnings or [],
    )


def compile_source(
    source_code: str,
    language: str,
    llm: LLMClient,
    *,
    reference_runner: ReferenceRunner = run_reference,
) -> AICompileResponse:
    language = language.lower()

    # 1. Is it inside what the ISA can express? (no LLM call, no key needed)
    try:
        sig = analyze(language, source_code)
    except UnsupportedConstruct as exc:
        return _fail(language, "unsupported", str(exc))
    if language == "c":
        compile_error = check_c_compiles(sig)
        if compile_error:
            return _fail(language, "parse", f"Your C code does not compile: {compile_error}")

    # 2. Translate, with parser / simulator / mapping errors fed back to the LLM.
    system = translation_system_prompt()
    messages = [{"role": "user", "content": translation_user_message(language, source_code, sig)}]
    mapping: Optional[Mapping] = None
    instructions: List[Instruction] = []
    cases: List[Case] = []
    expected: Optional[List[ReferenceResult]] = None
    toolchain_note: Optional[str] = None
    base = None
    attempts = 0
    problems: List[str] = []

    for attempts in range(1, MAX_REPAIR_ATTEMPTS + 2):
        reply = llm.complete(system, messages)
        problems, mapping, instructions, expected, base = [], None, [], None, None
        try:
            data = extract_json(reply)
        except ValueError:
            data = None
            problems.append("The reply was not a single valid JSON object.")

        if data is not None:
            if "unsupported" in data and "assembly" not in data:
                return _fail(
                    language,
                    "unsupported",
                    f"The model could not express this program in the ISA: {data['unsupported']}. "
                    + SUPPORTED_SUMMARY,
                    attempts=attempts,
                )
            text = data.get("assembly")
            if not isinstance(text, str) or not text.strip():
                problems.append("`assembly` is missing or empty.")
            else:
                parsed = parse(text)
                if parsed.success:
                    instructions = parsed.instructions
                    if parsed.data:
                        problems.append(
                            "Do not use `.data`/`.word` directives: parameters are preloaded and "
                            "constants are built with instructions."
                        )
                else:
                    for err in parsed.errors:
                        problems.append(
                            f"Line {err.line}: {err.message}" if err.line else err.message
                        )
            mapping, mapping_problems = parse_mapping(data, sig)
            problems += mapping_problems

        if not problems and mapping is not None:
            cases = build_cases(sig, mapping)
            try:
                base = simulate(instructions, mapping, cases[0])
            except SimulationError as exc:
                where = f"Line {exc.line}: " if exc.line else ""
                problems.append(f"{where}{exc} (simulation error)")

        if not problems and mapping is not None:
            try:
                expected = reference_runner(sig, cases)
            except ToolchainUnavailable as exc:
                expected, toolchain_note = None, str(exc)
            except ReferenceError_ as exc:
                if "IndexError" in str(exc):
                    problems.append(
                        "Running the original code with the array lengths you chose raised "
                        "IndexError: increase `length` so every index it uses is inside the array."
                    )
                else:
                    return _fail(
                        language, "verification", str(exc), attempts=attempts,
                        verification=VerificationModel(status="failed", reason=str(exc)),
                    )

        if not problems:
            break
        messages += [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": repair_message(problems)},
        ]
    else:
        return _fail(
            language,
            "translation",
            f"No valid assembly after {attempts} attempts. Last problems: " + " | ".join(problems[:5]),
            attempts=attempts,
        )

    assert mapping is not None and base is not None

    # 3. Verify the translation against the original program.
    if expected is not None:
        outcome = verify(instructions, mapping, cases, expected)
        if not outcome.passed:
            return _fail(
                language,
                "verification",
                f"The generated assembly does not match your code. {outcome.reason}",
                attempts=attempts,
                verification=VerificationModel(
                    status="failed", reason=outcome.reason, cases_checked=outcome.cases_checked
                ),
            )
        verification = VerificationModel(status="passed", cases_checked=outcome.cases_checked)
    else:
        verification = VerificationModel(
            status="unverified",
            reason=toolchain_note or "The original program could not be executed.",
            cases_checked=0,
        )

    # 4. Reorder to remove load-use stalls (only when there are some).
    warnings: List[str] = []
    final = instructions
    order = list(range(len(instructions)))
    optimized = False
    stalls_before = base.stall_count

    has_branches = any(i.opcode in BRANCH_OPCODES for i in instructions)
    if has_branches:
        warnings.append(
            "Reordering skipped: the program contains branches, and reordering only works on "
            "straight-line code."
        )
    elif stalls_before > 0 and load_use_pairs(instructions):

        def accept(candidate: List[Instruction]) -> Optional[str]:
            try:
                result = simulate(candidate, mapping, cases[0])
            except SimulationError as exc:
                return f"The reordered program failed in the simulator: {exc}"
            if result.stall_count >= stalls_before:
                return (
                    f"It still has {result.stall_count} stall(s) (the original has "
                    f"{stalls_before}); it must have fewer."
                )
            if expected is not None:
                check = verify(candidate, mapping, cases, expected)
                if not check.passed:
                    return f"It changed the program's results: {check.reason}"
            return None

        try:
            schedule, schedule_warnings = propose_schedule(llm, instructions, accept)
            warnings += schedule_warnings
        except LLMUpstreamError as exc:
            schedule = None
            warnings.append(f"Reordering skipped because the LLM failed: {exc}")
        if schedule is not None:
            final, order, optimized = schedule.instructions, schedule.order, True
        else:
            warnings.append("No valid reordering was found; returning the unreordered program.")

    after = simulate(final, mapping, cases[0])
    if toolchain_note:
        warnings.append(toolchain_note)

    return AICompileResponse(
        success=True,
        language=language,
        assembly=assembly_text(final),
        cycles_before=base.total_cycles,
        cycles_after=after.total_cycles,
        stalls_before=base.stall_count,
        stalls_after=after.stall_count,
        optimized=optimized,
        hazards=[HazardNote(**note) for note in describe_hazards(instructions, order, after.forward_count)],
        verification=verification,
        attempts=attempts,
        warnings=warnings,
    )
