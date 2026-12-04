# owner: AI
"""Run the user's ORIGINAL program to get reference results.

Defence in depth, in this order:

1. ``support.py`` only lets a tiny allowlisted subset through (no imports, no
   calls except ``range``, no attribute access, no ``while``).
2. Python runs in a separate interpreter (``-I`` isolated mode, empty
   environment, temp cwd) with ``__builtins__`` reduced to ``range``.
3. The child sets its own CPU / address-space / file-size limits (POSIX
   ``resource``) *before* touching user code, and the parent enforces a wall
   clock timeout. We deliberately avoid ``preexec_fn`` (not thread-safe, and
   FastAPI runs sync endpoints in a thread pool).

LIMITS OF THIS SANDBOX: it is not a container. There is no network or
filesystem namespace, and on Windows the resource limits are unavailable (only
the timeout applies). If you expose this endpoint publicly, run the backend in
a container with no network.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from ..core.alu import ALU
from .config import COMPILE_TIMEOUT_S, SANDBOX_MEMORY_MB, SANDBOX_TIMEOUT_S
from .errors import ReferenceError_, ToolchainUnavailable
from .support import Signature

Case = Dict[str, Dict[str, Any]]  # {"scalars": {name: int}, "arrays": {name: [int]}}


@dataclass
class ReferenceResult:
    returned: Optional[int]
    arrays: Dict[str, List[int]]


_LIMITS_PRELUDE = """
import sys
try:
    import resource
    _mem = {mem} * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (_mem, _mem))
    resource.setrlimit(resource.RLIMIT_CPU, ({cpu}, {cpu}))
    resource.setrlimit(resource.RLIMIT_FSIZE, (1 << 20, 1 << 20))
except Exception:
    pass  # Windows: only the parent's wall-clock timeout applies
"""

_PY_RUNNER = _LIMITS_PRELUDE + """
import json
def main():
    data = json.loads(sys.stdin.read())
    g = {{"__builtins__": {{"range": range}}}}
    exec(compile(data["source"], "<user>", "exec"), g)
    fn = g[data["func"]]
    out = []
    for case in data["cases"]:
        arrays = {{k: list(v) for k, v in case["arrays"].items()}}
        args = [arrays[n] if kind == "array" else case["scalars"][n] for n, kind in data["params"]]
        ret = fn(*args)
        if ret is not None and type(ret) is not int:
            raise TypeError("the function must return an int")
        for name, values in arrays.items():
            if any(type(v) is not int for v in values):
                raise TypeError("array " + name + " holds a non-int value")
        out.append({{"ret": ret, "arrays": arrays}})
    return {{"ok": True, "results": out}}
try:
    res = main()
except BaseException as exc:
    res = {{"ok": False, "error": type(exc).__name__ + ": " + str(exc)[:200]}}
