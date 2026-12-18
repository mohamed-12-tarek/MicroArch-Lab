# owner: AI
"""Pre-checks: is this source inside what the ISA can express?

The ISA has no multiply or divide instructions and cannot combine conditions
with and/or, so the supported subset is small. We reject everything else
*before* calling the LLM, with a
message that says what is supported, instead of letting the model guess.

The same module extracts the function signature (parameter names and whether
each one is a scalar or an array), which the verifier needs.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from typing import List, Optional, Set, Tuple

from .config import MAX_LOOP_BOUND, MAX_LOOP_NEST_PRODUCT

SUPPORTED_SUMMARY = (
    "Supported: one function whose parameters are ints (scalars) or int arrays, "
    "with + - & | ^ arithmetic, shifts (<< >>) by a constant 0..31, "
    "assignments, if/else, comparisons, while loops, and `for` loops whose bounds "
    "are constants (they are unrolled at compile time). "
    "Not supported: multiplication, division, modulo, `and`/`or`, recursion, "
    "other function calls, strings, floats."
)
_NO_BRANCH = (
    "Only simple comparisons (==, !=, <, <=, >, >=) on two values are supported; "
    "use separate `if` statements instead of combining conditions."
)
_ONLY_OPS = "The ISA only has ADD, SUB, AND, OR, XOR, ADDI, XORI and constant shifts (SLL, SRL, SRA)."
_SHIFT_MIN = 0
_SHIFT_MAX = 31


class UnsupportedConstruct(Exception):
    """The source uses something the ISA cannot express."""

    def __init__(self, what: str, why: str = ""):
        what = what.rstrip(".")
        parts = [what[:1].upper() + what[1:] + "."]
        if why:
            parts.append(why)
        parts.append(SUPPORTED_SUMMARY)
        super().__init__(" ".join(parts))


@dataclass(frozen=True)
class Param:
    name: str
    kind: str  # "scalar" | "array"
    length_hint: Optional[int] = None  # e.g. C `int a[4]`


@dataclass(frozen=True)
class Signature:
    language: str
    name: str
    params: Tuple[Param, ...]
    returns_value: bool
    source: str  # Python: normalized (annotations stripped); C: comments stripped

    def describe(self) -> str:
        rendered = ", ".join(f"{p.name} ({p.kind})" for p in self.params) or "none"
        ret = "returns an int" if self.returns_value else "returns nothing"
        return f"function `{self.name}`; parameters: {rendered}; {ret}"


def analyze(language: str, source: str) -> Signature:
    if not source or not source.strip():
        raise UnsupportedConstruct("The source code is empty")
    if language == "python":
        return analyze_python(source)
    if language == "c":
        return analyze_c(source)
    raise UnsupportedConstruct(f"Language {language!r} is not supported")


# ---------------------------------------------------------------------------
# Python
# ---------------------------------------------------------------------------
_BAD_BINOPS = {
    ast.Mult: "multiplication (*)",
    ast.Div: "division (/)",
    ast.FloorDiv: "division (//)",
    ast.Mod: "modulo (%)",
    ast.Pow: "exponentiation (**)",
    ast.MatMult: "matrix multiply (@)",
}
_ALLOWED_NODES = (
    ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Return, ast.Assign,
    ast.AugAssign, ast.For, ast.While, ast.If, ast.Compare, ast.Eq, ast.NotEq,
    ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Name, ast.Load, ast.Store, ast.BinOp,
    ast.UnaryOp, ast.Add, ast.Sub, ast.BitAnd, ast.BitOr, ast.BitXor, ast.LShift,
    ast.RShift, ast.USub, ast.UAdd, ast.Subscript, ast.Constant, ast.Call, ast.Pass,
)


def _line(node: ast.AST) -> str:
    return f"line {getattr(node, 'lineno', '?')}"


def _reject_python_node(node: ast.AST) -> UnsupportedConstruct:
    where = _line(node)
    if isinstance(node, ast.IfExp):
        return UnsupportedConstruct(f"the ternary expression ({where}) is not supported", _NO_BRANCH)
    if isinstance(node, ast.BoolOp):
        return UnsupportedConstruct(f"and/or ({where}) is not supported", _NO_BRANCH)
    if isinstance(node, ast.UnaryOp):
        return UnsupportedConstruct(f"unary operator ({where}) is not supported", _ONLY_OPS)
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return UnsupportedConstruct(f"imports ({where}) are not supported")
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
        return UnsupportedConstruct(f"nested functions/classes ({where}) are not supported")
    return UnsupportedConstruct(f"`{type(node).__name__}` ({where}) is not supported")


def _const_int(node: ast.AST) -> Optional[int]:
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, (ast.USub, ast.UAdd))
        and isinstance(node.operand, ast.Constant)
        and type(node.operand.value) is int
    ):
        return -node.operand.value if isinstance(node.op, ast.USub) else node.operand.value
    return None


def _loop_trips(stmts: List[ast.stmt], func_name: str) -> int:
    """Validate every ``for`` and return the largest nested iteration product."""
    worst = 1

    def visit(body: List[ast.stmt], factor: int) -> None:
        nonlocal worst
        for stmt in body:
            if not isinstance(stmt, ast.For):
                continue
            if stmt.orelse:
                raise UnsupportedConstruct(f"`for ... else` ({_line(stmt)}) is not supported")
            if not isinstance(stmt.target, ast.Name):
                raise UnsupportedConstruct(f"loop target ({_line(stmt)}) must be a simple name")
            call = stmt.iter
            if not (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Name)
                and call.func.id == "range"
                and 1 <= len(call.args) <= 3
                and not call.keywords
            ):
                raise UnsupportedConstruct(
                    f"`for` ({_line(stmt)}) must iterate over range(...) with constant bounds",
                    "A loop is unrolled at compile time, so its trip count must be known.",
                )
            values = [_const_int(arg) for arg in call.args]
            if any(v is None for v in values):
                raise UnsupportedConstruct(
                    f"range(...) bound ({_line(stmt)}) is not a constant",
                    "A loop is unrolled at compile time, so its trip count must be known.",
                )
            if len(values) == 3 and values[2] == 0:
                raise UnsupportedConstruct(f"range() step is zero ({_line(stmt)})")
            trips = len(range(*values))
            if trips > MAX_LOOP_BOUND:
                raise UnsupportedConstruct(
                    f"loop ({_line(stmt)}) runs {trips} times; the limit is {MAX_LOOP_BOUND}",
                    "Programs are limited to 200 instructions.",
                )
            total = factor * max(trips, 1)
            if total > MAX_LOOP_NEST_PRODUCT:
                raise UnsupportedConstruct(
                    f"nested loops ({_line(stmt)}) unroll to {total} iterations; "
                    f"the limit is {MAX_LOOP_NEST_PRODUCT}",
                    "Programs are limited to 200 instructions.",
                )
            worst = max(worst, total)
            visit(stmt.body, total)

    visit(stmts, 1)
    return worst


def analyze_python(source: str) -> Signature:
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise UnsupportedConstruct(f"Python syntax error on line {exc.lineno}: {exc.msg}")

    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    extras = [n for n in tree.body if not isinstance(n, ast.FunctionDef)]
    if len(funcs) != 1 or extras:
        raise UnsupportedConstruct(
            "Provide exactly one function and nothing else at top level",
            "Example: def f(a, b): return a + b",
        )
    func = funcs[0]
    if func.decorator_list or getattr(func, "type_params", None):
        raise UnsupportedConstruct("Decorators and generics are not supported")

    a = func.args
    if a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or a.defaults or a.kw_defaults:
        raise UnsupportedConstruct("Only plain positional parameters are supported")

    # Annotations are not evaluated by the checker or the sandbox: drop them.
    for arg in a.args:
        arg.annotation = None
        arg.type_comment = None
    func.returns = None
    func.type_comment = None

    # A leading docstring is allowed.
    if (
        func.body
        and isinstance(func.body[0], ast.Expr)
        and isinstance(func.body[0].value, ast.Constant)
        and isinstance(func.body[0].value.value, str)
    ):
        func.body = func.body[1:] or [ast.Pass()]

    param_names = [arg.arg for arg in a.args]
    if len(set(param_names)) != len(param_names):
        raise UnsupportedConstruct("Duplicate parameter names")

    range_calls: Set[int] = set()
    for node in ast.walk(func):
        if isinstance(node, ast.For) and isinstance(node.iter, ast.Call):
            range_calls.add(id(node.iter))

    subscript_values: Set[int] = set()
    assigned: Set[str] = set(param_names)
    loaded: List[ast.Name] = []
    array_params: Set[str] = set()
    returns_value = False

    for node in ast.walk(func):
        if isinstance(node, (ast.Expr,)):
            raise UnsupportedConstruct(f"Expression statement ({_line(node)}) is not supported")
        if isinstance(node, ast.BinOp) and type(node.op) in _BAD_BINOPS:
            raise UnsupportedConstruct(
                f"{_BAD_BINOPS[type(node.op)]} ({_line(node)}) is not supported", _ONLY_OPS
            )
        if isinstance(node, ast.AugAssign) and type(node.op) in _BAD_BINOPS:
            raise UnsupportedConstruct(
                f"{_BAD_BINOPS[type(node.op)]} ({_line(node)}) is not supported", _ONLY_OPS
            )
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.LShift, ast.RShift)):
            amount = _const_int(node.right)
            if amount is None or not _SHIFT_MIN <= amount <= _SHIFT_MAX:
                raise UnsupportedConstruct(
                    f"shift amount ({_line(node)}) must be a constant {_SHIFT_MIN}..{_SHIFT_MAX}",
                    "The ISA shifts by a constant shift amount (SLL, SRL, SRA).",
                )
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == func.name:
                raise UnsupportedConstruct(
                    f"Recursion ({_line(node)}) is not supported",
                    "The ISA has no call instructions.",
                )
            if id(node) not in range_calls:
                raise UnsupportedConstruct(
                    f"Function call ({_line(node)}) is not supported",
                    "Only range() inside a `for` is allowed.",
                )
            continue
        if isinstance(node, ast.Constant) and type(node.value) is not int:
            kind = {str: "strings", bytes: "bytes", float: "floating point"}.get(
                type(node.value), "this constant type"
            )
            raise UnsupportedConstruct(f"{kind.capitalize()} ({_line(node)}) are not supported")
        if isinstance(node, ast.Constant) and type(node.value) is int:
            continue
        if not isinstance(node, _ALLOWED_NODES) and not isinstance(
            node, (ast.operator, ast.unaryop, ast.expr_context)
        ):
            raise _reject_python_node(node)
        if isinstance(node, ast.UnaryOp) and not isinstance(node.op, (ast.USub, ast.UAdd)):
            raise _reject_python_node(node)
        if isinstance(node, ast.BinOp) and not isinstance(
            node.op, (ast.Add, ast.Sub, ast.BitAnd, ast.BitOr, ast.BitXor,
                      ast.LShift, ast.RShift)
        ):
            raise UnsupportedConstruct(f"operator ({_line(node)}) is not supported", _ONLY_OPS)
        if isinstance(node, ast.Return) and node.value is not None:
            returns_value = True
        if isinstance(node, ast.Subscript):
            if not (isinstance(node.value, ast.Name) and node.value.id in param_names):
                raise UnsupportedConstruct(
                    f"Indexing ({_line(node)}) is only supported on array parameters"
                )
            if isinstance(node.slice, ast.Slice):
                raise UnsupportedConstruct(f"Slices ({_line(node)}) are not supported")
            subscript_values.add(id(node.value))
            array_params.add(node.value.id)
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Store):
                assigned.add(node.id)
            else:
                loaded.append(node)

    for name in loaded:
        if name.id == "range" and id(name) not in subscript_values:
            continue
        if name.id in array_params and id(name) not in subscript_values:
            raise UnsupportedConstruct(
                f"Array `{name.id}` ({_line(name)}) can only be used as {name.id}[index]"
            )
        if name.id not in assigned and name.id != "range":
            raise UnsupportedConstruct(f"Name `{name.id}` ({_line(name)}) is not defined")

    for node in ast.walk(func):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and node.id in array_params:
            raise UnsupportedConstruct(
                f"Array parameter `{node.id}` ({_line(node)}) cannot be reassigned"
            )

    _loop_trips(func.body, func.name)

    params = tuple(
        Param(name=n, kind="array" if n in array_params else "scalar") for n in param_names
    )
    module = ast.Module(body=[func], type_ignores=[])
    ast.fix_missing_locations(module)
    return Signature(
        language="python",
        name=func.name,
        params=params,
        returns_value=returns_value,
        source=ast.unparse(module),
    )


# ---------------------------------------------------------------------------
# C
# ---------------------------------------------------------------------------
_C_REJECT_KEYWORDS = {
    "do": "do-while", "switch": "switch",
    "case": "case", "default": "default", "goto": "goto", "break": "break",
    "continue": "continue", "float": "float", "double": "double", "char": "char",
    "short": "short", "long": "long", "unsigned": "unsigned", "signed": "signed",
    "struct": "struct", "union": "union", "enum": "enum", "typedef": "typedef",
    "sizeof": "sizeof", "static": "static", "extern": "extern", "register": "register",
    "volatile": "volatile", "bool": "bool", "_Bool": "bool",
}
_C_BRANCH_WORDS = {"do", "switch", "case", "default", "goto", "break", "continue"}
_C_REJECT_OPS = {
    "/": "division", "%": "modulo",
    "&&": "&&", "||": "||", "?": "the ternary operator",
    ":": "the ternary operator", "!": "logical not", "++": "++", "--": "--",
    "~": "bitwise not", "/=": "division", "%=": "modulo", "<<=": "left shift",
    ">>=": "right shift",
}
_C_TOKEN = re.compile(
    r"0[xX][0-9a-fA-F]+|\d+|[A-Za-z_]\w*|<<=|>>=|\+\+|--|&&|\|\||==|!=|<=|>=|<<|>>|[-+*/%&|^]=|\S"
)
_C_FOR = re.compile(
    r"for\s*\(\s*(?:int\s+|int32_t\s+)?([A-Za-z_]\w*)\s*=\s*(-?\d+)\s*;\s*\1\s*(<=|<)\s*(-?\d+)\s*;"
    r"\s*(?:\1\s*\+\+|\+\+\s*\1|\1\s*\+=\s*(\d+))\s*\)"
)
_C_PARAM = re.compile(
    r"^\s*(?:const\s+)?(?:int|int32_t)\s*(\*)?\s*([A-Za-z_]\w*)\s*(?:\[\s*(\d*)\s*\])?\s*$"
)
_C_FUNC = re.compile(r"(?m)^\s*(int|void|int32_t)\s+([A-Za-z_]\w*)\s*\(([^)]*)\)\s*\{")


def _prev_is_operand(tokens: List[str], i: int) -> bool:
    if i == 0:
        return False
    p = tokens[i - 1]
    if p in ("return", "int", "int32_t", "const"):
        return False
    return bool(re.fullmatch(r"[A-Za-z_]\w*|\d+|0[xX][0-9a-fA-F]+", p)) or p in (")", "]")


def analyze_c(source: str) -> Signature:
    code = re.sub(r"/\*.*?\*/", " ", source, flags=re.S)
    code = re.sub(r"//[^\n]*", " ", code)
    if '"' in code or "'" in code:
        raise UnsupportedConstruct("Strings and character literals are not supported")

    kept: List[str] = []
    for raw in code.splitlines():
        if raw.strip().startswith("#"):
            if re.fullmatch(r"\s*#\s*include\s*<stdint\.h>\s*", raw):
                continue
            raise UnsupportedConstruct(f"Preprocessor directive `{raw.strip()}` is not supported")
        kept.append(raw)
    code = "\n".join(kept)

    matches = list(_C_FUNC.finditer(code))
    if len(matches) != 1:
        raise UnsupportedConstruct(
            "Provide exactly one function definition",
            "Example: int f(int a, int b) { return a + b; }",
        )
    m = matches[0]
    return_type, name, raw_params = m.group(1), m.group(2), m.group(3).strip()

    depth, end = 0, None
    for i in range(m.end() - 1, len(code)):
        if code[i] == "{":
            depth += 1
        elif code[i] == "}":
            depth -= 1
            if depth == 0:
                end = i
                break
    if end is None:
        raise UnsupportedConstruct("Unbalanced braces")
    if (code[: m.start()] + code[end + 1 :]).strip():
        raise UnsupportedConstruct("Only one function is supported (no globals or helper functions)")
    body = code[m.end() : end]

    params: List[Param] = []
    if raw_params and raw_params != "void":
        for chunk in raw_params.split(","):
            pm = _C_PARAM.match(chunk)
            if not pm:
                raise UnsupportedConstruct(
                    f"Parameter `{chunk.strip()}` is not supported",
                    "Parameters must be `int x`, `int *x`, or `int x[N]`.",
                )
            is_ptr, pname, size = pm.group(1), pm.group(2), pm.group(3)
            if is_ptr or "[" in chunk:
                params.append(Param(pname, "array", int(size) if size else None))
            else:
                params.append(Param(pname, "scalar"))
    names = [p.name for p in params]
    if len(set(names)) != len(names):
        raise UnsupportedConstruct("Duplicate parameter names")

    # --- loops: only `for (i = A; i < B; i++)` with constant A and B ----------
    loop_vars: Set[str] = set()
    for_count = len(re.findall(r"\bfor\b", body))
    for_matches = list(_C_FOR.finditer(body))
    if for_count != len(for_matches):
        raise UnsupportedConstruct(
            "A `for` loop has a form that cannot be unrolled",
            "Use `for (int i = 0; i < 4; i++)` with constant bounds.",
        )
    total_trips = 0
    for fm in for_matches:
        var, start, op, stop, step = fm.groups()
        step_n = int(step) if step else 1
        if step_n <= 0:
            raise UnsupportedConstruct("Loop step must be positive")
        stop_n = int(stop) + (1 if op == "<=" else 0)
        trips = max(0, -(-(stop_n - int(start)) // step_n))
        if trips > MAX_LOOP_BOUND:
            raise UnsupportedConstruct(
                f"A loop runs {trips} times; the limit is {MAX_LOOP_BOUND}",
                "Programs are limited to 200 instructions.",
            )
        total_trips += trips
        loop_vars.add(var)
    if total_trips > MAX_LOOP_NEST_PRODUCT * 2:
        raise UnsupportedConstruct("The loops unroll to too many iterations")
    body_nofor = _C_FOR.sub(" __for__ ", body)

    # --- local declarations -----------------------------------------------------
    locals_: Set[str] = set(loop_vars)
    for dm in re.finditer(r"\b(?:int|int32_t)\b\s*([^;{}]*);", body_nofor):
        for part in dm.group(1).split(","):
            part = part.strip()
            if part.startswith("*"):
                raise UnsupportedConstruct("Local pointers are not supported")
            ident = re.match(r"([A-Za-z_]\w*)\s*(\[)?", part)
            if not ident:
                continue
            if ident.group(2):
                raise UnsupportedConstruct("Local arrays are not supported; use the parameters")
            locals_.add(ident.group(1))

    tokens = _C_TOKEN.findall(body_nofor)
    scalar_names = {p.name for p in params if p.kind == "scalar"}
    array_names = {p.name for p in params if p.kind == "array"}
    known = scalar_names | array_names | locals_ | {
        "__for__", "return", "int", "int32_t", "const", "if", "else", "while"
    }
    for i, tok in enumerate(tokens):
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        if tok in _C_REJECT_KEYWORDS:
            why = _NO_BRANCH if tok in _C_BRANCH_WORDS else ""
            raise UnsupportedConstruct(f"`{_C_REJECT_KEYWORDS[tok]}` is not supported", why)
        if tok == "*":
            if _prev_is_operand(tokens, i):
                raise UnsupportedConstruct("Multiplication (*) is not supported", _ONLY_OPS)
            raise UnsupportedConstruct(
                "Pointer dereference is not supported", "Index arrays as a[i] instead."
            )
        if tok == "&" and not _prev_is_operand(tokens, i):
            raise UnsupportedConstruct("Taking an address (&) is not supported")
        if tok in ("<<", ">>"):
            amount = int(nxt, 0) if re.fullmatch(r"0[xX][0-9a-fA-F]+|\d+", nxt) else None
            if amount is None or not _SHIFT_MIN <= amount <= _SHIFT_MAX:
                raise UnsupportedConstruct(
                    f"shift amount must be a constant {_SHIFT_MIN}..{_SHIFT_MAX}",
                    "The ISA shifts by a constant shift amount (SLL, SRL, SRA).",
                )
        if tok in _C_REJECT_OPS:
            raise UnsupportedConstruct(
                f"`{tok}` ({_C_REJECT_OPS[tok]}) is not supported",
                _NO_BRANCH if _C_REJECT_OPS[tok] in {"&&", "||", "logical not", "the ternary operator"} else _ONLY_OPS,
            )
        if tok == ".":
            raise UnsupportedConstruct("Floating point and member access are not supported")
        if re.fullmatch(r"[A-Za-z_]\w*", tok):
            if tok == name and nxt == "(":
                raise UnsupportedConstruct("Recursion is not supported", "The ISA has no call instructions.")
            if nxt == "(" and tok not in ("return", "__for__", "if", "while"):
                raise UnsupportedConstruct(f"Function call `{tok}(...)` is not supported")
            if tok not in known:
                raise UnsupportedConstruct(f"Identifier `{tok}` is not defined")
            if tok in array_names and nxt != "[":
                raise UnsupportedConstruct(f"Array `{tok}` can only be used as {tok}[index]")
            if tok in scalar_names and nxt == "[":
                raise UnsupportedConstruct(f"`{tok}` is a scalar and cannot be indexed")

    returns_value = return_type != "void" and any(t == "return" for t in tokens)
    if return_type != "void" and not returns_value:
        raise UnsupportedConstruct("The function must return a value")

    return Signature(
        language="c", name=name, params=tuple(params), returns_value=returns_value, source=code
    )
