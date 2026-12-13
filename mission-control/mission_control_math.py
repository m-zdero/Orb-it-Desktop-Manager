"""Shared calculator for Mission Control and ulauncher-clean.

A query is only treated as maths when its last character is '=':
    "24 * 17="   "15% of 240="   "sqrt(144) ="   "2^10="
Everything else is left alone, so phone numbers, dates and file names
such as "416-555-1234" or "ch5-1" are searched normally.
"""
import ast
import math
import re

MAX_RESULT_DIGITS = 1000        # refuse results longer than this
MAX_POW_DIGITS = 1000           # refuse a ** b whose result would be longer

NAMES = {
    "pi": math.pi, "e": math.e, "tau": math.tau,
    "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "log": math.log10, "ln": math.log, "abs": abs, "round": round,
}


def _safe_pow(a, b):
    if a in (0, 1, -1):
        return a ** b
    if abs(b) > 10000:
        raise ValueError("exponent too large")
    digits = abs(b) * math.log10(abs(a)) if a != 0 else 0
    if digits > MAX_POW_DIGITS:
        raise ValueError("result too large")
    return a ** b


OPS = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.FloorDiv: lambda a, b: a // b,
    ast.Mod: lambda a, b: a % b,
    ast.Pow: _safe_pow,
}
UNARY = {ast.UAdd: lambda a: +a, ast.USub: lambda a: -a}


def _check(v):
    if isinstance(v, int) and not isinstance(v, bool) and v.bit_length() > MAX_RESULT_DIGITS * 3.33:
        raise ValueError("result too large")
    return v


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.Name) and isinstance(NAMES.get(node.id), (int, float)):
        return NAMES[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        return _check(OPS[type(node.op)](_eval(node.left), _eval(node.right)))
    if isinstance(node, ast.UnaryOp) and type(node.op) in UNARY:
        return UNARY[type(node.op)](_eval(node.operand))
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and callable(NAMES.get(node.func.id)) and not node.keywords):
        return _check(NAMES[node.func.id](*[_eval(a) for a in node.args]))
    raise ValueError("unsupported expression")


def evaluate(query):
    """Return (expression, formatted_result) or None.

    Only runs when the query ends with '='."""
    q = (query or "").strip()
    if not q.endswith("="):
        return None
    q = q[:-1].strip()
    if not q:
        return None
    m = re.fullmatch(r"([0-9.]+)\s*%\s*of\s*([0-9.]+)", q, flags=re.I)
    if m:
        expr = f"({m.group(1)} / 100.0) * {m.group(2)}"
    else:
        expr = re.sub(r"(?<=\d)\s*[xX]\s*(?=\d)", "*", q).replace("^", "**")
        # allow leading zeros such as "09 + 1" (Python would reject them)
        expr = re.sub(r"(?<![\d.])0+(?=\d)", "", expr)
    try:
        val = _eval(ast.parse(expr, mode="eval"))
    except Exception:
        return None
    if isinstance(val, float):
        if math.isnan(val) or math.isinf(val):
            return None
        out = f"{val:.10f}".rstrip("0").rstrip(".")
    else:
        out = str(val)
    return q, out