sys.stdout.write(json.dumps(res))
"""

_LAUNCHER = _LIMITS_PRELUDE + """
import os
exe = sys.argv[1]
os.execv(exe, [exe])
"""


def _clean_env(tmpdir: Optional[str] = None) -> Dict[str, str]:
    if os.name == "nt":  # pragma: no cover - Windows needs these to start Python
        env = {k: os.environ[k] for k in ("SYSTEMROOT", "PATH") if k in os.environ}
        # gcc and Python's tempfile need a writable TEMP/TMP on Windows; without
        # it gcc falls back to C:\WINDOWS and fails with "Permission denied".
        env["TEMP"] = env["TMP"] = tmpdir or tempfile.gettempdir()
        return env
    return {"PATH": "/usr/bin:/bin"}



def _fill(template: str, cpu: int) -> str:
    # The templates use doubled braces for str.format; render them once here.
    return template.replace("{mem}", str(SANDBOX_MEMORY_MB)).replace("{cpu}", str(cpu)).replace(
        "{{", "{"
    ).replace("}}", "}")


# ---------------------------------------------------------------------------
# Python
# ---------------------------------------------------------------------------
def execute_python(
    source: str,
    func: str,
    params: Sequence[tuple],
    cases: Sequence[Case],
    timeout_s: float = SANDBOX_TIMEOUT_S,
) -> List[ReferenceResult]:
    """Run ``source`` (already validated by ``support``) on every case."""
    runner = _fill(_PY_RUNNER, int(timeout_s) + 1)
    payload = json.dumps(
        {"source": source, "func": func, "params": [list(p) for p in params], "cases": list(cases)}
    )
    with tempfile.TemporaryDirectory() as workdir:
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-c", runner],
                input=payload,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                cwd=workdir,
                env=_clean_env(workdir),
            )
        except subprocess.TimeoutExpired:
            raise ReferenceError_(
                f"Your code did not finish within {timeout_s:g}s when run for verification."
            )
    if proc.returncode != 0 and not proc.stdout:
        raise ReferenceError_(
            "Your code was stopped by the sandbox (CPU or memory limit) during verification."
        )
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        raise ReferenceError_("The sandbox returned an unreadable result.")
    if not data.get("ok"):
        raise ReferenceError_(f"Your code raised an error during verification: {data.get('error')}")
    return [ReferenceResult(item["ret"], item["arrays"]) for item in data["results"]]


# ---------------------------------------------------------------------------
# C
# ---------------------------------------------------------------------------
def find_c_compiler() -> Optional[str]:
    return shutil.which("gcc") or shutil.which("cc")


def _c_literal(value: int) -> str:
    value = ALU.wrap_32(int(value))
    return "(-2147483647-1)" if value == -(2**31) else str(value)


def _build_c_harness(sig: Signature, cases: Sequence[Case], run: bool = True) -> str:
    out = ["#include <stdio.h>", "#include <stdint.h>", sig.source, "int main(void) {"]
    for case in cases:
        out.append("  {")
        args = []
        for p in sig.params:
            args.append(p.name)
            if p.kind == "array":
                values = case["arrays"][p.name]
                body = ", ".join(_c_literal(v) for v in values)
                out.append(f"    int {p.name}[{len(values)}] = {{ {body} }};")
            else:
                out.append(f"    int {p.name} = {_c_literal(case['scalars'][p.name])};")
        call = f"{sig.name}({', '.join(args)})"
        out.append('    printf("C\\n");')
        if sig.returns_value:
            out.append(f"    int __ret = {call};")
            out.append('    printf("R %d\\n", __ret);')
        else:
            out.append(f"    {call};")
        for p in sig.params:
            if p.kind == "array":
                n = len(case["arrays"][p.name])
                out.append(f'    printf("A {p.name}");')
                out.append(f'    for (int __k = 0; __k < {n}; __k++) printf(" %d", {p.name}[__k]);')
                out.append('    printf("\\n");')
        out.append("  }")
    out.append("  return 0;\n}")
    return "\n".join(out)


def check_c_compiles(sig: Signature) -> Optional[str]:
    """Return an error text if the original C does not compile; None if it does
    (or when no compiler is installed, in which case verification is skipped)."""
    cc = find_c_compiler()
    if cc is None:
        return None
    probe: Case = {
        "scalars": {p.name: 0 for p in sig.params if p.kind == "scalar"},
        "arrays": {p.name: [0] for p in sig.params if p.kind == "array"},
    }
    with tempfile.TemporaryDirectory() as workdir:
        path = os.path.join(workdir, "probe.c")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(_build_c_harness(sig, [probe]))
        try:
            proc = subprocess.run(
                [cc, "-std=c11", "-fsyntax-only", "-w", path],
                capture_output=True, text=True, timeout=COMPILE_TIMEOUT_S,
                stdin=subprocess.DEVNULL, cwd=workdir, env=_clean_env(workdir),
            )
        except subprocess.TimeoutExpired:
            return "The C compiler timed out."
    if proc.returncode != 0:
        return proc.stderr.strip()[:400] or "The C code does not compile."
    return None


def execute_c(sig: Signature, cases: Sequence[Case], timeout_s: float = SANDBOX_TIMEOUT_S) -> List[ReferenceResult]:
    cc = find_c_compiler()
    if cc is None:
        raise ToolchainUnavailable(
            "No C compiler (gcc/cc) is installed on the server, so C code cannot be executed."
        )
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as workdir:
        src, exe = os.path.join(workdir, "prog.c"), os.path.join(workdir, "prog")
        with open(src, "w", encoding="utf-8") as handle:
            handle.write(_build_c_harness(sig, cases))
        try:
            build = subprocess.run(
                [cc, "-std=c11", "-O0", "-fwrapv", "-w", "-o", exe, src],
                capture_output=True, text=True, timeout=COMPILE_TIMEOUT_S,
                stdin=subprocess.DEVNULL, cwd=workdir, env=_clean_env(workdir),
            )
        except subprocess.TimeoutExpired:
            raise ReferenceError_("The C compiler timed out.")
        if build.returncode != 0:
            raise ReferenceError_("Your C code does not compile: " + build.stderr.strip()[:300])
        launcher = _fill(_LAUNCHER, int(timeout_s) + 1)
        try:
            run = subprocess.run(
                [sys.executable, "-I", "-c", launcher, exe],
                capture_output=True, text=True, timeout=timeout_s,
                stdin=subprocess.DEVNULL, cwd=workdir, env=_clean_env(workdir),
            )
        except subprocess.TimeoutExpired:
            raise ReferenceError_(f"Your code did not finish within {timeout_s:g}s when run for verification.")
    if run.returncode != 0:
        raise ReferenceError_(
            f"Your C program crashed or hit a sandbox limit (exit status {run.returncode})."
        )
    return _parse_c_output(run.stdout, sig, len(cases))


def _parse_c_output(text: str, sig: Signature, expected_cases: int) -> List[ReferenceResult]:
    results: List[ReferenceResult] = []
    current: Optional[ReferenceResult] = None
    for line in text.splitlines():
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "C":
            current = ReferenceResult(None, {})
            results.append(current)
        elif parts[0] == "R" and current is not None:
            current.returned = int(parts[1])
        elif parts[0] == "A" and current is not None:
            current.arrays[parts[1]] = [int(v) for v in parts[2:]]
    if len(results) != expected_cases:
        raise ReferenceError_("The C program produced unexpected output.")
    return results


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def run_reference(sig: Signature, cases: Sequence[Case]) -> List[ReferenceResult]:
    if sig.language == "python":
        return execute_python(
            sig.source, sig.name, [(p.name, p.kind) for p in sig.params], cases
        )
    return execute_c(sig, cases)
